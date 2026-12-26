"""Explicit project scope and source links for knowledge. Never infer a link from prose."""

from collections import defaultdict
from datetime import datetime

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


def _past_conflicts(s, items, sources):
    """Recover overlapping project disagreements from the event log, including old exports."""
    groups = defaultdict(list)
    for item in items:
        if item.get("evidence_ids"):
            groups[
                (item["role"], item["project"], item["project_version"], item["scope"], item["key"])
            ].append(item)
    retired = {x["target"]: x["id"] for x in s.get("retire")}
    for group in groups.values():
        if len({x["fact"] for x in group}) < 2:
            continue
        # Two writes may share a timestamp. Retirements and source changes use event order.
        active = []
        for new in group:
            start = datetime.fromisoformat(new["at"])
            active = [
                (row, end, until) for row, end, until in active if new["id"] < end and start < until
            ]
            for old, _, _ in active:
                if old["fact"] != new["fact"]:
                    old.setdefault("conflict_with", new["id"])
                    new.setdefault("conflict_with", old["id"])
            ends = [retired.get(new["id"], float("inf"))]
            for i in new["evidence_ids"]:
                source = sources.get(i)
                if not source:
                    ends.append(new["id"])
                    break
                ends.extend(source[k] for k in ("superseded_by", "withdrawn") if k in source)
            active.append((new, min(ends), datetime.fromisoformat(new["until"])))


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
    if sources is not None:
        _past_conflicts(s, items, sources)


def annotate(rows, items):
    for item in items:
        for i in item.get("evidence_ids", []):
            if i in rows and rows[i]["key"] == item["project"]:
                rows[i].setdefault("claims", []).append(
                    dict(id=item["id"], role=item["role"], state=item["state"])
                )
    return list(rows.values())


def _uses(s, source, ids):
    """Project explicit links only. Keep other prompts, replies and targets out of the permit."""
    from . import engine, handoff

    note = source["id"]
    uses = []
    for run in engine.runs(s, project=source["key"]):
        if run["version"] != source["version"]:
            continue
        claims = sorted(ids.intersection(run.get("memory_ids", [])))
        direct = note in run["evidence"] or note in run.get("dependencies", [])
        if direct or claims or note in run["current_evidence"]:
            uses.append(
                dict(
                    kind="run",
                    id=run["id"],
                    state=run["status"],
                    role=run["role"],
                    claims=claims,
                    historical=run["outdated"],
                    direct=direct,
                )
            )

    if ids:
        for event in s.get("reuse"):
            if event.get("entry") in ids:
                uses.append(
                    dict(kind="reuse", id=event["id"], role=event["role"], claims=[event["entry"]])
                )
        related = {}
        # Jobs are in insertion order. A review points to the original job, even on retry.
        for job in handoff.rows(s, project=source["key"]):
            if job["version"] != source["version"]:
                continue
            parent = job["parent"]
            claims = related.get(parent) if parent else sorted(ids.intersection(job["memory_ids"]))
            if not claims:
                continue
            related[job["id"]] = claims
            channel = job.get("channel", {})
            uses.append(
                dict(
                    kind="review" if parent else "job",
                    id=job["id"],
                    state=job["status"],
                    role=job["role"],
                    claims=claims,
                    parent=parent,
                    sent=bool(s.last("handoff_sent", str(job["id"]))),
                    phase=channel.get("phase"),
                    opened=channel.get("opened", False),
                )
            )
    return sorted(uses, key=lambda x: x["id"])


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
    linked = {
        x["id"]: x["role"]
        for x in s.get("remember")
        if row["id"] in x.get("evidence_ids", [])
        and x.get("project") == row["key"]
        and x.get("project_version") == row["version"]
    }
    # Retirement blocks new use, but it cannot retract an earlier disclosure.
    affected = [dict(id=i, role=role) for i, role in linked.items() if i not in retired]
    uses = _uses(s, row, set(linked))
    from .source_revisions import related

    goals = related(s, row["key"], row["id"])
    for use in uses:
        archived = [i for i in use["claims"] if i in retired]
        if archived:
            use["archived_claims"] = archived
    return dict(
        id=row["id"],
        title=p["title"],
        version=p["version"],
        project=p["key"],
        project_id=p["id"],
        message=row["message"],
        why=d["why"].strip(),
        affected=affected,
        **(dict(linked_goals=goals) if goals else {}),
        uses=uses,
    )


def withdraw(s, view):
    return s.put(
        "withdrawal", view["project"], note=view["id"], project_id=view["project_id"], why=view["why"]
    )
