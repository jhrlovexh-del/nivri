"""Local counterevidence, scoped to one project release or one revealed council.

Only recorded comparisons are made. Neither text nor a model may certify its own
source, declare spontaneity or count agreement as independent verification.
"""

import re
import unicodedata
from decimal import Decimal

from . import evidence, learning
from .store import digest, integer, require

UNITS = {
    "ms": ("time", "0.001"),
    "毫秒": ("time", "0.001"),
    "秒": ("time", "1"),
    "s": ("time", "1"),
    "μs": ("time", "0.000001"),
    "微秒": ("time", "0.000001"),
    "分钟": ("time", "60"),
    "小时": ("time", "3600"),
    "Hz": ("frequency", "1"),
    "kHz": ("frequency", "1000"),
    "MHz": ("frequency", "1000000"),
    "GHz": ("frequency", "1000000000"),
    "Mbps": ("rate", "1000000"),
    "kbps": ("rate", "1000"),
    "Gbps": ("rate", "1000000000"),
    "人": ("people", "1"),
    "次": ("count", "1"),
    "元": ("CNY", "1"),
    "%": ("percent", "1"),
    "dB": ("gain", "1"),
    "dBm": ("power", "1"),
    "mW": ("watts", ".001"),
    "W": ("watts", "1"),
}
MEASURE = re.compile(
    r"(?P<label>.{1,95}?)(?P<op>不超过|不得超过|至多|上限为?|不低于|至少|下限为?|最高|最低|<=|>=|≤|≥|<|>|=|为|是|:)?\s*(?P<number>-?\d{1,12}(?:\.\d{1,10})?)\s*(?P<unit>"
    + "|".join(sorted(UNITS, key=len, reverse=True))
    + r")"
)
UP = {"不超过", "不得超过", "至多", "上限", "上限为", "<=", "≤", "最高", "<"}
DOWN = {"不低于", "至少", "下限", "下限为", ">=", "≥", "最低", ">"}
INVITED = re.compile(r"反驳|反例|找错|挑错|质疑|纠错|反证|找漏洞|反方|challenge|disprove", re.I)


def parse(message):
    for clause in re.split(r"[。；;\n！？!?]", message[:5000])[:40]:
        text = unicodedata.normalize("NFKC", clause).strip()
        match = MEASURE.fullmatch(text[:150]) if len(text) <= 150 else None
        if not match:
            continue
        label, op, number, unit = match.groups()
        label = label.strip(" :")
        if (
            not label
            or label[-1].isdigit()
            or re.search(
                r"约|估计|可能|假如|例如|示例|预计|左右|[<>≤≥=]|不是|并非|不应|~|至$|到$|[.,]\d*$",
                label,
            )
        ):
            continue
        label = re.sub(r"(?:实测|目标|要求|测得|记录|限制|结果)[ :]*$", "", label).strip()
        metric = re.sub(r"[ \t]+", " ", label)
        if not metric or not any(c.isalpha() for c in metric):
            continue
        dimension, scale = UNITS[unit]
        yield dict(
            metric=metric,
            dimension=dimension,
            value=str((Decimal(number) * Decimal(scale)).normalize()),
            unit=unit,
            op="max" if op in UP else "min" if op in DOWN else "eq",
            strict=op in ("<", ">"),
            line=text,
        )


def incompatible(left, right):
    if (left["metric"], left["dimension"]) != (right["metric"], right["dimension"]):
        return False
    low = []
    high = []
    for r in (left, right):
        pair = Decimal(r["value"]), r["strict"]
        if r["op"] != "max":
            low.append(pair)
        if r["op"] != "min":
            high.append(pair)
    return any(a > b or (a == b and (x or y)) for a, x in low for b, y in high)


def scope(s, key, council=False):
    if council:
        return "meeting." + str(s.last("council", key)["id"])
    return "project." + str(learning._current_release(s, key)[1])


def active(s, area):
    claims = list(s.get("assertion", area))
    if not claims:
        return []
    notes = evidence.notes(s, claims[0]["topic"]) if area.startswith("project.") else {}

    def live(i):
        return i in notes and not notes[i].get("superseded_by") and not notes[i].get("withdrawn")

    return [
        c
        for c in claims
        if (c["source_kind"] != "note" or live(c["source"]))
        and all(live(n) for n in c.get("dependencies", []))
    ]


def record(
    s,
    area,
    category,
    refs,
    issue,
    impact,
    check,
    alternative,
    *,
    strength="signal",
    identity=None,
    **details,
):
    stamp = digest([area, category, identity or refs])
    if s.last("finding_once", stamp):
        return
    row = s.put(
        "finding",
        area,
        category=category,
        refs=refs,
        issue=issue,
        impact=impact,
        check=check,
        alternative=alternative,
        strength=strength,
        detector="rule",
        **details,
    )
    s.put("finding_once", stamp, finding=row["id"])
    return row


def observe(
    s,
    key,
    kind,
    source,
    message,
    *,
    council=False,
    instruction=None,
    role=None,
    dependencies=(),
    basis="statement",
    assumption="",
    reveal=None,
):
    area = scope(s, key, council)
    previous = active(s, area)
    decisions = (
        []
        if council
        else [
            n
            for n in s.get("note", key)
            if n["note_type"] == "decision" and int(area.split(".")[1]) < n["id"] <= source
        ]
    )
    for item in list(parse(message))[:12]:
        decision = (
            s.last("decide", key)
            if council
            else next((n for n in reversed(decisions) if mentions(n, item["metric"])), None)
        )
        row = s.put(
            "assertion",
            area,
            topic=key,
            source_kind=kind,
            source=source,
            role=role,
            basis=basis,
            instruction=instruction,
            assumption=assumption[:400],
            dependencies=list(dependencies),
            reveal=reveal,
            **item,
        )
        for other in reversed(previous):
            if other["source"] == source or not incompatible(other, item):
                continue
            if other["basis"] == "lead" or basis == "lead":
                continue
            outcome = (
                "after_decision"
                if decision
                else "requested"
                if instruction and INVITED.search(instruction)
                else "rule"
            )
            measured = basis in ("record", "computed") or other["basis"] in ("record", "computed")
            if not measured and not (other["op"] != "eq" or item["op"] != "eq"):
                continue
            old = other["line"]
            impact = (
                "原有决定可能需要重开。" if decision else "两项约束不能同时成立，可能改变验收结果。"
            )
            if item["op"] == "eq" and other["op"] in ("min", "max"):
                gap = abs(Decimal(item["value"]) - Decimal(other["value"])) / Decimal(
                    UNITS[item["unit"]][1]
                )
                if gap:
                    change = "超过上限" if other["op"] == "max" else "低于下限"
                    impact = f"同一口径下，{change} {format(gap, 'f')}{item['unit']}。" + (
                        "需重新核对已作出的决定。" if decision else "当前数据不满足要求。"
                    )
            record(
                s,
                area,
                "conflict",
                [other["source"], source],
                f"「{old}」与「{item['line']}」不相容。",
                impact,
                "对齐对象、时段和测量口径，核对原始记录。",
                "先按较保守的边界试算，再决定是否调整目标。",
                identity=[
                    sorted([old, item["line"]]),
                    [other["id"], row["id"]]
                    if basis == "record"
                    and s.by_id("note", source)
                    and s.by_id("note", source).get("replaces")
                    else None,
                ],
                claims=[other["id"], row["id"]],
                timing=outcome,
                decision=decision and decision["id"],
                reveal=reveal,
                attribution="程序核对",
                sensitive=item["dimension"] == "CNY"
                and item["metric"] in ("模型预算", "模型调用预算", "本项目模型预算")
                and measured,
                strength="computed"
                if "computed" in (basis, other["basis"])
                else "record"
                if measured
                else "constraint",
            )
            break


def measurements(text):
    # Only explicit sample series, with a common unit and metric, are reduced.
    # No numbers from prose, ages or unrelated table columns are inferred.
    for line in text.splitlines()[:24]:
        match = re.fullmatch(
            r"([^:：,，]{1,64}?)\s*采样\s*[（(]([a-zA-Zμ%\u4e00-\u9fff]{1,8})[）)]\s*[:：]\s*(.+)",
            line.strip(),
        )
        if not match or match[2] not in UNITS:
            continue
        words = re.split(r"[,，\s]+", match[3])
        if not 3 <= len(words) <= 96 or not all(
            re.fullmatch(r"-?\d{1,10}(?:\.\d{1,8})?", x) for x in words
        ):
            continue
        numbers = list(map(Decimal, words))
        for label, value in (
            ("均值", sum(numbers) / len(numbers)),
            ("最小值", min(numbers)),
            ("最大值", max(numbers)),
        ):
            yield (
                f"{match[1].strip()}{label}为{format(value, '.10f').rstrip('0').rstrip('.')}{match[2]}",
                f"本行 {len(numbers)} 项同单位采样的{label}。需核实采集过程和时段。",
            )


def mentions(note, metric):
    return metric in re.sub(r"[ \t]+", " ", unicodedata.normalize("NFKC", note["message"]))


def linked(s, area, row, event):
    if area.startswith("meeting."):
        return True
    note = s.by_id("note", event)
    return bool(
        note
        and any(
            mentions(note, s.by_id("assertion", claim)["metric"]) for claim in row.get("claims", [])
        )
    )


def link_decision(s, area, event):
    ids = [
        f["id"]
        for f in findings(s, area)
        if not f["expired"] and not f["decision_event"] and linked(s, area, f, event)
    ]
    if ids:
        s.put("finding_decision", area, decision=event, findings=ids[-100:])


def note(s, row):
    n = s.by_id("note", row["id"])
    text = n["message"]
    lead = bool(re.search(r"转载|据说|网传|转述|听说|传闻", text))
    observe(
        s,
        n["key"],
        "note",
        n["id"],
        text,
        role=n["role"],
        instruction=text if n["note_type"] == "request" else None,
        basis="lead" if lead else "record" if n["note_type"] == "evidence" else "statement",
    )

    if n["note_type"] == "evidence" and not lead:
        for line, why in measurements(text):
            observe(
                s, n["key"], "note", n["id"], line, role=n["role"], basis="computed", assumption=why
            )
    if n["note_type"] == "decision":
        link_decision(s, scope(s, n["key"]), n["id"])


def reveal(s, meeting, answers, event):
    k = meeting["key"]
    observe(
        s,
        k,
        "council",
        meeting["id"],
        meeting["material"],
        council=True,
        instruction=meeting["question"],
        reveal=event["id"],
        basis="record",
    )
    for answer in answers:
        observe(
            s,
            k,
            "opinion",
            answer["id"],
            answer["position"],
            council=True,
            instruction=meeting["question"],
            role=answer["role"],
            assumption=answer["falsifier"],
            reveal=event["id"],
        )


def findings(s, area):
    items = list(s.get("finding", area))
    if not items:
        return []
    live = {x["id"] for x in active(s, area)}
    result = []
    for row in items:
        resolution = s.last("finding_resolution", str(row["id"]))
        row.update(resolution=resolution, expired=not set(row.get("claims", [])) <= live)
        row["basis"] = [
            {
                field: c.get(field)
                for field in (
                    "line",
                    "source",
                    "source_kind",
                    "at",
                    "basis",
                    "instruction",
                    "assumption",
                    "role",
                    "unit",
                    "dimension",
                )
            }
            for id in row.get("claims", [])
            if id in live
            for c in [s.by_id("assertion", id)]
        ]
        row["decision_event"] = row.get("decision") or next(
            (
                n["decision"]
                for n in s.get("finding_decision", area)
                if row["id"] in n["findings"] and linked(s, area, row, n["decision"])
            ),
            None,
        )
        result.append(row)
    return result


def resolve(s, d):
    require(
        set(d) == {"op", "finding", "reason", "outcome"}
        and d["outcome"] in ("keep", "change", "different", "defer"),
        "请写明裁决与依据",
    )
    row = s.by_id("finding", integer(d["finding"], 1))
    last = row and s.last("finding_resolution", str(row["id"]))
    require(row and (not last or last["outcome"] == "defer"), "异议已处理或不存在")
    return s.put(
        "finding_resolution", str(row["id"]), outcome=d["outcome"], **learning.text(d, "reason")
    )
