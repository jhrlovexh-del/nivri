"""Append-only project evidence. Only an explicit correction supersedes a prior source."""

import re

from .learning import text
from .store import integer, require


def notes(s, key=None):
    rows = {row["id"]: row for row in s.get("note", key)}
    for row in reversed(rows.values()):
        if "replaces" not in row:
            continue
        old = rows.get(row["replaces"])
        require(
            old
            and old["id"] < row["id"]
            and "superseded_by" not in old
            and old["note_type"] == row["note_type"] == "evidence"
            and old["key"] == row["key"]
            and old["version"] == row["version"],
            "证据修订链不完整，请核对备份",
        )
        old.update(superseded_by=row["id"], latest=row.get("latest", row["id"]))
    return rows


def revise(s, role, key, d):
    require(
        set(d) == {"op", "role", "key", "expected", "replaces", "message", "source", "why"},
        "请指定原证据、新材料、来源和更正原因",
    )
    p = s.last("project", key)
    require(p and p["id"] == integer(d["expected"], 1), "项目已变更，请刷新")
    old = notes(s, key).get(integer(d["replaces"], 1))
    require(
        old
        and old["note_type"] == "evidence"
        and old["version"] == p["version"]
        and old["role"] == role
        and "superseded_by" not in old,
        "只能更正同一项目、版本和关联成员下尚未替代的证据",
    )
    data = text(d, "message source why")
    require(data["message"] != old["message"], "新材料与原证据相同")
    return s.put(
        "note",
        key,
        role=role,
        note_type="evidence",
        project_id=p["id"],
        version=p["version"],
        replaces=old["id"],
        **data,
    )


def annotate(row, sources):
    """Separate sources sent to the model from literal references in its reply."""
    ids = row.setdefault("evidence", [])
    latest = []
    for i in ids:
        note = sources.get(i)
        if (
            not note
            or note["key"] != row["project"]
            or note["version"] != row["version"]
            or note["note_type"] != "evidence"
        ):
            row["missing_evidence"] = True
            continue
        latest.append(note.get("latest", i))
    row["current_evidence"] = latest
    row["outdated"] = latest != ids
    refs = list(dict.fromkeys(int(x) for x in re.findall(r"\[([0-9]{1,18})\]", row.get("text", ""))))
    row["cited"] = [i for i in refs if i in ids]
    row["unmatched"] = [i for i in refs if i not in ids]
