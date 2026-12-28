"""Foreground public research. No model, member dispatch, installation or remote write."""

import difflib
import inspect
import time
import uuid
from hashlib import sha256
from zipfile import BadZipFile

from . import forge_history, forge_sources, project_research, service, team, workshop
from . import forge_program as program
from .store import database, digest, encode, require


def save(folder, name, content):
    raw = (
        content
        if isinstance(content, bytes)
        else (content if isinstance(content, str) else encode(content)).encode()
    )
    with (folder / name).open("xb") as out:
        out.write(raw)
    return sha256(raw).hexdigest()


def active_version(s, scope):
    # A failed ancestor also invalidates descendants which embed its operations.
    current = s.last("forge_version", scope)
    selected = current
    while current:
        parent = s.by_id("forge_version", current["parent"]) if current["parent"] else None
        require(
            not current["parent"]
            or (parent and parent["key"] == scope and parent["id"] < current["id"]),
            "方法历史异常",
        )
        if s.last("forge_reject", str(current["id"])):
            selected = parent
        current = parent
    return selected


def snapshot(s, key, expected, library, *, audit=False):
    p = s.last("project", key) if audit else project_research.current(s, key)
    require(p, "缺少项目")
    require(p["id"] == expected, "项目版本已变化")
    revision = p.get("research", {}).get("revision", expected)
    scope = str(p["owner"]) if library else f"local-{revision}"
    prior = active_version(s, scope)
    return p, scope, prior, digest([p, team.member(s, p["owner"]), prior])


def receipt(files, changed, review):
    return dict(
        files=len(files),
        changed=sum(files[p] != changed[p] for p in files),
        unsupported=sum(not all(rows) for rows in review.values()),
        before=sum(rows[0][1] for rows in review.values() if rows[0]),
        after=sum(rows[0][2] for rows in review.values() if rows[0]),
    )


def patch(files, changed):
    return "".join(
        line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
        for name, text in files.items()
        if text != changed[name]
        for line in difflib.unified_diff(
            text.splitlines(True), changed[name].splitlines(True), "a/" + name, "b/" + name
        )
    )


def experiment(folder, files, prior, run, cases):
    active = prior and prior["rules"]
    rules = active or []
    if rules:
        source = program.compile_tool(rules)
        require(save(folder, "prior.py", source) == prior["sha"], "工具编译版本已变化")
        applied = program.apply(files, source)
        audit = program.verify(files, applied)
        run["reuse"] = receipt(files, applied, audit)
        run["effective_reuse"] = run["reuse"]["after"] < run["reuse"]["before"]
        run["reuse_review"] = save(folder, "reuse.json", audit)
        run["reuse_patch"] = save(folder, "reuse.diff", patch(files, applied))
    else:
        applied = files
        audit = program.verify(files, files)
        save(folder, "baseline.json", audit)
    missed = {p: files[p] for p, rows in audit.items() if all(rows) and rows[0][2]}
    run["missed"] = list(missed)
    if missed:
        # Learn only on residual diagnostics. The original program is replayed
        # from scratch with its rules first, so an upgrade cannot erase prior edits.
        search = program.learn({p: applied[p] for p in missed})
        run["search"] = save(folder, "search.json", search)
        run["attempts"] = search["attempts"]
        if search["rules"]:
            try:
                candidate = rules + search["rules"]
                tool = program.compile_tool(candidate)
                sha = save(folder, "candidate.py", tool)
                revised = program.apply(files, tool)
                check = program.verify(files, revised)
                require(
                    all(check[p][0][2] <= audit[p][0][2] for p in files if audit[p][0]), "旧能力退化"
                )
                require(any(check[p][0][2] < audit[p][0][2] for p in missed), "没有新增修复")
                run["regressions"] = forge_history.replay(folder.parent, cases, tool)
                rules = candidate
                run["upgrade"] = sha
                applied, audit = revised, check
            except ValueError as exc:
                run["rejected"] = str(exc)[:100]
                run["retained"] = run["prior"]
    run["review"] = save(folder, "review.json", audit)
    run["patch"] = save(folder, "changes.diff", patch(files, applied))
    run.update(receipt(files, applied, audit))
    return rules


def run(db, args):
    if args.recheck:
        require(db.is_file() and not args.release, "离线复核需要已有项目且不指定发布版本")
        with database(db) as s:
            _, _, prior, _ = snapshot(s, args.project, args.expected, args.library, audit=True)
            require(prior, "无可复核版本")
        source = program.compile_tool(prior["rules"])
        require(sha256(source.encode()).hexdigest() == prior["sha"], "工具版本已变化")
        return dict(
            version=prior["id"],
            offline=True,
            regressions=forge_history.replay(
                db.parent / "forge", forge_history.history(db, prior), source, ablate=prior["rules"]
            ),
        )
    started = time.monotonic()
    package = forge_sources.project_name(args.public)
    require(db.is_file(), "请先初始化")
    token = uuid.uuid4().hex
    folder = db.parent / "forge" / token
    folder.mkdir(parents=True)
    with database(db) as s:
        p, scope, prior, binding = snapshot(s, args.project, args.expected, args.library)
        require(not s.last("forge_input", package), "同一公开项目已使用")
        protocol = dict(
            project=p["id"],
            package=package,
            release=args.release,
            meeting=getattr(args, "meeting", ""),
            binding=binding,
            library=args.library,
            prior=prior["id"] if prior else None,
            images=[workshop.REFERENCE_IMAGE, workshop.LEGACY_IMAGE],
            workers=[
                digest(inspect.getsource(m))
                for m in (program.author, program.oracle, program, forge_sources)
            ],
            order=["prior", "review", "learn-residual", "review"],
        )
        seal = save(folder, "protocol.json", protocol)
        s.put("forge_start", token, protocol=seal, project=p["id"], prior=protocol["prior"])
    result = dict(run=token, package=package, protocol=seal, prior=protocol["prior"])
    try:
        meta, raw, files = forge_sources.acquire(package, args.release)
        save(folder, "input.whl", raw)
        result["input"] = save(folder, "source.json", meta)
        stamps = sorted({digest(t.strip()) for t in files.values() if len(t.strip()) >= 128})
        require(stamps, "缺少独立源码")
        with database(db) as s:
            require(not s.last("forge_input", package), "已使用此项目")
            require(
                snapshot(s, args.project, args.expected, args.library)[3] == binding, "项目或方法已变化"
            )
            for stamp in stamps:
                require(not s.last("forge_seen", stamp), "包含已用源码，不计新项目")
            for stamp in stamps:
                s.put("forge_seen", stamp, run=token)
            s.put("forge_input", package, run=token, sha=meta["sha256"])
        rules = experiment(folder, files, prior, result, forge_history.history(db, prior))
        with database(db) as s:
            require(
                snapshot(s, args.project, args.expected, args.library)[3] == binding,
                "项目或方法已变化，停止采纳",
            )
            if "upgrade" in result:
                result["version"] = s.put(
                    "forge_version",
                    scope,
                    rules=rules,
                    sha=result["upgrade"],
                    run=token,
                    parent=result["prior"],
                )["id"]
            result["status"] = (
                "reviewed"
                if result["changed"]
                else "unresolved"
                if result["before"] or result["unsupported"]
                else "quiet"
            )
            result["seconds"] = round(time.monotonic() - started, 3)
            evidence = save(folder, "outcome.json", result)
            s.put("forge_result", token, sha=evidence, project=p["id"], status=result["status"])
            message = f"Nivri 本机编译检查 · {package} · 变更 {result['changed']} 个文件，告警 {result['before']} → {result['after']}，未能双版本检查 {result['unsupported']}。待人工复核，未运行项目。forge/{token} · {evidence}"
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
            from .incident import diagnose

            if result["unsupported"] or result["after"] or result.get("rejected"):
                diagnose(
                    s,
                    p["key"],
                    s.last("forge_result", token)["id"],
                    {"coverage": result["after"] + result["unsupported"]}
                    if not result.get("rejected")
                    else {"transfer": result["rejected"]},
                    context=dict(run=token, patch=result["patch"]),
                )
            if result["changed"] and p["stage"] <= 4:
                from .research_flow import submit

                result["round"] = submit(s, p, result, evidence, protocol["meeting"], result["seconds"])
        return result
    except (Exception, KeyboardInterrupt) as exc:
        failure = save(
            folder,
            "stopped.json",
            dict(
                result,
                error=type(exc).__name__,
                reason=str(exc)[:120] if type(exc) is ValueError else None,
            ),
        )
        with database(db) as s:
            failed = s.put("forge_result", token, sha=failure, project=p["id"], status="stopped")
            if s.last("project", p["key"])["id"] == p["id"]:
                from .incident import diagnose

                cause = (
                    "tool" if isinstance(exc, (OSError, workshop.RuntimeInterrupted)) else "uncertain"
                )
                diagnose(
                    s, p["key"], failed["id"], {cause: type(exc).__name__}, context=dict(run=token)
                )
        if isinstance(exc, (BadZipFile, workshop.RuntimeInterrupted)):
            raise ValueError("隔离运行或源码读取中止") from exc
        raise
