"""Evidence scoped to the failed operation. Nothing here starts work or changes a member."""

from . import document_trace as trace
from . import mission_flow as flow
from . import section_editing, section_planning
from .store import digest

ENVIRONMENT = {
    "app_timeout",
    "unavailable",
    "timeout",
    "wrong_model",
    "service_error",
    "native_failed",
    "lab_offline",
    "lab_timeout",
    "lab_client",
}
DATA = {
    "lab_mismatch",
    "table_mismatch",
    "document_mismatch",
    "selection_mismatch",
    "calculation_mismatch",
    "stale",
}
EVALUATE = {"section_failed", "section_review", "bad_plan", "bad_review", "stalled"}
LABELS = {
    "capacity": ("输出达到上限", "缩短单段内容或改用能容纳完整输出的本机模型。不能据此判断内容对错。"),
    "environment": ("运行环境", "先检查服务、模型绑定或隔离执行器。尚无依据要求成员重做答案。"),
    "unknown": ("回执未确认", "先核对原服务的处理结果和用量，不重发请求。"),
    "budget": ("本轮资源用尽", "缩小范围，或重新评估预算。保留独立复核所需的调用。"),
    "input": ("原件或绑定变化", "核对原始资料和成员绑定，旧审批不能沿用。"),
    "evidence": ("证据不足", "先补齐可核对的原件，保留未决状态。"),
    "scope": (
        "撰写偏离栏目要求",
        "先核对未通过的栏目。可换用已验证能处理该体裁的撰写模型，保留独立复核。",
    ),
    "review": (
        "复核依据不合格",
        "核对引用的位置和理由，保留原稿。需要另一名独立复核者给出可核验的判断。",
    ),
    "merge": ("合稿有缺项", "先按指定栏目核对原稿和合稿，再独立复核。"),
    "plan": ("拆解未形成有效分工", "如已有明确栏目，可在目标末尾列出必含小节，让程序保留栏目和顺序。"),
    "unverified": ("停止原因未能重建", "核对原始回件与顺序，没有足够依据归因给成员。"),
}


def notice(kind):
    title, action = LABELS[kind]
    return dict(kind=kind, title=title, action=action)


def _replay(s, run, end, choose):
    events, assigned = trace.history(s, run, choose)
    if not events or events[-1]["id"] >= end["id"] or end.get("artifact"):
        return None
    reader = trace.Replay(run, events, assigned)
    try:
        flow.run(reader)
    except flow.Halt as why:
        if reader.remaining or str(why) != end["reason"]:
            return None
    else:
        return None
    by_id = {e["id"]: e for e in events}
    invalid = [e for e in events if e["action"] == "invalid"]
    if not invalid or events[-1]["action"] != "invalid":
        return None
    last = invalid[-1]
    reply = by_id[last["source"]]
    if reply["action"] != "response" or reply["id"] > last["id"]:
        return None
    stage = last["stage"]
    kind = {"复核": "review", "逐栏复核": "review", "拆解": "plan", "栏目检查": "scope"}.get(stage)
    if not kind:
        return None
    if reply.get("finish") == "length":
        return notice("capacity")
    matches = [
        by_id[e["source"]]
        for e in invalid
        if e["stage"] == stage
        and by_id[e["source"]]["role"] == reply["role"]
        and by_id[e["source"]].get("part") == reply.get("part")
        and not by_id[e["source"]].get("finish")
    ]
    if not matches:
        return None
    finding = notice(kind)
    if kind == "review":
        parent = by_id[reply["request"]]["parents"]
        if len(parent) == 1:
            artifact = by_id[parent[0]]
            if flow._deliverable(run["goal"], artifact["text"]):
                finding["also"] = notice("merge")
    return dict(
        **finding,
        role=reply["role"],
        part=reply.get("part"),
        receipts=[x["id"] for x in matches],
        seconds=round(sum(x["seconds"] for x in matches), 3),
        verified=True,
    )


def describe(s, run, end, code, choose):
    if code in ENVIRONMENT:
        return notice("environment")
    if code in DATA:
        return notice("input")
    if code in {"budget", "deadline"}:
        return notice("budget")
    if code in {"unresolved", "interrupted"}:
        return notice("unknown")
    if code == "truncated":
        return notice("capacity")
    if code == "uncertain":
        return notice("evidence")
    if not (
        code in EVALUATE
        and end
        and end["status"] == "blocked"
        and run.get("flow") == trace.VERSION
        and run.get("subscription") is False
    ):
        return None
    try:
        return _replay(s, run, end, choose) or notice("unverified")
    except (*trace.ERRORS, trace.Gap, RecursionError, AttributeError):
        return notice("unverified")


def _related(previous, goal):
    if previous == goal:
        return True
    # Compare only a declared genre. Never grade a member on the basis of an unrelated task.
    before = section_planning.sections(previous)
    after = section_planning.sections(goal)
    return bool(
        before
        and after
        and section_editing.HOST.search(before["topic"])
        and section_editing.HOST.search(after["topic"])
    )


def prior(s, p, goal, chosen):
    from . import missions

    previous = s.last("mission", p["key"])
    if not (
        previous
        and previous.get("project_id") == p["id"]
        and previous.get("flow") == trace.VERSION
        and previous.get("subscription") is False
    ):
        return None
    end = s.last("mission_end", str(previous["id"]))
    if not end or end.get("status") != "blocked" or end.get("reason") not in EVALUATE:
        return None
    try:
        if not _related(previous["goal"], goal):
            return None
        info = describe(s, previous, end, end["reason"], missions.choose)
        if not info or not info.get("verified"):
            return None
        archived = trace.archived_seats(s, previous)[1]
        if missions.choose(p, archived) != chosen:
            return None
        return dict(
            run=previous["id"],
            stage=info["title"],
            kind=info["kind"],
            count=len(info["receipts"]),
            action=info["action"],
            proof=digest([previous["id"], end["id"], info]),
        )
    except (*trace.ERRORS, trace.Gap, RecursionError, AttributeError):
        return None
