"""Read a registered comparison in the current personal store, never an imported shelf."""

from . import net_benefit, outcome_review, portable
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


def read(path, cmd):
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
        return dict(plan=item, report=report)
