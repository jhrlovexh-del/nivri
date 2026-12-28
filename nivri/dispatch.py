"""Preview a draft without writing a note. Commit exactly one request and envelope."""

from . import handoff, output, profiles, wire
from .learning import text
from .store import digest, fields, integer, require
from .team import member


def preview(s, d, issued):
    require(
        set(d)
        - {"lesson", "json_object", "json_fields", "wire_sha256", "transfer_method", "use_team_rule"}
        == {"op", "role", "key", "expected", "message", "memory_ids"},
        "请重新核对派工",
    )
    fields(d, "key")
    project = s.last("project", d["key"])
    require(project and project["id"] == integer(d["expected"], 1), "项目已更新，请先刷新")
    role = integer(d["role"], 1)
    person = member(s, role)
    ids = d["memory_ids"]
    require(isinstance(ids, list), "请重新选择记忆")
    item = dict(key=d["key"], role=role, project_id=project["id"], **text(d, "message"))
    # Two open previews for the same draft cannot both create a ticket. A new
    # deliberate preview may repeat an ordinary, unpinned assignment after closure.
    previous = 0
    for note in s.get("note", item["key"]):
        if note["note_type"] == "request" and all(note[k] == v for k, v in item.items()):
            previous = note["id"]
            ticket = handoff._ticket(s, note)
            require(s.last("resolved", str(ticket)), "已有相同待办，请从原记录继续")
    job = dict(
        role=role,
        member_id=person["id"],
        **profiles.authorize(s, person, project),
        memory_ids=ids,
        deadline=(issued + handoff.WINDOW).isoformat(),
    )
    wire.prepare(s, d, item, job)
    output.contract(d, job)
    if "transfer_method" in d:
        require(d["transfer_method"] is True and job.get("json_fields"), "跨项目仅复用同结构字段检查")
        job["transfer_method"] = True
    if "lesson" in d:
        from .evolution import attach_lesson

        job["lesson"] = attach_lesson(s, item, d["lesson"], False, ids, None, job)
    handoff.prepare_checks(s, project, person, item, job, d)
    message = handoff._message(s, item, job)
    return dict(name=person["name"], message=message, job=job, previous=previous)


def commit(s, d, issued, view):
    from .service import execute

    row = execute(
        s,
        dict(
            op="note",
            key=d["key"],
            role=d["role"],
            expected=d["expected"],
            message=d["message"],
            kind="request",
        ),
    )
    change = {**d, "op": "handoff", "note": row["id"]}
    del change["role"], change["message"]
    envelope = handoff.prepare(s, change, issued)
    require(envelope["job"]["request_hash"] == digest(view["message"]), "内容已变化，请重新核对")
    return handoff.apply(s, envelope)
