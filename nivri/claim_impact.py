"""Explain a changed limit behind an explicitly cited, project-bound knowledge claim.

Only the two documented four-column forms are computable. All previous claims
remain subject to the existing evidence and approval checks.
"""

import re
from datetime import datetime

from . import evidence, learning
from . import selection_data as units
from .store import digest, fields, integer, require

_WIDTH = {i: i - 0xFEE0 for i in range(0xFF01, 0xFF5F)}
_PERIOD = re.compile(r"(?!0000)[0-9]{4}-(?:0[1-9]|1[0-2])")


def _parts(line):
    # Do not turn 10² into 102 or collapse separate metric identifiers.
    return tuple(field.strip() for field in line.translate(_WIDTH).split("|"))


def _amount(field):
    m = re.fullmatch(f"({units.NUMBER})\\s*({units.UNIT})", field)
    require(m and m[2] in units.UNITS, "缺少数值或单位尚未支持。")
    return units.scale(m[2])[0], units.numeric(m[1], m[2])


def _judge(note, subject, observed):
    hits = []
    for line, text in enumerate(note["message"].splitlines(), 1):
        fields = _parts(text)
        if fields[0] != subject[0]:
            continue
        require(len(fields) >= 2 and _PERIOD.fullmatch(fields[1]), "同一指标含不规范时期。")
        if fields[1] == subject[1]:
            hits.append((line, text, fields))
    require(len(hits) == 1 and len(hits[0][2]) == 4, "同一指标和时期没有唯一的条件行。")
    line, text, (_, _, condition, threshold) = hits[0]
    op = units.RELATIONS.get(condition)
    require(op in units.OP, "需要人工核对判据。")
    dimension, limit = _amount(threshold)
    require(observed[0] == dimension, "原读数与门槛的量纲不同。")
    passed = units.OP[op](observed[1], limit)
    return dict(
        line=line,
        text=text,
        line_hash=digest(text),
        condition=op,
        limit=threshold,
        verdict="通过" if passed else "退回",
    ), (op, limit)


def _compare(claim, original, latest, project):
    require(len(claim["evidence_ids"]) == 1, "多份依据需要逐项复核。")
    require(
        original
        and latest
        and original["id"] == claim["evidence_ids"][0]
        and original["id"] < claim["id"] < original.get("superseded_by", 0) <= latest["id"]
        and original.get("version") == claim["project_version"] == project["version"]
        and original.get("note_type") == "evidence"
        and "release_ended" not in original
        and evidence.available(latest, project["version"]),
        "来源已撤回、缺失或版本失效。",
    )
    fields = _parts(claim["fact"])
    require(
        claim["fact"].splitlines() == [claim["fact"]]
        and len(fields) == 4
        and fields[0]
        and _PERIOD.fullmatch(fields[1]),
        "请核对原文的指标、时期和判定。",
    )
    subject = fields[:2]
    observed = _amount(fields[2])
    before, old = _judge(original, subject, observed)
    require(fields[3] == before["verdict"], "旧判定与原件不符，须先复核原结论。")
    after, new = _judge(latest, subject, observed)
    state = "unchanged" if old == new else "same_decision"
    if before["verdict"] != after["verdict"]:
        state = "revise"
    return dict(
        state=state,
        metric=fields[0],
        period=fields[1],
        observation=fields[2],
        before=before,
        after=after,
        reason="仍需确认新依据，原批准不沿用。",
    )


def preview(s, role, project):
    """Read-only. Include non-computable dependencies, never search unrelated personal text."""
    integer(role, 1)
    fields({"project": project}, "project")
    p = s.last("project", project)
    if not p:
        return []
    notes = evidence.notes(s, project)
    out = []
    for row in learning.visible(s, role, project):
        if (
            row.get("project") != project
            or row["role"] != role
            or row["layer"] != "knowledge"
            or row["state"] == "archived"
        ):
            continue
        for source in row.get("evidence_ids", []):
            old = notes.get(source)
            if evidence.available(old, p["version"]):
                continue
            target = old.get("latest") if old else None
            item = dict(
                claim=row["id"],
                key=row["key"],
                fact=row["fact"],
                version=row["project_version"],
                source=source,
                target=target,
                needs_approval=True,
            )
            try:
                require(
                    datetime.fromisoformat(row["until"]) > s.now and not row.get("conflict_with"),
                    "旧判定已到复核期或存在未裁定的冲突。",
                )
                item.update(_compare(row, old, notes.get(target), p))
            except ValueError as error:
                item.update(state="needs_review", reason=str(error))
            out.append(item)
    return out


def report(s, request):
    """Local owner command. Do not expose source material via member or blind-review routes."""
    require(set(request) == {"op", "key", "expected", "role"}, "请指定项目、项目记录号和角色。")
    fields(request, "key")
    p = s.last("project", request["key"])
    require(p and integer(request["expected"], 1) == p["id"], "项目已变更，请重新核对。")
    items = preview(s, request["role"], p["key"])
    states = ("revise", "same_decision", "unchanged", "needs_review")
    return dict(
        project_id=p["id"],
        version=p["version"],
        items=items,
        counts={state: sum(item["state"] == state for item in items) for state in states},
    )
