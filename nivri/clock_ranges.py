"""A same-day worksheet, never an authority for a time budget or an approval."""

import re

_HOUR = r"(?:\d{1,2}|[零〇一二两三四五六七八九十]{1,3})"
_DASH = r"[-—–~～至到]"
# A reviewer is not allowed to drop part of a plan simply because there is no
# explicit duration. Detect more here than the narrow worksheet can calculate.
_RANGE = re.compile(
    rf"{_HOUR}\s*(?:[:：]\s*\d{{1,2}}|[点时](?:钟|半|一刻|三刻|{_HOUR}分?)?)"
    rf"\s*(?:起|开始|一直)?\s*{_DASH}"
    rf"|{_HOUR}\s*{_DASH}\s*{_HOUR}\s*(?:点|时(?!间)|[:：]\s*\d)"
)
_CLOCK = r"([01]?[0-9]|2[0-3])[:：]([0-5][0-9])"
_PAIR = re.compile(rf"{_CLOCK}[ \t]*{_DASH}[ \t]*{_CLOCK}")


def mentions_range(clause):
    return bool(_RANGE.search(clause))


def sheet(text):
    """Exact row positions survive sorting. Reject the whole list on any conflict."""
    if not isinstance(text, str) or len(text) > 2048:
        raise ValueError("请提供不超过 2048 个字符的同日时段。")
    rows = []
    for i, raw in enumerate(text.split("\n"), 1):
        raw = raw.strip(" \r\t")
        if not raw:
            continue
        if len(rows) == 48:
            raise ValueError("一次最多核对 48 个时段。")
        match = _PAIR.fullmatch(raw)
        if not match:
            raise ValueError(f"第 {i} 行需要两个 24 小时制时刻，如 08:10—08:50。")
        h, m, k, n = map(int, match.groups())
        start = h * 60 + m
        stop = k * 60 + n
        if start >= stop:
            raise ValueError(f"第 {i} 行的结束须晚于开始。跨日请分开核对。")
        rows.append(dict(line=i, start=start, end=stop, minutes=stop - start))
    if not rows:
        raise ValueError("请先填入当天的时段。没有记录时无法判断占用。")
    rows.sort(key=lambda item: item["start"])
    longest = span = 0
    prev = None
    for row in rows:
        if prev and row["start"] < prev["end"]:
            raise ValueError(f"第 {prev['line']} 行与第 {row['line']} 行重叠，请先核对。")
        if not prev or prev["end"] != row["start"]:
            span = 0
        span += row["minutes"]
        longest = max(longest, span)
        prev = row
    return dict(rows=rows, longest=longest, total=sum(r["minutes"] for r in rows))
