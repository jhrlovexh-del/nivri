"""Explicit project scope and source links for knowledge. Never infer a link from prose."""

from .store import fields, integer, require

SCOPE = {"project", "project_version", "evidence_ids"}
WITHDRAW = "withdraw_evidence"


def invalid(claim, project, notes):
    return [
        i
        for i in claim["evidence_ids"]
        if not project
        or project["version"] != claim["project_version"]
        or i not in notes
        or notes[i]["key"] != claim["project"]
        or notes[i]["version"] != claim["project_version"]
        or notes[i]["note_type"] != "evidence"
        or "superseded_by" in notes[i]
        or "withdrawn" in notes[i]
    ]


def bind(s, d, previous, data):
    from .evidence import notes

    if not SCOPE.intersection(d) and not (previous and previous.get("evidence_ids")):
        return
    require(data["layer"] == "knowledge" and SCOPE <= d.keys(), "项目结论需要项目、项目版本和证据编号")
    require(
        d.get("intent") == "confirmed" and not d.get("shared"), "请确认本成员的项目结论，不自动共享"
    )
    fields(d, "project project_version")
    ids = d["evidence_ids"]
    require(
        type(ids) is list
        and 1 <= len(ids) <= 8
        and all(type(i) is int and i > 0 for i in ids)
        and len(ids) == len(set(ids)),
        "请选择同一项目的一至八份有效证据",
    )
    p = s.last("project", d["project"])
    if previous:
        require(previous.get("project") == d["project"], "不能转移原结论的项目范围")
    data.update({k: d[k] for k in SCOPE})
    require(
        not invalid(data, p, notes(s, d["project"])), "请核对项目和证据版本，旧材料不可作为新结论的依据"
    )


def check_links(s, items):
    from .evidence import notes

    sources = None
    projects = {}
    for item in items:
        if item["state"] == "archived" or not item.get("evidence_ids"):
            continue
        if sources is None:
            sources = notes(s)
        key = item["project"]
        if key not in projects:
            projects[key] = s.last("project", key)
        outdated = invalid(item, projects[key], sources)
        if outdated:
            item.update(state="recheck", invalid_sources=outdated)


def annotate(rows, items):
    for item in items:
        for i in item.get("evidence_ids", []):
            if i in rows and rows[i]["key"] == item["project"]:
                rows[i].setdefault("claims", []).append(
                    dict(id=item["id"], role=item["role"], state=item["state"])
                )
    return list(rows.values())


def preview(s, d):
    from .evidence import notes

    require(set(d) == {"op", "key", "expected", "note", "why"}, "请核对撤回范围")
    fields(d, "key why")
    p = s.last("project", d["key"])
    require(p and p["id"] == integer(d["expected"], 1), "项目已更新")
    row = notes(s, d["key"]).get(integer(d["note"], 1))
    require(
        row
        and row["note_type"] == "evidence"
        and row["version"] == p["version"]
        and "superseded_by" not in row
        and "withdrawn" not in row,
        "只能撤回本项目当前有效的证据",
    )
    retired = {x["target"] for x in s.get("retire")}
    affected = [
        dict(id=x["id"], role=x["role"])
        for x in s.get("remember")
        if row["id"] in x.get("evidence_ids", []) and x["id"] not in retired
    ]
    return dict(
        id=row["id"],
        title=p["title"],
        version=p["version"],
        project=p["key"],
        project_id=p["id"],
        message=row["message"],
        why=d["why"].strip(),
        affected=affected,
    )


def withdraw(s, view):
    return s.put(
        "withdrawal", view["project"], note=view["id"], project_id=view["project_id"], why=view["why"]
    )
