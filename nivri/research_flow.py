"""Promote sealed, reproducible patches through normal gates. Never sign a review."""

import json
import re
from pathlib import Path
from types import SimpleNamespace

from . import forge_history, workflow
from .store import database, integer, require


def check_task(s, p, meeting):
    if not meeting:
        return None
    task = s.last("meeting_task", meeting)
    require(
        task
        and task["project"] == p["key"]
        and task["project_id"] == p["id"]
        and task["decision"] == s.last("decide", meeting)["id"],
        "会议待办已变化",
    )
    from .handoff import rows
    from .meeting_task import feedback

    require(feedback(s, meeting, rows(s, project=p["key"]))["status"] == "pending", "待办已有执行记录")
    return task


def promote(db, d):
    """Bring an earlier sealed run into its original project, without re-running search."""
    import time
    from hashlib import sha256

    from . import forge, forge_program, forge_sources

    require(
        set(d) == {"op", "key", "expected", "run"} and re.fullmatch("[a-f0-9]{32}", d["run"]),
        "无效研究记录",
    )
    start = time.monotonic()
    token = d["run"]
    folder = db.parent / "forge" / token
    require(folder.resolve() == folder.absolute(), "产物目录已变化")
    with database(db) as s:
        p, _, _, binding = forge.snapshot(s, d["key"], integer(d["expected"], 1), False)
        row = s.last("forge_result", token)
        require(
            row and row["project"] == p["id"] and row["status"] == "reviewed", "仅能复核原项目本轮差异"
        )
        result = json.loads(forge_history.checked(folder, "outcome.json", row["sha"]))
        tool = s.by_id("forge_version", result.get("version", result["prior"]))
        check_version(s, tool)
        require(tool, "工具记录缺失")
        previous = files(s, dict(run=token, revision=p["id"], seal=row["sha"], tool=tool["id"]))
    source = forge_program.compile_tool(tool["rules"])
    require(sha256(source.encode()).hexdigest() == tool["sha"], "工具已变化")
    meta = json.loads(forge_history.checked(folder, "source.json", result["input"]))
    original = forge_sources.sources(forge_history.checked(folder, "input.whl", meta["sha256"]))
    revised = forge_program.apply(original, source)
    require(forge.patch(original, revised) == previous, "回放差异不一致")
    audit = forge_program.verify(original, revised)
    require(
        all(result[k] == v for k, v in forge.receipt(original, revised, audit).items()),
        "复核结果已变化",
    )
    with database(db) as s:
        require(forge.snapshot(s, d["key"], p["id"], False)[3] == binding, "项目已变化")
        number = submit(s, p, result, row["sha"], "", time.monotonic() - start)
        return dict(round=number, replay=True)


def launch(db, d):
    from .forge import run

    require(
        set(d) == {"op", "key", "expected", "package", "release", "library", "meeting"}
        and type(d["library"]) is bool,
        "请确认公开包与复用范围",
    )
    require(type(d["meeting"]) is str and type(d["release"]) is str, "请核对会议与版本")
    with database(db) as s:
        p = s.last("project", d["key"])
        require(p and p["id"] == integer(d["expected"], 1) and p["stage"] <= 4, "项目版本或阶段已变化")
        check_task(s, p, d["meeting"])
    return run(
        db,
        SimpleNamespace(
            project=d["key"],
            expected=d["expected"],
            public=d["package"],
            release=d["release"] or None,
            library=d["library"],
            meeting=d["meeting"],
            recheck=False,
        ),
    )


def check_version(s, tool):
    require(tool, "工具记录缺失")
    while True:
        require(not s.last("forge_reject", str(tool["id"])), "工具已被独立复核停用")
        if not tool["parent"]:
            return
        previous = s.by_id("forge_version", tool["parent"])
        require(
            previous and previous["id"] < tool["id"] and previous["key"] == tool["key"], "工具历史异常"
        )
        tool = previous


def files(s, link):
    token = link["run"]
    require(re.fullmatch("[a-f0-9]{32}", token), "无效研发编号")
    path = s.conn.execute("pragma database_list").fetchone()[2]
    require(path, "缺少原始工作区")
    base = Path(path).parent.resolve()
    folder = base / "forge" / token
    require(folder.resolve() == folder, "产物目录已变化")
    row = s.last("forge_result", token)
    require(
        row
        and row["status"] == "reviewed"
        and row["project"] == link["revision"]
        and row["sha"] == link["seal"],
        "候选来源已变化",
    )
    try:
        result = json.loads(forge_history.checked(folder, "outcome.json", link["seal"]))
        require(
            result["run"] == token and result["changed"] > 0 and result["before"] > result["after"],
            "没有可交付修改",
        )
        source = json.loads(forge_history.checked(folder, "source.json", result["input"]))
        forge_history.checked(folder, "input.whl", source["sha256"])
        forge_history.checked(folder, "protocol.json", result["protocol"])
        forge_history.checked(folder, "review.json", result["review"])
        tool = s.by_id("forge_version", result.get("version", result["prior"]))
        check_version(s, tool)
        require(tool and tool["id"] == link["tool"], "工具版本不符")
        forge_history.checked(
            folder, "candidate.py" if "upgrade" in result else "prior.py", tool["sha"]
        )
        return forge_history.checked(folder, "changes.diff", result["patch"]).decode()
    except OSError as exc:
        raise ValueError("研发产物缺失，请恢复原工作区") from exc


def submit(s, p, result, seal, meeting, seconds):
    """Called inside the result transaction. Record each gate with actual observations."""
    task = check_task(s, p, meeting)
    link = dict(
        run=result["run"],
        revision=p["id"],
        seal=seal,
        tool=result.get("version", result["prior"]),
        package=result["package"],
        meeting=meeting,
    )
    files(s, link)
    key = p["key"]
    summary = f"{result['package']} · {result['files']} 个文件，告警 {result['before']} → {result['after']}，修改 {result['changed']} 个文件"
    learn = (
        f"搜索 {result['attempts']} 次。" if result.get("attempts") else "仅调用已存工具，无新搜索。"
    )
    proofs = [
        None,
        dict(
            proof=summary,
            value=p["goal"],
            alternative="保留原件并人工排查",
            displaced="只读公开源码，不进行上游修改",
            why_now="本次检查已复现编译告警",
            stop="语义变化、无改善或产物变化时停止",
            salvage="保留原始包、失败记录与差异",
            cost=f"本机运行 {seconds:.2f} 秒，无模型调用",
            minutes=max(1, int(seconds // 60) + 1),
            test="双解释器对照与静态复核，另需独立验收",
        ),
        dict(proof=learn + f" 工具记录 #{link['tool']}"),
        dict(proof=f"双版本编译对照 {result['review']}"),
        dict(proof=f"差异 {result['patch']}"),
        dict(
            proof=summary,
            artifact=f"forge/{link['run']}/changes.diff",
            selfcheck="编译前后 AST 与字节码对照，静态诊断减少",
            failure_case=f"原件 {result['input']} 有 {result['before']} 条告警",
            assumption="限公开发行包中的 Python 源文件",
            unknowns=f"未双版本检查 {result['unsupported']} 个文件，未验证完整上游功能。",
        ),
    ]
    while p["stage"] < 5:
        stage = p["stage"] + 1
        data = dict(expected=p["id"], version=p["version"], stage=stage, **proofs[stage])
        workflow.project(s, p["owner"], key, "advance", data, research=link if stage == 5 else None)
        p = s.last("project", key)
    if task:
        s.put("meeting_research", meeting, task=task["id"], run=link["run"], summary=summary)
    return p["id"]


def team_lesson(s, p, d):
    require(p["stage"] == 6 and p.get("review_id"), "需先完成独立复核与交付")
    review = s.by_id("review", p["review_id"])
    require(
        review
        and review["round"] == p["previous"]
        and review["key"] == p["key"]
        and review["result"] == "pass"
        and review["role"] not in [p["owner"], *p["contributors"]],
        "缺少本轮独立复核",
    )
    from .learning import text
    from .work_records import verify_delivery

    verify_delivery(s, p)
    return s.put(
        "team_lesson",
        p["key"],
        delivery=p["id"],
        review=review["id"],
        tool=p.get("research", {}).get("tool"),
        **text(d, "method applies stop"),
    )["id"]
