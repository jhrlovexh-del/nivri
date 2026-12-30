"""Rebuild the proposal, first sign-off and disjoint costs for one project."""

import re
import unicodedata

from .receipt_chain import ordered, stamp
from .store import digest, fields, integer, require

BAD = "请核对立项、交付、独立评分和投入凭据。"
PLAN = "opportunity_plan"
CORE = {"op", "key", "expected"}
TIMES = ("human", "wait", "rework", "maintenance")


def covered(windows):
    """Length of the union of half-open intervals. Idle gaps are excluded."""
    total = 0
    last = None
    for start, end in sorted(windows):
        if last is None or start > last:
            last = start
        if end > last:
            total += end - last
            last = end
    return total


def identity(value):
    """Compare existing project keys even if they predate the label restrictions."""
    return "".join(c for c in unicodedata.normalize("NFKC", value).casefold() if c.isalnum())


def label(value, field=None):
    error = f"{field}请填 1 至 100 字，不能只有符号或在两端留空。" if field else BAD
    require(type(value) is str and 0 < len(value) <= 100 and value == value.strip(), error)
    compact = identity(value)
    require(compact, error)
    return compact


def quantity(n, field, low=0, high=10**9):
    try:
        return integer(n, low, high)
    except ValueError:
        raise ValueError(f"{field}请填 {low} 至 {high} 的整数。") from None


def cheapest(plan, proposal):
    floor = quantity(plan["floor"], "最低质量分", 0, 100)
    require(
        type(plan["currency"]) is str and re.fullmatch("[A-Z]{3}", plan["currency"]),
        "币种请填三位大写字母，如 CNY。",
    )
    names = {label(plan["method"])}
    choices = plan["choices"]
    require(type(choices) is list and 1 <= len(choices) <= 20, BAD)
    eligible = {}
    selected = proposal["alternative"]
    for item in choices:
        require(
            type(item) is dict and set(item) == {"method", "feasible", "minutes", "cents", "quality"},
            BAD,
        )
        name = label(item["method"], "替代方法")
        require(name not in names, "候选和替代方法的名称不能重复。")
        require(type(item["feasible"]) is bool, BAD)
        names.add(name)
        time = quantity(item["minutes"], "替代方法的预计耗时（分钟）", 1)
        cost = quantity(item["cents"], "替代方法的预计费用（分）")
        score = quantity(item["quality"], "替代方法的预计质量分", 0, 100)
        problem = ""
        if not item["feasible"]:
            problem = "请先确认替代方法确实可行。"
        elif time > proposal["minutes"]:
            problem = "替代方法的预计耗时超过每项限时。"
        elif score < floor:
            problem = "替代方法的预计质量未达到最低质量分。"
        if not problem:
            eligible[item["method"]] = ((cost, time), item)
        elif item["method"] == selected:
            raise ValueError(problem)
    require(
        selected in eligible and eligible[selected][0] == min(v[0] for v in eligible.values()),
        "请选择所有达标方案中费用最低的替代，费用相同时选耗时最短的。",
    )
    return eligible[selected][1]


def work(s, key):
    """Account for both project-keyed work and work keyed by its own receipt."""
    for row in s.get("mission", key):
        authors = {r["role"] for r in row.get("roster", []) if r["role"] != row.get("reviewer")}
        yield row, authors | {row.get("lead")}
    for row in s.get("study", key):
        yield row, {row["role"]}
    for kind in ("practice", "handoff", "run", "work_order", "app_open"):
        for row in s.get(kind):
            if row.get("project") != key:
                continue
            workers = {m["number"] for m in row.get("members", [])}
            if not row.get("parent"):
                workers.add(row.get("role"))
            yield row, workers
    for row in s.get("app_return"):
        note = s.by_id("note", row["note"])
        if note and note["key"] == key:
            yield row, {note["role"]}


def independent(s, plan, role, *, before=None):
    for row, workers in work(s, plan["key"]):
        if before is not None and row["id"] > before:
            continue
        ordered(plan, row)
        require(role not in workers, "执行人不能签署独立评分")


def seal(plan, probe, review, delivery):
    signed = {k: v for k, v in delivery.items() if k not in {"id", "opportunity_seal"}}
    return digest([plan, probe, review, signed])


def register(s, request, history):
    require(set(request) == CORE | {"method", "floor", "currency", "choices"}, BAD)
    require(len(history) == 2 and not s.last(PLAN, request["key"]), BAD)
    origin, proposal = history
    ordered(origin, proposal)
    require(
        origin["stage"] == 0
        and proposal["stage"] == 1
        and proposal["previous"] == origin["id"]
        and proposal["version"] == origin["version"]
        and proposal["owner"] == origin["owner"]
        and stamp(proposal["at"]) <= s.now,
        BAD,
    )
    key = proposal["key"]
    require(not next(work(s, key), None), "项目已经开始执行，不能事后登记")
    cheapest(request, proposal)
    from .comparison_review import standalone

    data = {k: v for k, v in request.items() if k not in CORE}
    basis = digest([origin, proposal])
    data.update(standalone(s, key, basis))
    return s.put(PLAN, key, basis=basis, proposal=proposal["id"], **data)


def assessment(grade):
    require(type(grade) is dict and set(grade) == {"quality", "severe"}, BAD)
    return dict(quality=integer(grade["quality"], 0, 100), severe=integer(grade["severe"]))


def elapsed(a, b):
    span = stamp(b["at"]) - stamp(a["at"])
    require(span.microseconds == 0 and span.days >= 0, BAD)
    return span.days * 86400 + span.seconds


def trace(s, history, plan):
    """Only the first continuous project version qualifies. A return to work voids a sign-off."""
    origin, proposal, *following = history
    require(plan["basis"] == digest(history[:2]) and plan["proposal"] == proposal["id"], BAD)
    ordered(origin, proposal, plan, *following)
    require(stamp((following or [plan])[-1]["at"]) <= s.now, BAD)
    selected = cheapest(plan, proposal)
    result = dict(
        status="pending",
        plan=plan["id"],
        proposal=proposal["id"],
        method=plan["method"],
        displaced=proposal["displaced"],
        cheapest=selected,
        floor=plan["floor"],
        currency=plan["currency"],
        assessment=None,
        qualified=None,
        elapsed_seconds=None,
        first_qualified_seconds=None,
        delivery=None,
    )
    prev = proposal
    delivery = None
    for row in following:
        stage = integer(row["stage"], 0, 7)
        require(
            row["previous"] == prev["id"]
            and row["owner"] == origin["owner"]
            and (stage == prev["stage"] + 1 or stage <= min(prev["stage"], 4)),
            BAD,
        )
        if row["version"] != origin["version"] or stage < 2 or (delivery and stage != 7):
            return dict(result, status="withdrawn")
        for field in ("alternative", "displaced", "test", "minutes", "stop", "goal"):
            require(row[field] == proposal[field], BAD)
        if stage == 6:
            delivery = row
            probe = prev
        prev = row
    if not delivery:
        return result
    reviews = [row for row in s.get("review", origin["key"]) if row["id"] < delivery["id"]]
    require(reviews, BAD)
    review = reviews[-1]
    ordered(probe, review, delivery)
    reviewer = integer(review["role"], 1)
    require(
        review["id"] == integer(delivery["review_id"], 1)
        and delivery["opportunity_seal"] == seal(plan, probe, review, delivery)
        and review["result"] == "pass"
        and review["version"] == origin["version"]
        and review["owner"] == origin["owner"]
        and review["round"] == probe["id"]
        and reviewer not in (probe["owner"], *probe["contributors"])
        and probe["contributors"] == delivery["contributors"],
        BAD,
    )
    fields(review, "claim counterexample proof")
    fields(delivery, "artifact proof selfcheck")
    independent(s, plan, reviewer, before=delivery["id"])
    grade = assessment(review["assessment"]) if "assessment" in review else None
    passed = grade is not None and grade["quality"] >= plan["floor"] and not grade["severe"]
    seconds = elapsed(origin, delivery)
    return dict(
        result,
        status="accepted",
        delivery=delivery["id"],
        review=review["id"],
        reviewer=reviewer,
        assessment=grade,
        qualified=passed if grade else None,
        elapsed_seconds=seconds,
        first_qualified_seconds=seconds if passed else None,
    )


def locator(value):
    name = label(value)
    require(
        name
        not in {
            "na",
            "null",
            "unknown",
            "none",
            "missing",
            "unavailable",
            "待补",
            "未提供",
            "无",
            "未知",
        }
        and not re.match(
            r"^(?:无|暂无|没有|缺少|缺|未提供|未收到)(?:账单|发票|凭证|凭据|记录)|^(?:no|missing)(?:bill|receipt)",
            name,
        ),
        BAD,
    )
    return digest(name)


def costs(s, ledger, origin, result):
    """Validate explicit owner evidence. Null is unknown and [] is an observed zero."""
    totals = {k + "_seconds": None for k in (*TIMES, "covered", "member")}
    totals.update(paid_cents=None, source="missing")
    if ledger is None:
        return totals
    require(
        type(ledger) is dict
        and set(ledger) == {"source", "delivery", "member", "payment", *TIMES}
        and integer(ledger["delivery"], 1) == result["delivery"],
        BAD,
    )
    totals.update(source="owner_reported", log_ref=locator(ledger["source"]))
    limit = result["elapsed_seconds"]
    payment = ledger["payment"]
    if payment is not None:
        require(
            type(payment) is dict
            and set(payment) == {"bill", "cents", "currency"}
            and payment["currency"] == result["currency"],
            BAD,
        )
        totals.update(paid_cents=integer(payment["cents"]), bill_ref=locator(payment["bill"]))
    seats = {m["number"] for m in s.get("member") if m["id"] < origin["id"]}
    for kind in (*TIMES, "member"):
        windows = ledger[kind]
        if windows is None:
            continue
        require(type(windows) is list and len(windows) <= 200, BAD)
        groups = {}
        spans = []
        until = elapsed(origin, dict(at=s.now.isoformat())) if kind == "maintenance" else limit
        for span in windows:
            require(type(span) is list and len(span) == (3 if kind == "member" else 2), BAD)
            start, end = span[-2:]
            integer(start, 0, until)
            integer(end, start + 1, until)
            spans.append((start, end))
            if kind == "member":
                seat = integer(span[0], 1)
                require(seat in seats and seat != result["reviewer"], BAD)
                groups.setdefault(seat, []).append((start, end))
        if kind == "member":
            occupied = sum(covered(g) for g in groups.values())
            require(occupied == sum(end - start for start, end in spans), BAD)
            totals.update(covered_seconds=covered(spans), member_seconds=occupied)
        else:
            totals[kind + "_seconds"] = covered(spans)
    return totals


def report(s, request):
    fields(request, "key")
    key = request["key"]
    history = list(s.get("project", key))
    require(history and integer(request["expected"], 1) == history[-1]["id"], BAD)
    if request["op"] == PLAN:
        return register(s, request, history)
    require(set(request) in (CORE, CORE | {"ledger"}), BAD)
    plans = list(s.get(PLAN, key))
    result = dict(status="unplanned", delivery=None, qualified=None)
    if plans:
        require(len(plans) == 1 and len(history) >= 2, BAD)
        try:
            result = trace(s, history, plans[0])
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise ValueError(BAD) from error
    return dict(
        result,
        costs=costs(s, request.get("ledger"), history[0], result),
        net_savings=None,
        field_evidence=False,
    )
