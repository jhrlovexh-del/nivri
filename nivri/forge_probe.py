"""Opt-in execution of sealed public single-module artifacts. No acceptance writes."""

import inspect
import json
import re
from hashlib import sha256

from . import forge, forge_history, forge_probe_worker, forge_program, forge_sources, service
from .store import database, require


def compare(before, after, lines):
    require(len(before) == 1, "动态探测仅支持独立单文件模块")
    name = next(iter(before))
    require(re.fullmatch(r"[A-Za-z]\w*\.py", name), "模块名不适合独立加载")
    worker = inspect.getsource(forge_probe_worker)
    outputs = []
    for files in (before, after, before):
        outputs.append(forge_program.sandbox(worker, [name, files[name], lines]))
    first, second, repeat = outputs
    status = (
        "unstable"
        if first != repeat
        else "different"
        if first != second
        else "observed"
        if first.get("results")
        else "uncovered"
    )
    return dict(status=status, lines=lines, original=first, modified=second, control=repeat)


def run(db, args):
    token = args.probe
    require(
        db.is_file() and re.fullmatch("[a-f0-9]{32}", token) and not args.release,
        "需要有效的本机研究编号",
    )
    root = db.parent / "forge" / token
    require(root.resolve().parent == (db.parent / "forge").resolve(), "目录越界")
    with database(db) as s:
        p, scope, _, binding = forge.snapshot(s, args.project, args.expected, args.library, audit=True)
        row = s.last("forge_result", token)
        require(
            row
            and row["status"] == "reviewed"
            and (
                row["project"] == args.expected
                or (
                    p.get("research", {}).get("run") == token
                    and p["research"]["revision"] == row["project"]
                )
            ),
            "缺少本项目的已复核补丁",
        )
        result = json.loads(forge_history.checked(root, "outcome.json", row["sha"]))
        version = s.by_id("forge_version", result.get("version", result["prior"]))
        require(version and version["key"] == scope, "工具范围不符")
        from .research_flow import check_version

        check_version(s, version)
    meta = json.loads(forge_history.checked(root, "source.json", result["input"]))
    original = forge_sources.sources(forge_history.checked(root, "input.whl", meta["sha256"]))
    source = forge_program.compile_tool(version["rules"])
    require(sha256(source.encode()).hexdigest() == version["sha"], "工具已变化")
    revised = forge_program.apply(original, source)
    require(
        forge.patch(original, revised).encode()
        == forge_history.checked(root, "changes.diff", result["patch"]),
        "补丁不一致",
    )
    audit = forge_program.verify(original, revised)
    lines = sorted({line for rows in audit.values() if rows[0] for line in rows[0][4]})
    with database(db) as s:
        require(
            forge.snapshot(s, args.project, args.expected, args.library, audit=True)[3] == binding,
            "项目已变化",
        )
    report = compare(original, revised, lines)
    if (
        report["status"] == "uncovered"
        and report["original"].get("origin")
        and report["original"].get("symbol")
    ):
        from .forge_recovery import investigate

        report["recovery"] = investigate(root, original, revised, report["original"])
    report.update(run=token, package=meta["package"], evidence=row["sha"])
    with database(db) as s:
        require(
            forge.snapshot(s, args.project, args.expected, args.library, audit=True)[3] == binding,
            "项目已变化",
        )
        probe = s.put("forge_probe", token, report=report)["id"]
        label = {
            "observed": "已覆盖部分调用，返回值一致",
            "different": "对照出现差异",
            "unstable": "原版不稳定",
            "uncovered": "未取得可比较调用",
        }[report["status"]]
        message = f"Nivri 隔离运行 · {meta['package']} · {label}。复核记录 {probe}。"
        recovery = report.get("recovery", {})
        if "folder" in recovery:
            message += f"另有运行时候选，未经采纳。forge/{token}/{recovery['folder']}/runtime.diff"
        service.execute(
            s,
            dict(
                op="note",
                key=args.project,
                expected=p["id"],
                kind="evidence",
                role=p["owner"],
                message=message,
            ),
        )
        return dict(probe=probe, **report)
