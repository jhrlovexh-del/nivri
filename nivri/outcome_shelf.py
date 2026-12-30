"""Read a registered comparison in the current personal store, never an imported shelf."""

from . import net_benefit, outcome_review
from .receipt_chain import stamp
from .store import digest, integer, require

LIST, OPEN = OPS = ("delivery_comparisons", "delivery_comparison")
CHANGED = "比较批次或凭据无法核对，请刷新批次。"


def summary(s, row):
    plan = outcome_review.checked_plan(s, row["key"], row["id"])
    spec = plan["controls"]
    return dict(
        number=plan["id"],
        available=True,
        check=digest(plan),
        registered=len(spec["cases"]),
        family=spec["family"],
        baseline=spec["baseline"],
        candidate=spec["candidate"],
        currency=spec["currency"],
        floor=spec["floor"],
        cap_cents=spec["cap_cents"],
        minutes=spec["minutes"],
        observe_seconds=spec["observe_seconds"],
        hourly_cents=net_benefit.rate(spec["valuation"]) if "valuation" in spec else None,
    )


def selected(s, cmd):
    plan = s.by_id(outcome_review.PLAN, integer(cmd["number"], 1))
    require(plan, CHANGED)
    item = summary(s, plan)
    require(item["check"] == cmd["check"], CHANGED)
    return plan, item


def _signed(s, item, result):
    if not result["end"] or item["hourly_cents"] is None:
        return None
    end = s.by_id("project", result["end"])
    if not end or end["stage"] != 6:
        return None
    since = (s.now - stamp(end["at"])).total_seconds()
    return dict(
        delivery=end["id"],
        remaining=max(0, item["observe_seconds"] - int(since)),
        seconds=result["elapsed_seconds"],
    )


def read(path, cmd):
    from . import portable

    listing = cmd["op"] == LIST
    require(
        cmd["op"] in OPS and set(cmd) == ({"op"} if listing else {"op", "number", "check"}), CHANGED
    )
    if listing and not path.exists():
        return dict(rows=[])
    with portable.snapshot(path) as s:
        if listing:
            rows = []
            for plan in s.get(outcome_review.PLAN):
                try:
                    rows.append(summary(s, plan))
                except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError):
                    rows.append(dict(number=plan["id"], available=False))
            return dict(rows=rows[::-1])
        plan, item = selected(s, cmd)
        report = outcome_review.report(
            s, dict(op="outcome_review", key=plan["key"], expected=plan["id"])
        )
        # JS numbers cannot always preserve the unrounded numerator of the full batch.
        if net := report["net_savings"]:
            for amount in (net, *net["pairs"]):
                amount["exact_cents"] = [str(n) for n in amount["exact_cents"]]
        signed = [
            _signed(s, item, pair[arm]) for pair in report["pairs"] for arm in outcome_review.ARMS
        ]
        return dict(plan=item, report=report, signed=signed)
