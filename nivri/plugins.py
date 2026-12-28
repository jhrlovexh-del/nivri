"""Local plugin functions take only caller-selected records. No model, account, or project access."""

import re
from collections import defaultdict
from datetime import datetime, timezone
from itertools import combinations

from .store import encode, require


def _text(value, limit=256):
    require(
        type(value) is str
        and 0 < len(value) <= limit
        and value.isprintable()
        and value == value.strip(),
        "标识为空、过长或含不可见字符",
    )
    return value


def _list(items):
    require(
        type(items) is list and len(items) <= 500 and all(type(r) is dict for r in items),
        "一次最多核对 500 条记录",
    )
    return items


def _unique(rows, key):
    found = {}
    for row in _list(rows):
        k = key(row)
        require(k not in found, "同一记录出现多次，请先核实来源")
        found[k] = row
    return found


def _reviews(previous, current, repo, github):
    _text(repo)

    def parse(values):
        def identity(row):
            if github:
                origin = row["base"]["repo"]["full_name"]
                n = row["number"]
            else:
                require(type(row["project_id"]) is int and row["project_id"] > 0, "缺少项目编号")
                origin = str(row["project_id"])
                n = row["iid"]
            require(origin == repo and type(n) is int and n > 0, "仓库或编号不一致")
            return n

        rows = _unique(values, identity)
        result = {}
        for n, item in rows.items():
            sha = item["head"]["sha"] if github else item["sha"]
            state = item["state"]
            require(
                re.fullmatch("[0-9a-f]{40}|[0-9a-f]{64}", sha)
                and state
                in (("open", "closed") if github else ("opened", "closed", "merged", "locked")),
                "无法验证版本或状态",
            )
            result[n] = (sha, state)
        return result

    old = parse(previous)
    now = parse(current)
    review = []
    unchanged = []
    inactive = []
    for n, (sha, state) in sorted(now.items()):
        if state not in ("open", "opened"):
            inactive.append(n)
        elif old.get(n) == (sha, state):
            unchanged.append(n)
        else:
            review.append(dict(request=n, head=sha, reason="changed" if n in old else "new"))
    return dict(
        review=review,
        unchanged=unchanged,
        inactive=inactive,
        absent_from_input=sorted(old.keys() - now.keys()),
        scope="head_only",
    )


def _papers(items):
    rows = _unique(items, lambda row: _text(row["id"]))
    groups = defaultdict(list)
    missing = []
    for key, row in rows.items():
        doi = row.get("DOI")
        if not doi:
            missing.append(key)
            continue
        doi = re.sub(r"^(?:doi:|https?://(?:dx\.)?doi\.org/)", "", _text(doi).lower())
        require(re.fullmatch(r"10\.[0-9]{4,9}/[^\s?#]+", doi), "DOI 无法核对")
        groups[doi].append(key)
    collisions = []
    for ids in groups.values():
        if len(ids) > 1:
            names = {_text(rows[k]["title"], 1500).casefold() for k in ids}
            collisions.append(dict(sources=sorted(ids), title_conflict=len(names) > 1))
    return dict(review=collisions, without_doi=sorted(missing), records=len(rows))


def _changes(pages, start):
    require(_list(pages), "缺少变化页")
    token = _text(start, 2048)
    seen = set()
    order = []
    for i, page in enumerate(pages):
        require(token not in seen and page["requested"] == token, "游标重复或缺页")
        seen.add(token)
        for event in _list(page["changes"]):
            require(len(order) < 500 and type(event["removed"]) is bool, "变化记录不完整或过多")
            order.append(
                dict(file=_text(event["fileId"]), review="access" if event["removed"] else "update")
            )
        at_end = i + 1 == len(pages)
        require(
            ("nextPageToken" in page) != at_end and ("newStartPageToken" in page) == at_end,
            "未读完全部变化",
        )
        token = _text(page["newStartPageToken" if at_end else "nextPageToken"], 2048)
    return dict(events=order, resume=token)


def _instant(raw, provider):
    if provider == "outlook":
        value = _text(raw["dateTime"])
        require(raw["timeZone"] == "UTC", "请先将 Outlook 事件换算为 UTC")
        if not re.search(r"(?:Z|[+-]\d\d:\d\d)$", value):
            value += "Z"
        require(value.endswith(("Z", "+00:00")), "UTC 偏移不符")
    else:
        value = _text(raw["dateTime"])
    require(
        "T" in value and re.search(r"(?:Z|[+-]\d\d:\d\d)$", value), "请提供明确时区的开始与结束时间"
    )
    return datetime.fromisoformat(value).astimezone(timezone.utc)


def _calendar(google, outlook):
    intervals = []
    for vendor, items in (("google", google), ("outlook", outlook)):
        for key, item in _unique(items, lambda row: _text(row["id"])).items():
            if vendor == "google":
                if item.get("status") == "cancelled" or item.get("transparency") == "transparent":
                    continue
            else:
                require(type(item["isCancelled"]) is bool, "缺少取消状态")
                if item["isCancelled"] or item["showAs"] == "free":
                    continue
            start, end = (_instant(item[field], vendor) for field in ("start", "end"))
            require(end > start, "日程结束时间有误")
            uid = item.get("iCalUID" if vendor == "google" else "iCalUId")
            intervals.append((start, end, vendor, key, None if uid is None else _text(uid, 1024)))
    conflicts = []
    duplicates = []
    for a, b in combinations(sorted(intervals), 2):
        if b[0] >= a[1]:
            continue
        require(len(conflicts) + len(duplicates) < 500, "重叠过多，请缩短时间范围")
        same = a[4] and a[4] == b[4] and a[:2] == b[:2]
        (duplicates if same else conflicts).append([a[2:4], b[2:4]])
    return dict(busy=len(intervals), overlaps=conflicts, same_occurrence=duplicates)


def _lab(op, **rows):
    # Reuse the bounded experiment. Never expose the general command router to plugins.
    from .link_review import command

    return command(encode(dict(op=op, **rows)).encode())


def _lab_schema():
    return dict(type="array", minItems=1, maxItems=256, items=dict(type="object", maxProperties=16))


def _array():
    return dict(type="array", maxItems=500, items=dict(type="object"))


TEXT = dict(type="string", minLength=1, maxLength=2048)
TOOLS = {
    "evidence_discover": (
        "Nivri · 从两组乱序的独立记录学习核对方法，不接受答案。",
        dict(observed=_lab_schema(), records=_lab_schema()),
        lambda **kw: _lab("discover", **kw),
    ),
    "evidence_review": (
        "Nivri · 在隔离进程中把已冻结的方法用于未见记录，保留冲突，不评分。",
        dict(observed=_lab_schema(), records=_lab_schema(), plan=dict(type="object")),
        lambda **kw: _lab("audit", **kw),
    ),
    "github_review": (
        "GitHub · 对照同仓库两组 PR 的提交头和开关状态。",
        dict(repo=TEXT, previous=_array(), current=_array()),
        lambda **kw: _reviews(**kw, github=True),
    ),
    "gitlab_review": (
        "GitLab · 对照同一项目两组 MR 的提交头和开关状态。",
        dict(repo=TEXT, previous=_array(), current=_array()),
        lambda **kw: _reviews(**kw, github=False),
    ),
    "zotero_references": (
        "Zotero · 核对 CSL JSON 中的 DOI，保留各条来源。",
        dict(items=_array()),
        _papers,
    ),
    "drive_changes": (
        "Google Drive · 完整复查变化页后才给出下一次起点。",
        dict(start=TEXT, pages=_array()),
        _changes,
    ),
    "calendar_conflicts": (
        "Google 日历与 Outlook · 按有时区的实际占用时间核对重叠。",
        dict(google=_array(), outlook=_array()),
        _calendar,
    ),
}


def catalog():
    return [
        dict(
            name=k,
            description=description,
            inputSchema=dict(
                type="object", properties=args, required=list(args), additionalProperties=False
            ),
            annotations=dict(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
        )
        for k, (description, args, _) in TOOLS.items()
    ]


def call(name, arguments):
    require(type(name) is str and name in TOOLS, "未知插件")
    _, params, execute = TOOLS[name]
    require(type(arguments) is dict and set(arguments) == set(params), "请核对插件的输入字段")
    try:
        return execute(**arguments)
    except (TypeError, ValueError, KeyError, IndexError, AttributeError, OverflowError) as exc:
        raise ValueError("记录格式、归属、时间或完整性不符，保留原结果") from exc
