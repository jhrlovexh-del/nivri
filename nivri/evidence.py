"""Append-only project evidence. Only an explicit correction supersedes a prior source."""

import re
from bisect import bisect_right
from collections import defaultdict

from .learning import release_changes, text
from .store import integer, require

COMPARISON = (
    "\n比较原材料和补充材料的可信度。两方都未被确认取代。"
    "检查是否对应同一对象和口径，能否追到原始记录，能否独立复核。"
    "不能仅因日期更新、排序靠后、重复转述或旧答这么说就采信。"
    "首行只写一个词：更正、坚持、暂缓。"
    "原结论应改时选更正，原结论仍成立时选坚持，证据不足以取舍时选暂缓。"
    "第二行给出当前结论，暂缓时不选定答案，写清需要补查什么。"
    "随后用双方各自的[编号]和原文细节解释取舍。"
)
SOURCES_FIRST = (
    "\n先评估依据，再下判断。用三行简短回答，不抄题。"
    "\n第一行：用双方各自的[编号]与具体细节，比较来源是否可查、是否符合问题的范围和口径。"
    "新旧、排序、转述次数都不能决定真伪。"
    "\n第二行：给出有依据的当前结论。若无法取舍，不选答案，写明还要查什么。"
    "\n最后一行：写“判断：”并选择一个词。"
    "原结论仍有依据选坚持，依据不足或同等可信且冲突选暂缓，应改原结论选更正。"
)


FULL_WIDTH_ASCII = {ord("！") + i: ord("!") + i for i in range(94)}


def locator(value):
    """Compare local evidence labels without rewriting the original or folding case."""
    # A superscript, enclosed number or Roman numeral can identify a different record.
    return value.translate(FULL_WIDTH_ASCII).strip()


def comparison(old, other, evidence, ids):
    """Attach the roles of the sources, never their rank or a preferred answer."""
    other = integer(other, 1)
    require(
        not old["outdated"]
        and old["evidence"]
        and other in ids
        and [i for i in ids if i != other] == old["evidence"],
        "请保留原材料，并选择一条不同的补充证据",
    )
    for item, i in zip(evidence, ids, strict=True):
        item["分组"] = "补充材料" if i == other else "原材料"
    return other


def judgment(text, sources_first=False):
    """Read a stated choice only. This is not a factual or semantic check."""
    lines = text.strip().split("\n")
    line = lines[-1 if sources_first else 0].strip()
    match = re.fullmatch(r"(?:判断\s*[:：]\s*)?(更正|坚持|暂缓)[。.]?", line)
    return match[1] if match else None


END_EVENTS = ("superseded_by", "withdrawn", "release_ended")


def available(row, version):
    return (
        row is not None
        and row.get("note_type") == "evidence"
        and row.get("version") == version
        and not any(event in row for event in END_EVENTS)
    )


def notes(s, key=None):
    rows = {row["id"]: row for row in s.get("note", key)}
    # End the source at the first version change after it was recorded. The same
    # label can return, and old exports already contain the ordered project events.
    changes = defaultdict(list)
    if rows:
        for p in release_changes(s.get("project", key)):
            changes[p["key"]].append(p["id"])
    for row in reversed(rows.values()):
        if row.get("note_type") == "evidence":
            starts = changes[row["key"]]
            end = bisect_right(starts, row["id"])
            if end < len(starts):
                row["release_ended"] = starts[end]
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
    for event in s.get("withdrawal", key):
        row = rows.get(event["note"])
        require(
            row
            and row["key"] == event["key"]
            and row["id"] < event["id"]
            and row["note_type"] == "evidence"
            and "superseded_by" not in row
            and "withdrawn" not in row,
            "请核对撤回记录与原始证据",
        )
        row.update(withdrawn=event["id"], withdrawal_reason=event["why"])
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
        available(old, p["version"]) and old["role"] == role,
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


_LABEL = re.compile(r"\[([0-9]{1,18})\]")
_EXCERPT = re.compile(r" {0,3}>[ \t]+(.+)")


def _labels(row, materials):
    """Keep copied local-looking labels separate, occurrence by occurrence."""
    refs = {}
    quoted = {}
    originals = None
    # Diagnostic and judgment prompts are assembled separately from the saved question.
    ordinary = row.get("inquiry") not in ("diagnose", "judgment")
    for line in row.get("text", "").splitlines():
        if "[" not in line:
            continue
        excerpt = _EXCERPT.fullmatch(line)
        copied = False
        if ordinary and excerpt:
            body = excerpt[1].strip()
            if originals is None:
                originals = {
                    part.strip()
                    for source in [row.get("message", ""), *materials]
                    for part in source.splitlines()
                }
            copied = body in originals and any(ch.isalnum() for ch in _LABEL.sub("", body))
        for label in _LABEL.finditer(line):
            if copied:
                quoted[label[0]] = None
            else:
                refs[int(label[1])] = None
    return list(refs), list(quoted)


def annotate(row, sources):
    """Separate sources sent to the model from literal references in its reply."""
    ids = row.setdefault("evidence", [])
    latest = []
    materials = []
    for i in ids:
        note = sources.get(i)
        if (
            not note
            or note["key"] != row["project"]
            or note["version"] != row["version"]
            or note["note_type"] != "evidence"
            or "withdrawn" in sources[note.get("latest", i)]
        ):
            row["missing_evidence"] = True
            continue
        # Copied labels in the historical reply remain quotations after a version change.
        materials.append(note.get("message", ""))
        if "release_ended" in note:
            row["missing_evidence"] = True
            continue
        latest.append(note.get("latest", i))
    row["current_evidence"] = latest
    row["outdated"] = latest != ids
    # A diagnostic can depend on evidence it must not reveal to the model.
    if "dependencies" in row:
        parent = dict(project=row["project"], version=row["version"], evidence=row["dependencies"])
        annotate(parent, sources)
        row["outdated"] |= parent["outdated"]
        if parent.get("missing_evidence"):
            row["missing_evidence"] = True
    refs, row["quoted_labels"] = _labels(row, materials)
    row["cited"] = [i for i in refs if i in ids]
    row["unmatched"] = [i for i in refs if i not in ids]
    if ("compare" in row or row.get("inquiry") in ("check", "audit")) and row["status"] == "succeeded":
        row["judgment"] = judgment(row["text"], row.get("sources_first", False))
