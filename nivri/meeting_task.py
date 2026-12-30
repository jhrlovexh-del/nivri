"""Materialize a chaired decision as one local request, never as permission to execute."""

from .store import fields, integer, require
from .team import member


def preview(s, d):
    require(
        set(d) == {"op", "meeting", "decision", "role", "project", "expected", "plan", "criteria"},
        "请核对决议和任务范围",
    )
    fields(d, "meeting project plan criteria")
    key = d["meeting"]
    decision = s.last("decide", key)
    require(
        decision and decision["id"] == integer(d["decision"], 1) and s.last("reveal", key),
        "缺少已揭示的正式决定",
    )
    require(not s.last("meeting_task", key), "该决议已有待办")
    p = s.last("project", d["project"])
    require(p and p["id"] == integer(d["expected"], 1), "项目已变化")
    who = member(s, integer(d["role"], 1))
    message = f"决议：{decision['decision']}\n计划：{d['plan']}\n验收：{d['criteria']}"
    fields(dict(message=message), "message")
    return dict(
        meeting=key,
        decision=decision["id"],
        project=p["key"],
        project_id=p["id"],
        title=p["title"],
        version=p["version"],
        role=who["number"],
        member_id=who["id"],
        name=who["name"],
        message=message,
    )


def commit(s, view):
    from .service import execute

    note = execute(
        s,
        dict(
            op="note",
            kind="request",
            key=view["project"],
            role=view["role"],
            expected=view["project_id"],
            message=view["message"],
        ),
    )
    return s.put("meeting_task", view["meeting"], note=note["id"], **view)


def feedback(s, key, jobs):
    task = s.last("meeting_task", key)
    if not task:
        return None
    research = s.last("meeting_research", key)
    if research and research["task"] == task["id"]:
        rework = s.last("meeting_rework", key)
        if rework and rework["run"] == research["run"]:
            task.update(status="fail", receipt=rework["review"], result=rework["proof"])
            return task
        p = s.last("project", task["project"])
        if p.get("research", {}).get("run") == research["run"]:
            review = s.last("review", p["key"])
            task.update(
                status="delivered"
                if p["stage"] >= 6
                else review["result"]
                if review and review["round"] == p["id"]
                else "submitted",
                receipt=p["id"],
                result=research["summary"],
            )
            return task
    latest = next((j for j in reversed(jobs) if j["note"] == task["note"]), None)
    if latest:
        task.update(status=latest["status"], job=latest["id"])
        if latest["status"] == "accepted" and latest["parent"]:
            reply = s.last("handoff_reply", str(latest["parent"]))
            task.update(receipt=reply["id"], result=reply["text"])
    else:
        task["status"] = (
            "pending"
            if (
                s.last("project", task["project"])["id"] == task["project_id"]
                and member(s, task["role"])["id"] == task["member_id"]
            )
            else "stale"
        )
    return task
