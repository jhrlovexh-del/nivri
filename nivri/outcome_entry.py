"""Owner-reviewed batch registration, project assessment and signed receipts."""

from . import net_benefit, outcome_project, outcome_review, outcome_shelf
from .store import digest, fields, integer, require
from .team import member


def _batch(s, change):
    seats = change.get("seats")
    require(type(seats) is list and len(seats) == 2, outcome_review.BAD)
    request = {k: v for k, v in change.items() if k != "seats"}
    batch = outcome_review.prepare_registration(s, request)
    require(
        [integer(x, 1) for x in seats] == batch["seats"],
        "负责人或复核人已变化，请刷新工作台并重新核对。",
    )
    return batch


def _resolve(s, change):
    plan, _ = outcome_shelf.selected(s, change)
    spec = plan["controls"]
    pair = integer(change["pair"], 1, len(spec["cases"]))
    case = spec["cases"][pair - 1]
    arm = change["arm"]
    require(arm in outcome_review.ARMS, net_benefit.BAD)
    # A real delivery can be recorded even with a failing grade. A nonmatching
    # project or an unsigned review cannot supply this pair's costs.
    result = outcome_review._read(s, plan, case, arm, None)
    end = result["end"]
    require(
        end and end.get("stage") == 6 and end["id"] == integer(change["ledger"]["delivery"], 1),
        net_benefit.BAD,
    )
    keys = {"op", "number", "check", "pair", "arm"}
    facts = {"ledger", "lines", "impact"}
    if "replaces" in change:
        facts |= {"replaces", "reason"}
    require(set(change) == keys | facts, net_benefit.BAD)
    request = dict(
        op=net_benefit.RECEIPT,
        key=plan["key"],
        expected=plan["id"],
        project=case[arm],
        **{k: change[k] for k in facts},
    )
    # Browsers turn CRLF into LF in a textarea. Match all other characters
    # exactly, then store the original proposal, including its line endings.
    impact = request["impact"]
    require(type(impact) is dict, net_benefit.BAD)
    fields(impact, "work")
    proposal = list(s.get("project", case[arm]))[1]["displaced"]
    require(
        impact["work"] == proposal.replace("\r\n", "\n").replace("\r", "\n")
        or impact["work"] == proposal,
        net_benefit.BAD,
    )
    request["impact"] = dict(impact, work=proposal)
    return plan, request


def preview(s, change):
    if change["op"] == outcome_project.CREATE:
        return outcome_project.preview(s, change)
    if change["op"] == outcome_review.PLAN:
        batch = _batch(s, change)
        controls = batch["controls"]
        return dict(anchor=batch["basis"], pairs=len(controls["cases"]), priced="valuation" in controls)
    plan, request = _resolve(s, change)
    anchor, facts = net_benefit.prepare(s, plan, request)
    spec = plan["controls"]
    roles = {spec["owner"], spec["reviewer"]}
    roles.update(row[0] for row in facts["ledger"]["member"])
    # Only the short-lived preview depends on today's seats. Signed history
    # continues to replay against the versions at the original delivery.
    seats = [member(s, number)["id"] for number in sorted(roles)]
    return dict(
        anchor=digest([anchor, seats]),
        previous=request.get("replaces"),
        line_count=len(facts["lines"]),
        **net_benefit.totals(facts["ledger"], facts["impact"]),
    )


def commit(s, change):
    if change["op"] == outcome_project.CREATE:
        return outcome_project.commit(s, change)
    if change["op"] == outcome_review.PLAN:
        plan = s.put(outcome_review.PLAN, change["key"], **_batch(s, change))
        return dict(id=plan["id"], check=digest(s.by_id(outcome_review.PLAN, plan["id"])))
    plan, request = _resolve(s, change)
    entry = net_benefit.record(s, plan, request)
    return dict(id=entry["id"])
