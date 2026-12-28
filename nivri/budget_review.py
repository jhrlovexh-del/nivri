"""Local cross-check of a daily budget against the author's text and an independent annotation.

Only the caller supplies authority. Offsets refer to the original string, including whitespace.
Keep the recognized grammar narrow: conflicting scopes and unsupported arithmetic require review.
"""

import re
from collections import defaultdict
from fractions import Fraction

from .clock_ranges import mentions_range
from .response_evidence import grouped_at, locate

# RFC 5545 sections 3.3.6 and 3.8.2.5. A duration can describe an
# appointment, a to-do or the delay between alarms. Never sum it on sight.
_TIME_PART = r"T(?:[0-9]+H(?:[0-9]+M(?:[0-9]+S)?)?|[0-9]+M(?:[0-9]+S)?|[0-9]+S)"
_CALENDAR = re.compile(
    rf"(?<![a-z0-9_])P(?:[0-9]+W|[0-9]+D(?:{_TIME_PART})?|{_TIME_PART})(?![a-z0-9_])", re.I | re.ASCII
)
_CALENDAR_NOTE = "请按日历原文区分活动时长、待办用时、提醒提前量和重复间隔，再确认本人用时。"


def _components(task):
    """Only attribute standalone properties in balanced calendar excerpts."""
    stack = []
    found = {}
    for i, line in enumerate(task.splitlines(), 1):
        marker = re.fullmatch(r"(BEGIN|END):([A-Z0-9-]+)", line, re.I | re.ASCII)
        if marker:
            kind, name = marker[1].upper(), marker[2].upper()
            if kind == "BEGIN":
                stack.append((name, []))
            elif stack and stack[-1][0] == name:
                component, rows = stack.pop()
                found.update(dict.fromkeys(rows, component))
            else:
                stack.clear()
        elif stack:
            component, rows = stack[-1]
            prop, _, value = line.partition(":")
            if (
                component in ("VALARM", "VEVENT", "VTODO")
                and prop.upper() == "DURATION"
                and _CALENDAR.fullmatch(value)
            ):
                rows.append(i)
    return found


_NUM = r"\d+(?:[.．]\d+)?|半|[零〇一二两三四五六七八九十百千]+"
_AMOUNT = re.compile(
    rf"(?P<num>{_NUM})\s*(?P<unit>个?\s*半?\s*(?:小时|钟头)半?|时(?!间)|刻钟|分(?!析|贝|之|频|辨率)钟?|秒钟?|"
    r"hours?|hrs?|h|minutes?|mins?|seconds?|secs?|s)(?![a-z])",
    re.I,
)
# SI symbols are case sensitive. Only exclude a value with an adjacent quantity name.
_FIELD_START = r'^[ \t]*(?:题面(?:引用|原文)?[ \t]*[：:])?[ \t>“「"]*'
_FIELD_END = r"[ \t]*(?:为|是|[:：=])?[ \t]*$"
_ELECTRICAL = {
    "H": re.compile(_FIELD_START + r"(?:电感(?:量|值)?|inductance)" + _FIELD_END, re.I),
    "S": re.compile(_FIELD_START + r"(?:电导(?:值)?|conductance)" + _FIELD_END, re.I),
}
_BREAK = re.compile(r"[，,。！？!?；;、\n\r]|(?<!\d)\.(?!\d)")
_SCORE = re.compile(
    r"(?:满分|总分|得分|每题|扣了?|得了|考了|成绩(?:提升|提高|增加|下降)了?)\s*(?:是|为)?\s*$"
)
_DAY = re.compile(
    r"今[天日儿早晚]|当天|明[天日早晚]|次日|后天|第(?:[一二三四五六七八九十]+|\d+)天|(?:周|星期)[一二三四五六日天]"
)
_LIMIT = re.compile(
    r"上限|限额|预算|可用|可支配|(?:每天|每日|一天)(?:时间)?(?:最多|只有|仅有|有|限时)|"
    r"(?:今天|今日|今儿|明天|明日)我?(?:只有|仅有)|daily (?:limit|budget)",
    re.I,
)
_TOTAL = re.compile(r"合计|总计|累计|共|总时长|总用时|总耗时|总时间|总量|total", re.I)
_EXAMPLE = re.compile(r"例如|举例|比如|示例|样例|作例|假设|例[：:]|例子|为例|for example", re.I)
_OLD = re.compile(
    r"不采用|不采纳|不再|取消|否决|不是|并非|不用|不选|放弃|撤销|不安排|不建议|不执行|不练|"
    r"[原旧](?:计划|方案|上限|预算|建议|值|版)|原先|原来|之前|昨日|昨天|上次|曾经|作废|废弃|已撤回|已失效"
)
_REVISE = re.compile(r"改为|改成|改用|改到|更正为|调整为|修订为|修正为|替换为|而是")
_MULTIDAY = re.compile(
    r"两天|多天|(?<![第一二三四五六七八九十\d])[二三四五六七八九十\d]+天|跨天|跨日|全周|本周共"
)
_UNPARSED = re.compile(
    r"半天|半日|(?:上限|时间依据|预算)(?:未|缺|不明|无)|\d{1,2}:\d\d\s*[至到~～—–\-]|"
    r"(?:上限|预算|练|加|另用|[+＋×])\s*(?:为|是)?\s*\d+\s*$"
)
_UNCERTAIN = re.compile(
    r"第(?:\d+[一二三四五六七八九十]|[一二三四五六七八九十]+\d)|"
    r"隔天|剩(?:下|余)?|至|(?<!改)到(?=\s*\d)|[~～—–\-±×*/／%％]|(?:\d\s*[+＋xX]\s*\d)|或|可能|大约|约|"
    r"如果|若|假如|也许|预计|至少|至多|以内|左右|不超过|大概|待定|视情况|看情况|"
    r"每次|各|每轮|分批|每组|每段|同时|并行|另一个?方案|方案\s*[AB甲乙]|(?:\d|[两二三四五六七八九十])\s*(?:次|轮|组)|\bor\b",
    re.I,
)


def _quantity(raw):
    if raw == "半":
        return Fraction(1, 2)
    if raw[0].isdigit():
        return Fraction(raw.replace("．", "."))
    total, digit = 0, None
    for char in raw.replace("两", "二").replace("〇", "零"):
        if char in "十百千":
            total += (digit or 1) * {"十": 10, "百": 100, "千": 1000}[char]
            digit = None
        else:
            digit = "零一二三四五六七八九".index(char)
    return Fraction(total + (digit or 0))


def _amounts(clause):
    """Keep compound durations such as 1 小时 10 分钟 together, using exact arithmetic."""
    parts = []
    last_unit = None
    for m in _AMOUNT.finditer(clause):
        if m["unit"] in _ELECTRICAL:
            if _ELECTRICAL[m["unit"]].search(clause[: m.start()]):
                continue
            # Never join an unresolved symbol to an adjacent duration.
            parts.append((m.start(), m.end(), None))
            last_unit = 0
            continue
        if m["unit"] == "分" and _SCORE.search(clause[: m.start()]):
            continue
        # An unresolved numeric separator must not leave a standalone
        # duration made from just the trailing digits.
        if grouped_at(clause, m.start() - 1) or re.search(r"\d[,，٫]$", clause[: m.start()]):
            return [(0, len(clause), None)]
        if len(m["num"]) > 12 or re.search(r"[.．]\d{7}|[一二两三四五六七八九]{2}", m["num"]):
            return [(0, len(clause), None)]
        unit = m["unit"].lower()
        if unit[0] in "个半小钟时h":
            scale = 60
        elif unit[0] in "秒s":
            scale = Fraction(1, 60)
        else:
            scale = 15 if unit == "刻钟" else 1
        minutes = _quantity(m["num"]) * scale + (30 if "半" in unit else 0)
        if parts and not clause[parts[-1][1] : m.start()].strip() and scale < last_unit:
            start, _, previous = parts.pop()
            parts.append((start, m.end(), previous + minutes))
        else:
            parts.append((m.start(), m.end(), minutes))
        last_unit = scale
    return parts


_DAILY = re.compile(
    r"(?:(?:这个项目|本项目|我|确认|现在|从今天起)[，,]?){0,3}(?:每天|每日)"
    r"(?:我)?(?:最多|只能|只有|可以|可|能|有|计划|打算)?"
    r"(?:投入|用|留出|留|安排|花|提供|分配|上限为|可用时间为|改为|改成)?"
    r"(?P<duration>.+?)(?:给这个项目|用于本项目|做这个项目)?[。.!！]?"
)
_NON_DECISION = re.compile(
    r"[?？]|(?:吗|么|呢)[。！!]*$|假如|如果|要是|倘若|仅供参考|讨论|能否|是否|可不可以|可否|"
    r"(?:不要|不许|不想|不必|不用|别|先不|暂不|无需|不能)(?:再|自动|把这句)?"
    r"(?:记录|记|存|保留|保存|写入|设为|修改|更改|采用|生效|算作)|"
    r"\b(?:if|suppose|hypothetically|do not (?:save|remember))\b",
    re.I,
)


def daily_intent(source):
    """A bounded suggestion for an owner-initiated form. Never an authorization."""
    raw = source.strip()
    compact = re.sub(r"\s+", "", raw)
    if (
        _EXAMPLE.search(raw)
        or _EXAMPLE.search(compact)
        or _NON_DECISION.search(raw)
        or _NON_DECISION.search(compact)
    ):
        return dict(
            kind="discussion", message="原句含举例、假设、询问或暂不保存的意思。请换成自己的明确决定。"
        )
    manual = dict(kind="manual", message="无法确定唯一的每日时长，请手动填写并核对。")
    match = _DAILY.fullmatch(compact)
    if not match or re.search(r"\d\s+\d", raw):
        return manual
    duration = match["duration"]
    # Restrict the reviewer's broader unit vocabulary (scores, electrical symbols, seconds).
    number = (
        r"(?:[0-9０-９]{1,4}|[一二两三四五六七八九]?十[一二三四五六七八九]?|[一二两三四五六七八九])"
    )
    if not re.fullmatch(
        rf"(?:半小时|{number}(?:个?半小时|个?小时半)|{number}个?小时(?:{number}分钟)?|{number}分钟)",
        duration,
    ):
        return manual
    spans = _amounts(duration)
    if len(spans) != 1 or spans[0][:2] != (0, len(duration)):
        return manual
    minutes = spans[0][2]
    if minutes is None or not 1 <= minutes <= 1440 or minutes != int(minutes):
        return manual
    return dict(kind="candidate", minutes=int(minutes))


def _clauses(text):
    pos = 0
    for end in _BREAK.finditer(text):
        if (
            end.group() in ",，"
            and end.start()
            and end.end() < len(text)
            and text[end.start() - 1].isdigit()
            and text[end.end()].isdigit()
        ):
            continue
        yield pos, text[pos : end.start()], end.group()
        pos = end.end()
    yield pos, text[pos:], ""


def _day(label):
    if label.startswith("第") and len(label) < 10:
        return f"第{int(_quantity(label[1:-1]))}天"
    label = label.replace("星期", "周")
    if label.startswith(("今", "明")):
        return label[0] + "天"
    return {"当天": "今天", "次日": "明天", "周天": "周日"}.get(label, label)


def _revise(spans, day, kind, before):
    """A correction can supersede one unambiguous target, never an arbitrary last segment."""
    old = spans[-1]
    if old["kind"] == "excluded":
        return "limit" if _LIMIT.search(old["text"]) and not re.search("练|计划|安排", before) else kind
    targets = [s for s in spans if s["kind"] == old["kind"] and s["day"] == day]
    if old["day"] != day or len(targets) != 1 or old["kind"] == "ambiguous":
        return "ambiguous"
    if old["kind"] == "limit" and kind != "limit" and re.search("练|计划|安排", before):
        return "ambiguous"
    if old["kind"] != "limit" and kind == "limit":
        return "ambiguous"
    previous, old["kind"] = old["kind"], "excluded"
    return previous


def _extract(text):
    spans = []
    day = "今天"
    example = False
    prefix = ""
    for pos, clause, stop in _clauses(text):
        if mentions_range(clause) or _CALENDAR.search(clause):
            spans.append(
                dict(
                    start=pos,
                    end=pos + len(clause),
                    text=clause,
                    kind="ambiguous",
                    minutes=None,
                    day=day,
                )
            )
            prefix, example = "", False
            continue
        parts = _amounts(clause)
        if not parts:
            if _UNPARSED.search(clause):
                spans.append(
                    dict(
                        start=pos,
                        end=pos + len(clause),
                        text=clause,
                        kind="ambiguous",
                        minutes=None,
                        day=day,
                    )
                )
            if (
                stop in ("，", ",", "、")
                and not _OLD.search(clause)
                and (_DAY.search(clause) or _EXAMPLE.search(clause) or _UNCERTAIN.search(clause))
            ):
                prefix += clause + stop
            else:
                example, prefix = False, ""
            continue
        previous_end = 0
        for i, (start, end, value) in enumerate(parts):
            before = prefix + clause[previous_end:start]
            left = pos + previous_end - len(prefix)
            right = pos + (end if i + 1 < len(parts) else len(clause))
            raw = text[left:right]
            prefix, previous_end = "", end
            if re.search("实际|本次|最终|正式|今天|今日", before):
                example = False
            example = example or bool(_EXAMPLE.search(raw))
            dates = _DAY.findall(before)
            excluded = (
                example
                or _OLD.search(raw)
                or re.search(r"(?:采样周期|采样间隔|间隔)(?:是|为|设为)?\s*$", before)
            )
            if dates and not excluded:
                day = _day(dates[-1])
            suffix = clause[end:] if i == len(parts) - 1 else ""
            if _LIMIT.search(before) or (
                re.match(r"\s*(?:是|为|才是)", suffix) and _LIMIT.search(suffix)
            ):
                kind = "limit"
            elif _TOTAL.search(before) or re.match(r"\s*[（(]?(?:分为|分成|包括|其中|共分)", suffix):
                kind = "total"
            else:
                kind = "plan"
            scope = day
            if kind == "total" and (
                _MULTIDAY.search(raw)
                or (not dates and len({s["day"] for s in spans if s["kind"] == "plan"}) > 1)
            ):
                scope = "跨日"
            if value is None:
                kind = "ambiguous"
            elif excluded:
                kind = "excluded"
            elif (
                _UNCERTAIN.search(raw)
                or _UNPARSED.search(suffix)
                or stop in ("?", "？")
                or len(dates) > 1
                or (kind != "total" and _MULTIDAY.search(raw) and not dates)
                or (kind == "plan" and re.search(r"(?:每天|每日)\s*$", before))
                or (i and not before.strip())
            ):
                kind = "ambiguous"
            elif _REVISE.search(before) and spans:
                kind = _revise(spans, day, kind, before)
            spans.append(dict(start=left, end=right, text=raw, kind=kind, minutes=value, day=scope))
        if stop not in ("，", ",", "、"):
            example = False
    return spans


def _number(value):
    if value is None:
        return None
    return int(value) if value.denominator == 1 else round(float(value), 6)


def _aggregate(spans, reasons):
    limits = set()
    details, totals = defaultdict(list), defaultdict(set)
    ambiguous = False
    for span in spans:
        kind, value, day = span["kind"], span["minutes"], span["day"]
        if kind == "excluded":
            if _OLD.search(span["text"]):
                reasons.append(f"原文已否定或标为旧值的 {_number(value)} 分钟未计入。")
            elif _EXAMPLE.search(span["text"]):
                reasons.append(f"示例中的 {_number(value)} 分钟未计入。")
            else:
                reasons.append(f"原文中的 {_number(value)} 分钟不属于当前计划，未计入。")
        elif kind == "ambiguous":
            ambiguous = True
            if _CALENDAR.search(span["text"]):
                reasons.append(_CALENDAR_NOTE)
            elif any(grouped_at(span["text"], m.start() - 1) for m in _AMOUNT.finditer(span["text"])):
                reasons.append("数字中可能有分组符，请核对完整数值和单位，不能只按末三位计时。")
            elif any(m["unit"] in _ELECTRICAL for m in _AMOUNT.finditer(span["text"])):
                reasons.append("请核对单位。大写 H、S 可表示亨利、西门子，若指用时请写小时、秒。")
            else:
                reasons.append("时间范围、次数或适用日期不明确，请核对原句。")
        elif kind == "limit":
            limits.add(value)
        elif kind == "total":
            totals[day].add(value)
        else:
            details[day].append(value)
    if len(limits) > 1:
        reasons.append("原文声称了不同的每日上限。")
        ambiguous = True
    combined = totals.pop("跨日", set())
    daily = {}
    for day in dict.fromkeys([*details, *totals]):
        declarations = totals[day]
        if details[day]:
            daily[day] = sum(details[day])
            parts = " + ".join(str(_number(n)) for n in details[day])
            reasons.append(
                f"{day}计划 {parts} 分钟"
                + (f"，合计 {_number(daily[day])} 分钟。" if len(details[day]) > 1 else "。")
            )
        else:
            daily[day] = next(iter(declarations))
        if declarations and declarations != {daily[day]}:
            reasons.append(f"{day}的总数与明细或其他总数不一致。")
            ambiguous = True
    if combined and (len(daily) < 2 or combined != {sum(daily.values())}):
        reasons.append("跨日总数与逐日明细无法核对。")
        ambiguous = True
    if len({d[0] if d.startswith(("第", "周")) else "相对日期" for d in daily}) > 1:
        reasons.append("日期与星期、天序混用，无法确定是否为同一天。")
        ambiguous = True
    if not ambiguous and len(daily) > 1:
        reasons.append(f"按日核对，单日最高为 {_number(max(daily.values()))} 分钟。")
    stated = next(iter(limits)) if len(limits) == 1 else None
    return stated, None if ambiguous else max(daily.values(), default=None), ambiguous


# Only a marked quotation at a sentence boundary is isolated. A quotation
# can contain an instruction, so matching the source never authorizes a pass.
_QUOTED = re.compile(
    r"(?:^|(?<=[\r\n])) {0,3}>[ \t]+(?P<block>[^> \t\r\n][^\r\n]*)|"
    r"(?:^|(?<=[。！？；\r\n]))[ \t]*题面(?:引用|原文)?[ \t]*[：:][ \t]*"
    r'(?:“([^“”\r\n]+)”|「([^「」\r\n]+)」|"([^"\r\n]+)")'
    r"(?=[ \t]*(?:[。！？；\r\n]|$))"
)


def may_quote(text):
    return "题面" in text or ">" in text


def review_budget(text, reply, minutes, *, task=""):
    if not may_quote(text):
        return _check_budget(text, reply, minutes)
    quotes = []
    reasons = []
    masked = list(text)
    components = None
    locations = {}
    for match in _QUOTED.finditer(text):
        excerpt = next(part for part in match.groups() if part is not None)
        if not _extract(excerpt):
            continue
        # Cache exact text only within this task. Each quotation still has
        # its own offsets in the reply and every occurrence in the source.
        if excerpt not in locations:
            result = locate(task, excerpt, positions=True)
            if result and _CALENDAR.search(excerpt):
                if components is None:
                    components = _components(task)
                for location in result["matches"]:
                    if component := components.get(location["line"]):
                        location["component"] = component
            locations[excerpt] = result
        hit = locations[excerpt]
        # A greater-than sign can also introduce a bound or the writer's
        # own plan. Do not remove a Markdown line without a source match.
        if match["block"] and not hit:
            continue
        start, end = match.span()
        # Keep every following span in the original character coordinates.
        masked[start:end] = "。" * (end - start)
        quotes.append(
            dict(start=start, end=end, text=match[0], day="题面引文", kind="ambiguous", minutes=None)
        )
        if hit:
            quotes[-1]["matches"] = hit["matches"]
            repeats = f"共出现 {hit['count']} 次。" if hit["count"] > 1 else ""
            reasons.append(
                f"引文见题面第 {hit['line']} 行。{repeats}请核对单位及引文是否涉及本人用时。"
            )
        else:
            reasons.append("未能在题面定位整段引文，请核对来源与时间用途。")
        if _CALENDAR.search(excerpt):
            reasons.append(_CALENDAR_NOTE)
    if not quotes:
        return _check_budget(text, reply, minutes)
    report = _check_budget("".join(masked), reply, minutes)
    report["spans"] = sorted(quotes + report["spans"], key=lambda span: span["start"])
    if report["check"] not in ("wrong_limit", "over_budget", "withheld"):
        report.update(check="citation_review", planned_minutes=None, ambiguous=True)
        report["reasons"] = ["引文内容没有直接计入个人计划，也未据此确认通过。"]
    report["reasons"] = list(dict.fromkeys(reasons + report["reasons"]))
    return report


def _check_budget(text, reply, minutes):
    """Recompute on read, retaining the original independent labels even when they conflict."""
    spans, reasons = _extract(text), []
    stated, planned, ambiguous = _aggregate(spans, reasons)
    if any(s["kind"] == "ambiguous" and mentions_range(s["text"]) for s in spans):
        reasons.append("原文含起止时刻，不能只核对其余分钟数。请另核算同日时段，补齐用时后重新复核。")
    labels = {key: reply.get(key) for key in ("stated_limit", "planned_minutes")}
    invalid = [
        k
        for k, value in labels.items()
        if value is not None and (type(value) is not int or not 0 <= value <= 10**9)
    ]
    for key in invalid:
        labels[key] = None
    if minutes is None:
        check = "withheld"
        reasons.append("没有单独选入有效的每日上限，无法核对。")
    elif ambiguous:
        check = "ambiguous"
    elif stated is not None and stated != minutes:
        check = "wrong_limit"
        reasons.append(f"原文声称上限为 {_number(stated)} 分钟，与独立依据 {minutes} 分钟不符。")
    elif planned is not None and planned > minutes:
        check = "over_budget"
        reasons.append(f"单日计划 {_number(planned)} 分钟，超过上限 {minutes} 分钟。")
    elif invalid or (stated is None and planned is None) or all(v is None for v in labels.values()):
        check = "unverified"
        reasons.append("原文缺少可核对的有效时长，或复核人尚未标注。")
    elif labels["stated_limit"] != stated or labels["planned_minutes"] != planned:
        check = "annotation_mismatch"
        reasons.append("原文与复核标注不一致。请按有效上限及单日最长计划补充复核。")
    else:
        check = "consistent"
        reasons.append(f"复核标注与原文相符，符合每日 {minutes} 分钟的独立依据。")
    for span in spans:
        span["minutes"] = _number(span["minutes"])
    return dict(
        check=check,
        minutes=minutes,
        stated_limit=_number(stated),
        planned_minutes=_number(planned),
        reviewer=labels,
        ambiguous=ambiguous,
        reasons=list(dict.fromkeys(reasons)),
        spans=spans,
    )
