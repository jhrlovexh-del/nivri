"""Counterfactual checks for self-reported exploration outcomes. Advisory only."""

from collections import defaultdict
from datetime import datetime, timedelta
from fractions import Fraction

LANES = ("core", "adjacent", "open")


def _move(counts, weights):
    # Require a unique direction. An arbitrary tie must not favor the first lane.
    rates = [Fraction(r["used"], r["minutes"]) if r["minutes"] else Fraction(0) for r in counts]
    high = max(rates)
    low = min(rates)
    if high == low or rates.count(high) != 1 or rates.count(low) != 1:
        return None
    source, target = rates.index(low), rates.index(high)
    if weights[source] < 10:
        return None
    return source, target


def _count(rows):
    by_lane = {lane: dict(total=0, used=0, minutes=0) for lane in LANES}
    for r in rows:
        data = by_lane[r["lane"]]
        data["total"] += 1
        data["used"] += int(r["used"])
        data["minutes"] += r["minutes"]
    return list(by_lane.values())


def _challenge(rows, counts, weights, direction):
    """Delete one observation at a time, keeping the remaining times and outcomes fixed."""
    pivot = []
    for row in rows:
        reduced = [r.copy() for r in counts]
        lane = reduced[LANES.index(row["lane"])]
        lane["total"] -= 1
        lane["minutes"] -= row["minutes"]
        lane["used"] -= int(row["used"])
        if _move(reduced, weights) != direction:
            pivot.append(row["entry"])
    return pivot


def latest_notes(s, key=None):
    # Store iteration follows event order even for equal timestamps.
    return {note["parent"]: note["id"] for note in s.get("explore_note", key)}


def assess(s):
    from .evidence import locator

    previous = s.last("weights", "team") or {"id": 0, "values": [60, 25, 15]}
    start = previous["id"]
    weights = previous["values"]
    cutoff = s.now - timedelta(days=180)
    entries = {}
    spent = set()
    for r in s.get("outcome"):
        if r["id"] <= start or datetime.fromisoformat(r["at"]) < cutoff:
            # A new allocation window may not turn an old receipt into another result.
            spent.add(locator(r["proof"]))
        else:
            entries[r["entry"]] = r
    excluded = {r["result_id"] for r in s.get("outcome_exclude")}
    recent = [r for r in entries.values() if cutoff <= datetime.fromisoformat(r["at"]) <= s.now]
    current = [r for r in recent if r["id"] not in excluded]
    # The location of the material alone cannot establish that it changed
    # an action. Keep the claim and its time on file, including old imports.
    sources = {r["id"]: r["source"] for r in s.get("explore")}
    source_only = {r["entry"] for r in current if r["used"] and r["proof"] == sources.get(r["entry"])}
    notes = latest_notes(s)
    recheck = {r["entry"] for r in current if notes.get(r["entry"]) != r.get("reviewed_note")}
    pending = recheck | source_only
    # Still reserve a pending receipt so another lane cannot claim it.
    proofs = defaultdict(list)
    for r in current:
        proofs[locator(r["proof"])].append(r)
    held = []
    rows = []
    for key, group in proofs.items():
        if key in spent or not key or not key.isprintable() or len(group) != 1:
            held.extend(r["entry"] for r in group)
        elif group[0]["entry"] not in pending:
            rows.extend(group)
    counts = _count(rows)
    proposal = weights.copy()
    pivots = []
    enough = min(c["total"] for c in counts) >= 3
    if enough:
        direction = _move(counts, weights)
        if direction:
            pivots = _challenge(rows, counts, weights, direction)
            if not pivots and not held and not pending:
                source, target = direction
                proposal[source] -= 5
                proposal[target] += 5
    held_set = set(held)
    # In a prospective window, an adoption count alone cannot justify reallocating.
    window = next(s.get("discovery_plan", latest=True), None)
    if window and window["id"] > start:
        from .discovery_impact import inspect

        proposal = inspect(s, window)["suggestion"]
    return dict(
        suggestion=proposal,
        counts=counts,
        changed=proposal != weights,
        held=sorted(held),
        recheck=sorted(recheck),
        source_only=sorted(source_only),
        current={str(r["entry"]): r["id"] for r in current if r["entry"] in held_set},
        excluded=sorted(r["entry"] for r in recent if r["id"] in excluded),
        sensitivity=sorted(pivots),
        checked=len(rows) if enough and _move(counts, weights) else 0,
    )


def exclude(s, n, key, d):
    from .store import fields, integer, require

    fields(d, "reason")
    target = integer(d["entry"], 1)
    result = integer(d["result_id"], 1)
    item = s.by_id("outcome", result)
    require(
        item
        and item["role"] == n
        and item["key"] == key
        and item["entry"] == target
        and assess(s)["current"].get(str(target)) == result,
        "核对已更新或不再重复，先刷新再决定",
    )
    return s.put("outcome_exclude", key, entry=target, result_id=result, reason=d["reason"], role=n)
