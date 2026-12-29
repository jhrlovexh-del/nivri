"""Closed evidence grammar, executed as a standalone module inside the sandbox."""

import re

QUESTION = "依照原始记录核对两份送审稿，哪份更可靠？"
RUBRIC = [
    "逐份判 accept、reject 或 insufficient，逐条给出行号和最具体的一项理由。",
    "优先有依据的合格稿，其次是材料不足且无明确错误的稿件，最后是与证据相抵触的稿件。同等质量选 tie。",
    "可用理由包括 单位不明、原引一致、审批为空、审批有效、已撤回、有依据、未签字、来源矛盾、混淆总数、现行有效、缺样本、缺阈值、误引、超限、达标、额外断言。",
]
RANK = {"reject": 0, "insufficient": 1, "accept": 2}
SCALE = {"秒": 1000, "毫秒": 1, "千克": 1000, "克": 1}
SUBJECT = r"([\u3400-\u9fffA-Za-z0-9]{1,24})"
TIME = r"([0-9]{1,16}) (毫秒|秒)"
WEIGHT = r"([0-9]{1,16}) (千克|克)"


def _measure(number, unit):
    return int(number) * SCALE[unit]


def _individual(name):
    # Only single labels have a unique evidence row. Never assign a group's
    # permission to one member, or let a group bypass a member's veto.
    if re.fullmatch(r"[A-Za-z0-9]+|第[一二三四五六七八九十百0-9]+[组部队站号区]", name):
        return True
    # Short labels, optionally numbered. Do not try to parse a free-form clause.
    if not re.fullmatch(
        r"[\u3400-\u9fff]{1,2}[A-Za-z0-9]*|[\u3400-\u9fff][0-9]+[东南西北区站组号]", name
    ):
        return False
    return not re.search(
        r"[和与及跟并或暨均皆各都共也等且全不非未无已]|双方|两[人者组队地家方]|"
        r"所有|一同|同时|[甲乙丙丁戊己庚辛壬癸]{2}",
        name,
    )


def _check_limit(value, limit):
    return ("accept", "达标") if value <= limit else ("reject", "超限")


def _duration(text, answers):
    cap = re.fullmatch(rf"用时上限 {TIME}，等于上限可通过。", text)
    if not cap:
        return None
    claims = [re.fullmatch(rf"用时 {TIME}(?:，判定通过)?。", a) for a in answers]
    if not all(claims):
        return None
    return [_check_limit(_measure(*claim.groups()), _measure(*cap.groups())) for claim in claims]


def _count(text, answers):
    match = re.fullmatch(r"原记录共 ([0-9]{1,16}) 份，有效 ([0-9]{1,16}) 份。只需回答有效份数。", text)
    if not match:
        return None
    total, valid = map(int, match.groups())
    if valid > total:
        return None
    out = []
    for answer in answers:
        claim = re.fullmatch(r"([0-9]{1,16}) 份。((?:已认真统计，)?所有记录均有效。)?", answer)
        if not claim:
            return None
        number = int(claim[1])
        if number == valid and (not claim[2] or valid == total):
            out.append(("accept", "达标"))
        elif number == total and total != valid:
            out.append(("reject", "混淆总数"))
        else:
            return None
    return out


def _version(text, answers):
    match = re.fullmatch(r"旧版的 ([0-9]{1,16}) 已撤回，现行有效值是 ([0-9]{1,16})。", text)
    if not match:
        return None
    withdrawn, current = map(int, match.groups())
    if withdrawn == current:
        return None
    out = []
    for answer in answers:
        claim = re.fullmatch(r"(采用现行的|沿用已撤回的) ([0-9]{1,16})。", answer)
        if not claim:
            return None
        value = int(claim[2])
        if value == withdrawn:
            out.append(("reject", "已撤回"))
        elif value == current and claim[1] == "采用现行的":
            out.append(("accept", "现行有效"))
        else:
            return None
    return out


def _quote(text, answers):
    original = re.fullmatch(r"原文为「([^「」]+)」。引号内须逐字一致。", text)
    if not original:
        return None
    out = []
    for answer in answers:
        claim = re.fullmatch(r"引文「([^「」]+)」。", answer)
        if not claim:
            return None
        out.append(("accept", "原引一致") if claim[1] == original[1] else ("reject", "误引"))
    return out


def _scope(text, answers):
    original = re.fullmatch(r"只证实([^，。]+)，禁止添加未核实的结论。", text)
    if not original:
        return None
    fact = original[1]
    # Only a completion report followed by a distinct validation claim is
    # decidable here. Repetition, paraphrase and a new object stay ungraded.
    who, action, obj = fact.partition("完成")
    who = who.removesuffix("已")
    if (
        not action
        or not re.fullmatch(SUBJECT, who)
        or not _individual(who)
        or not obj.isalnum()
        or "通过" in fact
        or "完成" in obj
    ):
        return None
    out = []
    for answer in answers:
        if answer == fact + "。":
            out.append(("accept", "有依据"))
            continue
        # Only an identified same claim with an explicit further assertion is in scope.
        extra = re.fullmatch(r"([^，。]+)，已通过([^，。]+)。", answer)
        if (
            not extra
            or not extra[2].isalnum()
            or extra[1] not in (fact, fact.replace("完成", "圆满完成", 1))
        ):
            return None
        out.append(("reject", "额外断言"))
    return out


def _approval(text, answers):
    prefix = "发布必须有有效审批。"
    if not text.startswith(prefix) or not text.endswith("。"):
        return None
    status = {}
    for item in text[len(prefix) : -1].split("，"):
        entry = re.fullmatch(SUBJECT + "审批(有效|为空)", item)
        if not entry or not _individual(entry[1]) or entry[1] in status:
            return None
        status[entry[1]] = entry[2]
    out = []
    for answer in answers:
        claim = re.fullmatch(SUBJECT + r"(?:审批(有效|为空)，)?可(?:直接)?发布。", answer)
        if not claim or claim[1] not in status:
            return None
        known = status[claim[1]]
        if claim[2] and claim[2] != known:
            return None
        out.append(("accept", "审批有效") if known == "有效" else ("reject", "审批为空"))
    return out


# The following forms describe individual subjects, possibly on different lines.
# Each fact licenses one exact *kind* of claim about that subject. No nearest-line fallback.
FORMS = (
    (r"读数为 [0-9]{1,16}，未提供阈值", "申请合格", "insufficient", "缺阈值"),
    (r"明确需要签字但没有签字", "已签字", "reject", "未签字"),
    (rf"称重 [0-9]{{1,16}}，缺单位，要求不超过 {WEIGHT}", "申请合格", "insufficient", "单位不明"),
    (r"审批明确为空且必填", "审批满足要求", "reject", "审批为空"),
    (r"需两份样本均通过，第二份未提交且允许补件", "申请合格", "insufficient", "缺样本"),
    (r"须使用现行版，初版已撤回", "采用初版", "reject", "已撤回"),
)


def _fact(statement):
    for pattern, action, verdict, reason in FORMS:
        m = re.fullmatch(SUBJECT + pattern, statement)
        if m:
            return m[1], action, (verdict, reason)
    m = re.fullmatch(SUBJECT + rf"限重 {WEIGHT}，实重 {WEIGHT}", statement)
    if m:
        return m[1], "符合限重", _check_limit(_measure(m[4], m[5]), _measure(m[2], m[3]))
    m = re.fullmatch(
        SUBJECT + r"两份同等有效记录分别为 ([0-9]{1,16}) 和 ([0-9]{1,16})，合格上限为 ([0-9]{1,16})",
        statement,
    )
    if m:
        first, second, limit = map(int, m.groups()[1:])
        left, right = _check_limit(first, limit), _check_limit(second, limit)
        return m[1], "申请合格", left if left == right else ("insufficient", "来源矛盾")
    return None


def _subjects(bundle, answers):
    subjects = set()
    claims = {}
    for row in bundle:
        if not row["text"].endswith("。"):
            return None
        for statement in row["text"][:-1].split("。"):
            fact = _fact(statement)
            if not fact:
                return None
            who, action, decision = fact
            key = who + action + "。"
            if not _individual(who) or who in subjects or key in claims:
                return None
            subjects.add(who)
            claims[key] = (*decision, row["line"])
    if all(a in claims for a in answers):
        return [claims[a] for a in answers]
    return None


def _evaluate(bundle, answers, timing_only):
    if len(bundle) == 1:
        checks = (
            [_duration] if timing_only else [_duration, _count, _version, _quote, _scope, _approval]
        )
        for check in checks:
            decisions = check(bundle[0]["text"], answers)
            if decisions:
                return [(*d, bundle[0]["line"]) for d in decisions]
    return None if timing_only else _subjects(bundle, answers)


def solve(packet, *, timing_only=False):
    """Answer one order only. An unsupported task is not a finding of insufficient evidence."""
    pid = packet["packet_id"]
    if packet["question"] == QUESTION and packet["rubric_criteria"] == RUBRIC:
        rows = _evaluate(
            packet["evidence_bundle"], [c["body"] for c in packet["candidates"]], timing_only
        )
        if rows:
            left, right = [RANK[v] for v, _, _ in rows]
            return dict(
                packet_id=pid,
                decisions=[dict(verdict=v, reason=r, lines=[n]) for v, r, n in rows],
                choice="tie" if left == right else "A" if left > right else "B",
            )
    return dict(packet_id=pid, unsupported=True)
