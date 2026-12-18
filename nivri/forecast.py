"""Derive an advisory break-even point from adjacent batches. No method is adopted here."""

from datetime import datetime, timedelta
from fractions import Fraction

from .opportunities import influence


def _cost(r):
    # Four complete pairs. Do not count idle time saved on a noisy machine as algorithmic value.
    before, after = (r["stages"][name] for name in ("baseline", "candidate"))
    unit = Fraction(before[3], 4 * r["questions"])
    penalty = sum(max(0, after[i] - before[i]) for i in (0, 1, 4))
    tax = Fraction(after[2] + after[3] + penalty, 4)
    return unit, tax


def derive(rows, now):
    """Chronological, one family. Changed tools reset the window, failures within it remain visible."""
    items = []
    seen = {}
    revisions = set()
    last = rows[-1] if rows else {}
    method = last.get("implementation")

    def closed(reason):
        return dict(state=reason, batches=len(items))

    if not method:
        return closed("unbound")
    for r in reversed(rows):
        if r["label"] != last["label"]:
            return closed("mixed")
        if r.get("implementation") != method:
            break
        age = now - datetime.fromisoformat(r["at"])
        if age < timedelta(0):
            return closed("clock")
        if age >= timedelta(days=7):
            break
        if not r.get("stages"):
            return closed("unmeasured")
        if r["frozen"] in seen:
            if seen[r["frozen"]] != r["revision"]:
                return closed("shared")
            return closed("repeated")
        if r["revision"] in revisions:
            return closed("repeated")
        revisions.add(r["revision"])
        items.append(r)
        seen[r["frozen"]] = r["revision"]
    if any(r["failed"] for r in items):
        return closed("quality")
    if len(items) < 2:
        return closed("cold")
    # Source walking scales with syntax size, not with the number of queries.
    if any(r.get("scan_mode") for r in items):
        return closed("source_size")
    values = [_cost(r) for r in items]
    unit = min(u for u, t in values)
    tax = max(t for u, t in values)
    if unit <= 0:
        return closed("unmeasured")
    floor = tax // unit + 1
    lower = (9 * min(r["questions"] for r in items) + 9) // 10
    upper = min(4096, 11 * max(r["questions"] for r in items) // 10)
    # No prior loss can be hidden by the latest success.
    wins = [influence(r)["decision"] == "recheck" for r in items]
    mode = "shadow" if all(wins) else "mixed_results" if any(wins) else "retain"
    first = max(lower, floor)
    if mode == "shadow" and first > upper:
        mode = "expensive"
    return dict(
        state=mode,
        implementation=method,
        label=last["label"],
        batches=len(items),
        floor=floor,
        minimum=first,
        maximum=upper,
        unit_ns=int(unit),
        tax_ns=-(-tax // 1),
        until=(min(datetime.fromisoformat(r["at"]) for r in items) + timedelta(days=7)).isoformat(),
        sources=[r["frozen"] for r in items],
        revisions=[r["revision"] for r in items],
    )


def propose(model, label, method, questions, revision, frozen, now):
    if type(questions) is not int or questions < 1 or questions > 4096:
        raise ValueError("问题数超出已核验范围")
    if model["state"] != "shadow":
        return model["state"]
    if model["label"] != label or model["implementation"] != method:
        return "changed"
    if now >= datetime.fromisoformat(model["until"]):
        return "expired"
    if revision in model["revisions"] or frozen in model["sources"]:
        return "repeated"
    if not model["minimum"] <= questions <= model["maximum"]:
        return "outside"
    return "shadow"


def feedback(rows, now):
    """Retrospective only: estimate from the prefix, then reveal the latest paired outcome."""
    current = derive(rows, now)
    status = current["state"]
    if status in {"cold", "unbound"}:
        return None
    result = {"state": status, "batches": current["batches"], "review": False}
    if "floor" in current:
        result.update(
            {key: current[key] for key in ("minimum", "maximum", "unit_ns", "tax_ns", "floor", "until")}
        )
    if len(rows) < 3 or "floor" not in current and status != "quality":
        return result
    latest = rows[-1]
    previous = derive(rows[:-1], now)
    if previous["state"] not in ("shadow", "retain", "mixed_results", "expensive"):
        return result
    if previous.get("implementation") != latest.get("implementation"):
        return result
    decision = propose(
        previous,
        latest["label"],
        latest["implementation"],
        latest["questions"],
        latest["revision"],
        latest["frozen"],
        now,
    )
    if decision not in ("shadow", "retain", "mixed_results", "expensive"):
        return result
    prior = rows[:-1][-previous["batches"] :]
    if latest["revision"] in previous["revisions"] or latest["frozen"] in previous["sources"]:
        return result
    low = min(r["questions"] for r in prior)
    high = max(r["questions"] for r in prior)
    if not 9 * low <= 10 * latest["questions"] <= 11 * high:
        return result
    positive = not latest["failed"] and influence(latest)["decision"] == "recheck"
    if decision == "shadow":
        result["replay"] = "supported" if positive else "regressed"
    elif positive:
        result["replay"] = "missed"
        result["review"] = status == "mixed_results" and influence(prior[-1])["decision"] == "recheck"
    else:
        result["replay"] = "retained"
    return result
