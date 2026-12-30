"""Replay an owner's cost evidence for a frozen C6 population. This cannot attest the sources."""

import re
from fractions import Fraction

from . import opportunity_review as effort
from .receipt_chain import ordered, stamp
from .store import digest, fields, integer, require

RECEIPT = "outcome_receipt"
BAD = "请核对事前单价、签收、观察期、工时、账单明细和挤占记录。"
CONSEQUENCES = ("unaffected", "delayed", "lost")
_UNSETTLED = re.compile(
    r"^0+$|待(?:补|查|核|开|付|结|定|确认|出账)|未知|缺失|暂缺|不确定|"
    r"尚未付|未付$|未(?:知|提供|确认|收到|结算|结清|付款|支付|出账|核实|入账)|"
    r"(?:无|暂无|没有|缺少|缺)(?:账单|明细|凭据|凭证|工时|记录|票据|收据|发票)|"
    r"估价|估算|预估|占位|unknown|pending|unpaid|unsettled|notsettled|notpaid|unavailable|"
    r"missing|placeholder|^(?:todo|tbd|none|null|na|no)(?:invoice|bill|receipt|record|evidence|details)?$"
)


def _reference(value, field="凭据代号"):
    require(
        not _UNSETTLED.search(effort.label(value, field)),
        f"{field}待补、待结算或未知，不能用于净额核算。",
    )
    return effort.locator(value)


def rate(valuation):
    require(type(valuation) is dict and set(valuation) == {"hourly_cents", "source"}, BAD)
    _reference(valuation["source"], "计价依据")
    return effort.quantity(valuation["hourly_cents"], "本人每小时单价（分）")


def _sources(evidence, *, historical=False):
    ledger = evidence["ledger"]
    raw = [ledger["source"], ledger["payment"]["bill"], evidence["impact"]["source"]]
    raw.extend(line["source"] for line in evidence["lines"])
    # Old rows still own their source lines. Changing today's settlement
    # rules must not invalidate their identity or block unrelated projects.
    locate = effort.locator if historical else _reference
    refs = {locate(x) for x in raw}
    require(len(refs) == len(raw), BAD)
    return refs


def _check(s, plan, project, evidence, at, *, historical=False):
    """Reconstruct the receipt from the original project and individual statement lines."""
    spec = plan["controls"]
    require(type(evidence) is dict and set(evidence) == {"ledger", "lines", "impact"}, BAD)
    ledger, lines, impact = (evidence[k] for k in ("ledger", "lines", "impact"))
    history = list(s.get("project", project))
    require(history and type(ledger) is dict, BAD)
    trace = effort.report(s, dict(op="opportunity_review", key=project, expected=history[-1]["id"]))
    require(trace["status"] == "accepted" and trace["currency"] == spec["currency"], BAD)
    end = s.by_id("project", trace["delivery"])
    ordered(plan, history[0], end)
    horizon = trace["elapsed_seconds"] + spec["observe_seconds"]
    require(stamp(at) <= s.now and effort.elapsed(history[0], dict(at=at)) >= horizon, BAD)
    costs = effort.costs(s, ledger, history[0], trace)
    require(costs["paid_cents"] is not None and None not in costs.values(), BAD)
    require(all(trace["elapsed_seconds"] <= a < b <= horizon for a, b in ledger["maintenance"]), BAD)
    require(type(lines) is list and 1 <= len(lines) <= 100, BAD)
    paid = 0
    for line in lines:
        require(
            type(line) is dict
            and set(line) == {"delivery", "start", "end", "currency", "cents", "source"}
            and integer(line["delivery"], 1) == end["id"]
            and line["currency"] == spec["currency"],
            BAD,
        )
        start = integer(line["start"], 0, horizon)
        integer(line["end"], start + 1, horizon)
        paid += integer(line["cents"], -(10**9))  # include actual credits, never list prices
    require(paid == costs["paid_cents"], BAD)
    require(
        type(impact) is dict
        and set(impact) == {"work", "consequence", "cents", "currency", "source"}
        and impact["work"] == trace["displaced"]
        and impact["currency"] == spec["currency"]
        and impact["consequence"] in CONSEQUENCES,
        BAD,
    )
    loss = integer(impact["cents"])
    require(impact["consequence"] != "unaffected" or loss == 0, BAD)
    refs = _sources(evidence, historical=historical)
    # Stage 7 follow-up may be appended without changing an earlier delivery.
    anchor = digest(
        [
            plan,
            [r for r in history if r["id"] <= end["id"]],
            s.by_id(effort.PLAN, trace["plan"]),
            [r for r in s.get("review", project) if r["id"] <= end["id"]],
        ]
    )
    return anchor, refs, end


def _seal(anchor, project, at, evidence, previous, reason):
    return digest([RECEIPT, anchor, project, at, evidence, previous, reason])


def _replay(s, plan, project):
    previous = None
    for row in s.get(RECEIPT, project):
        anchor, _, end = _check(s, plan, project, row["evidence"], row["at"], historical=True)
        ordered(previous or end, row)
        require(
            integer(row["plan"], 1) == plan["id"] and row["previous"] == (previous and previous["id"]),
            BAD,
        )
        require(
            row["seal"]
            == _seal(anchor, project, row["at"], row["evidence"], row["previous"], row["reason"]),
            BAD,
        )
        previous = row
    return previous


def prepare(s, plan, request):
    """Shared validation for an owner preview, a confirmed entry and the local CLI."""
    fields(request, "project")
    project = request["project"]
    arms = ("baseline", "candidate")
    spec = plan["controls"]
    require("valuation" in spec and any(project == c[a] for c in spec["cases"] for a in arms), BAD)
    old = _replay(s, plan, project)
    keys = {"op", "key", "expected", "project", "ledger", "lines", "impact"}
    require(set(request) == keys | ({"replaces", "reason"} if old else set()), BAD)
    if old:
        require(integer(request["replaces"], 1) == old["id"], BAD)
        _reference(request["reason"])
    facts = {k: request[k] for k in ("ledger", "lines", "impact")}
    anchor, refs, _ = _check(s, plan, project, facts, s.now.isoformat())
    for row in s.get(RECEIPT):
        if row["key"] != project:
            require(
                refs.isdisjoint(_sources(row["evidence"], historical=True)),
                "不同项目不能重复归属同一行成本凭据。",
            )
    return anchor, facts


def record(s, plan, request):
    anchor, facts = prepare(s, plan, request)
    project = request["project"]
    previous, reason = request.get("replaces"), request.get("reason")
    seal = _seal(anchor, project, s.now.isoformat(), facts, previous, reason)
    return s.put(
        RECEIPT, project, evidence=facts, plan=plan["id"], seal=seal, previous=previous, reason=reason
    )


def replay(s, plan, project):
    try:
        row = _replay(s, plan, project)
        if row is None:
            return dict(status="missing")
        data = row["evidence"]
        try:
            _sources(data)
        except ValueError:
            # The entire chain verified. Only the latest evidence is
            # unsettled, so an owner may replace it, but cannot count it.
            return dict(status="unsettled", receipt=row["id"])
        return dict(
            status="recorded",
            receipt=row["id"],
            ledger=data["ledger"],
            impact=data["impact"],
            previous=row["previous"],
            line_count=len(data["lines"]),
        )
    except (ValueError, KeyError, TypeError, IndexError, ArithmeticError, AttributeError):
        # The C6 reader must still show the original delivery, timeout and quality.
        return dict(status="invalid")


def totals(ledger, impact):
    return dict(
        delivery=ledger["delivery"],
        paid_cents=ledger["payment"]["cents"],
        owner_seconds=effort.covered(ledger["human"]) + effort.covered(ledger["maintenance"]),
        consequence=impact["consequence"],
        loss_cents=impact["cents"],
    )


def _summary(item):
    """Give enough numbers to recompute the comparison without exposing source text."""
    result = dict(status=item["status"], id=item.get("receipt"))
    if item["status"] == "recorded":
        result.update(
            previous=item["previous"],
            line_count=item["line_count"],
            **totals(item["ledger"], item["impact"]),
        )
    return result


def _difference(receipts, pairs, spec):
    hourly = rate(spec["valuation"])

    def amount(paid, owner, loss):
        # Preserve fractional cents until the final sum, rounding ties to even.
        exact = Fraction(owner * hourly, 3600) + paid + loss
        return dict(
            paid_saved_cents=paid,
            owner_seconds_saved=owner,
            loss_avoided_cents=loss,
            net_cents=round(exact),
            exact_cents=[exact.numerator, exact.denominator],
        )

    rows = []
    for i, pair in enumerate(pairs):
        a, b = receipts[2 * i : 2 * i + 2]
        delta = pair["delta"]  # C6 uses candidate - baseline.
        diff = amount(
            -delta["paid_cents"],
            -delta["human_seconds"] - delta["maintenance_seconds"],
            a["impact"]["cents"] - b["impact"]["cents"],
        )
        rows.append(dict(diff, receipts=[a["receipt"], b["receipt"]]))
    total = amount(
        *(
            sum(row[k] for row in rows)
            for k in ("paid_saved_cents", "owner_seconds_saved", "loss_avoided_cents")
        )
    )
    return dict(
        total,
        hourly_cents=hourly,
        currency=spec["currency"],
        pairs=rows,
        basis="owner_receipts",
        reference="registered_baseline",
        direction="baseline_minus_candidate",
    )


def _owner_overlap(s, plan, receipts):
    """One owner clock across project batches, irrespective of the assigned lead."""
    spans = []
    personal = 0
    for item in receipts:
        if item["status"] != "recorded":
            continue
        ledger = item["ledger"]
        project = s.by_id("project", ledger["delivery"])["key"]
        start = next(s.get("project", project))
        offset = int(stamp(start["at"]).timestamp())
        for k in ("human", "maintenance"):
            personal += effort.covered(ledger[k])
            spans.extend((offset + a, offset + b) for a, b in ledger[k])
    if effort.covered(spans) < personal:
        return True
    if not spans:
        return False
    begin = min(a for a, _ in spans)
    end = max(b for _, b in spans)
    own = {c[k] for c in plan["controls"]["cases"] for k in ("baseline", "candidate")}
    latest = {r["key"]: r for r in s.get(RECEIPT) if r["key"] not in own}
    others = []
    for key, row in latest.items():
        if stamp(row["at"]).timestamp() <= begin:
            continue
        history = list(s.get("project", key))
        if not history:
            return None
        offset = int(stamp(history[0]["at"]).timestamp())
        if offset >= end:
            continue
        source = s.by_id("outcome_plan", row["plan"])
        if not source or source["basis"] != digest([source["controls"], source["seats"]]):
            return None
        # A correction may arrive much later. Bound the eligible clock by
        # the original sealed delivery, even if work has since reopened.
        signed = next((i for i, r in enumerate(history) if r["stage"] == 6), None)
        if signed is None:
            return None
        original = effort.trace(s, history[: signed + 1], s.last(effort.PLAN, key))
        if original["delivery"] != row["evidence"]["ledger"]["delivery"]:
            return None
        stop = offset + original["elapsed_seconds"] + source["controls"]["observe_seconds"]
        if not any(offset < b and a < stop for a, b in spans):
            continue
        other = replay(s, source, key)
        if other["status"] != "recorded":
            return None
        for kind in ("human", "maintenance"):
            others.extend((offset + a, offset + b) for a, b in other["ledger"][kind])
    # A clash between two *other* batches must not affect this one.
    return effort.covered(spans + others) < personal + effort.covered(others)


def assess(s, plan, receipts, report):
    """Only compare like-quality completed pairs. A negative amount remains a loss."""
    pairs = report["pairs"]
    missing = sum(r["status"] == "missing" for r in receipts)
    invalid = sum(r["status"] in ("invalid", "unsettled") for r in receipts)
    try:
        overlap = _owner_overlap(s, plan, receipts)
    except (KeyError, TypeError, ValueError, ArithmeticError, AttributeError):
        overlap = None
    valid = (
        not missing
        and not invalid
        and overlap is False
        and report["order_verified"]
        and len(pairs) % 2 == 0
        and all(
            p[arm]["status"] == "qualified"
            and p[arm]["observed_severe"] == 0
            and p[arm]["ungraded_reviews"] == 0
            for p in pairs
            for arm in ("baseline", "candidate")
        )
        and all(
            None not in p["delta"].values()
            and p["delta"]["quality"] >= 0
            and p["candidate"]["failed_reviews"] <= p["baseline"]["failed_reviews"]
            for p in pairs
        )
    )
    report["accounting"] = dict(
        expected=len(receipts),
        missing=missing,
        invalid=invalid,
        owner_overlap=overlap,
        receipts=[_summary(r) for r in receipts],
    )
    if not valid:
        if report["decision"] != "retain":
            report["decision"] = "insufficient"
        return
    net = _difference(receipts, pairs, plan["controls"])
    report["net_savings"] = net
    if net["exact_cents"][0] < 0 or any(
        row["loss_avoided_cents"] < 0
        or CONSEQUENCES.index(receipts[2 * i + 1]["impact"]["consequence"])
        > CONSEQUENCES.index(receipts[2 * i]["impact"]["consequence"])
        for i, row in enumerate(net["pairs"])
    ):
        report["decision"] = "retain"
