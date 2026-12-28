"""Bind an evidence brief to explicit current project notes, without following text as instructions."""

import re

from . import action_intent, evidence, section_planning, source_revisions
from .store import digest, integer, require

VERSION = "evidence-brief/1"
MISSING = "交接简报需要同一项目的两份有效证据，每行写成“事项：原文”。有多份时可写“根据证据 #3 和 #8 写一份交接简报”。"
STALE = "项目证据、分工或交接条件有变化，请重新核对。"
UNBOUND = "目标要求使用原件。普通写作没有绑定这些资料，未派工。可用「自动分工」按项目证据整理交接简报。"
BUDGET = 5
HINT = re.compile(
    r"(?:根据|依据|基于|按(?:照)?|参考|结合|从|引用|对照|读取|使用|把|利用|用|汇总|整理|提取|据)"
    r"[^。；;，,！？!?\n]{0,18}(?:证据|原件|原文|项目资料|记录|附件|文档|文件|材料|资料|表中数据)"
    r"|项目(?:中|里|内)?的?(?:证据|原件|记录|资料)|证据\s*[#＃]\s*\d+"
)
GOAL = re.compile(
    r"(?:请)?(?:帮我|给我)?(?P<team>(?:让|由|请)?团队)?"
    r"(?:根据|依据|基于|按照?|使用|用|对照|结合|把|将)"
    r"(?:(?:当前|本)?项目(?:中|里|内)?的?(?:两份|两条)?(?:证据|原件|记录|材料|资料)|"
    r"(?:项目)?证据[#＃](?P<a>[1-9]\d{0,8})(?:和|、|与|及|,|，)(?:证据)?[#＃](?P<b>[1-9]\d{0,8}))"
    r"(?:[，,])?(?:帮我|给我)?(?:撰写|写|整理成?|生成|起草|做|制作|汇总成?|编写|列出)"
    r"(?:一份|一篇|份|个|一张)?(?:项目)?(?:交接|核对|对照)(?:简报|报告|清单|说明|摘要)"
)
RECORD = re.compile(r"([A-Za-z0-9_\u4e00-\u9fff][\w -]{0,23}?)\s*[：:]\s*(.+)")
REASONS = {
    "同文": "原文相同，仅表示记录一致",
    "差异": "表述有差异，核对口径和依据",
    "缺项": "有材料缺项，先补原件",
}


def required(goal):
    return bool(isinstance(goal, str) and HINT.search(action_intent.mask_quotes(goal)))


def instruction(goal):
    brief = section_planning.sections(goal)
    topic = brief["topic"] if brief else goal
    match = GOAL.fullmatch(re.sub(r"\s+", "", topic).rstrip("。！!"))
    require(match, UNBOUND)
    numbers = [int(match[k]) for k in ("a", "b")] if match["a"] else []
    require(len(set(numbers)) == len(numbers), MISSING)
    return numbers, brief["labels"] if brief else [], bool(match["team"])


def records(note, side):
    output = {}
    for i, text in enumerate(note["message"].splitlines(), 1):
        if not text.strip():
            continue
        line = RECORD.fullmatch(text.strip())
        require(
            line and len(text) <= 240 and i <= 24 and not any(ord(c) < 32 for c in text),
            "证据需要逐行写成“事项：原文”，每行最多 240 字，最多 24 行。",
        )
        field = line[1].strip()
        require(field not in output, "同份证据中的事项重复，需先核清各自的口径。")
        output[field] = dict(
            key=f"{side}{i}", note=note["id"], line=i, quote=text, value=line[2].strip()
        )
    require(output, MISSING)
    return output


def classify(row):
    a, b = row["quotes"]
    if not a or not b:
        return "缺项"
    return "同文" if a["value"] == b["value"] else "差异"


def release_source(note):
    entry = note.get("release_origin")
    if entry is None:
        return None
    from .manifest_source import FILES

    require(type(entry) is dict and set(entry) == {"commit", "files", "snapshot"}, STALE)
    files = entry["files"]
    require(
        isinstance(entry["commit"], str)
        and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", entry["commit"])
        and isinstance(entry["snapshot"], str)
        and re.fullmatch(r"[0-9a-f]{64}", entry["snapshot"])
        and note.get("source") == "Git " + entry["commit"]
        and type(files) is list
        and 1 <= len(files) <= len(FILES)
        and all(name in FILES for name in files)
        and len(set(files)) == len(files),
        STALE,
    )
    return entry


def collect(s, p, goal, *, frozen=None):
    expected, topics, collaborative = instruction(goal)
    if frozen is None:
        current = evidence.notes(s, p["key"])
        candidates = [
            row["id"]
            for row in current.values()
            if row["project_id"] == p["id"]
            and row["note_type"] == "evidence"
            and "withdrawn" not in row
            and "superseded_by" not in row
        ]
        require(
            (expected and set(expected) <= set(candidates)) or (not expected and len(candidates) == 2),
            MISSING,
        )
        ids = expected or candidates
    else:
        ids = [integer(item["id"], 1) for item in frozen]
        require(len(set(ids)) == len(ids) == 2 and (not expected or expected == ids), STALE)
    sources = []
    origins = []
    contents = []
    for number, side in zip(ids, "AB", strict=True):
        note = s.by_id("note", number)
        require(
            note
            and note["key"] == p["key"]
            and note["project_id"] == p["id"]
            and note["note_type"] == "evidence"
            and note["version"] == p["version"],
            STALE,
        )
        sources.append(source_revisions.signature(s, note))
        origins.append(release_source(note))
        contents.append(records(note, side))
    if frozen is not None:
        require(digest(frozen) == digest(sources), STALE)
    topics = topics or list(dict.fromkeys([*contents[0], *contents[1]]))
    require(len(topics) <= 10, "一次最多对照 10 项，可在目标末尾指定“必须包含：事项一、事项二”。")
    rows = []
    for n, field in enumerate(topics, 1):
        row = dict(key=f"K{n}", field=field, quotes=[items.get(field) for items in contents])
        rows.append(dict(row, state=classify(row)))
    require(any(any(r["quotes"]) for r in rows), "所指事项在两份记录中均未找到，请核对事项名称。")
    chars = sum(len(q["quote"]) for row in rows for q in row["quotes"] if q)
    require(not collaborative or chars <= 950, "团队对照的原文过长，请明确本次要核对的事项。")
    result = dict(sources=sources, rows=rows, collaborative=collaborative)
    if any(origins):
        result["origins"] = origins
    return result


def check(s, run, *, history=False):
    project = s.by_id("project", integer(run["project_id"], 1))
    require(project and project["key"] == run["key"] and project["mode"] != "core", STALE)
    sources = run["material"]["sources"]
    require(all(ref["id"] < run["id"] for ref in sources), STALE)
    if not history:
        require(s.last("project", run["key"])["id"] == project["id"], STALE)
    current = collect(s, project, run["goal"], frozen=sources if history else None)
    require(digest(current) == digest(run["material"]), STALE)
    return current


def live(s, run):
    try:
        check(s, run)
        return True
    except source_revisions.ERRORS:
        return False


def public(data):
    return dict(
        title="交接简报",
        message=(
            "两名本机成员先独立选择要回查的事项，核对原文后复核。只有以下原文行和事项会进入本机请求。"
            if data["collaborative"]
            else "逐行对照，标出缺项和表述差异。需要独立判断时可写「请团队根据项目证据写一份交接简报」。"
        ),
        origin=" 与 ".join(f"证据 #{ref['id']}" for ref in data["sources"]),
        extracts=[
            dict(
                field=row["field"],
                lines=[
                    f"#{q['note']} 第 {q['line']} 行　{q['quote']}" if q else f"#{ref['id']} 未列出"
                    for q, ref in zip(row["quotes"], data["sources"], strict=True)
                ],
            )
            for row in data["rows"]
        ],
    )
