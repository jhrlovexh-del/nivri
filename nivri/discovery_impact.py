"""Owner review of discoveries, including a prospective audit of silent items."""

from collections import Counter, defaultdict
from datetime import timedelta
from fractions import Fraction

from .allocation import LANES, latest_notes
from .opportunity_review import label, locator
from .receipt_chain import ordered, stamp
from .store import digest, fields, integer, require

PLAN = "discovery_plan"
CHECK = "discovery_check"
BAD = "请核对探索窗口、原选择、实际行动、抽查与后续凭据。"


def _period(p):
    start = stamp(p["at"])
    end = start + timedelta(days=p["days"])
    return start, end, end + timedelta(days=p["followup_days"])


def _weights(s):
    return s.last("weights", "team") or dict(id=0, values=[60, 25, 15])


def _latest(s):
    return next(s.get(PLAN, latest=True), None)


def _register(s, d):
    require(
        set(d) == {"op", "key", "days", "followup_days", "audit_every"} and not s.last(PLAN, d["key"]),
        BAD,
    )
    old = _latest(s)
    require(not old or s.now >= _period(old)[2], BAD)
    return s.put(
        PLAN,
        d["key"],
        days=integer(d["days"], 1, 90),
        followup_days=integer(d["followup_days"], 1, 90),
        audit_every=integer(d["audit_every"], 1, 20),
        weights=_weights(s)["id"],
    )


def _material(row):
    try:
        return label(row["source"].strip()), label(row["version"].strip())
    except (ValueError, AttributeError):
        return None


def capture(s, d):
    data = d["discovery"]
    plan = _latest(s)
    require(
        type(data) is dict
        and set(data) == {"plan", "channel", "autonomous", "choice"}
        and plan
        and plan["id"] == integer(data["plan"], 1)
        and type(data["autonomous"]) is bool
        and type(d.get("urgent", False)) is bool,
        BAD,
    )
    start, end, _ = _period(plan)
    require(
        start <= s.now < end
        and data["channel"] in ("watch", "search", "request", "other")
        and not (data["channel"] == "request" and data["autonomous"]),
        BAD,
    )
    label(data["choice"])
    material = _material(d)
    require(material and all(_material(existing) != material for existing in s.get("explore")), BAD)
    return dict(data, notified=d.get("urgent", False))


def decision(s, source, request):
    d = request["decision"]
    origin = source.get("discovery")
    require(
        origin
        and type(d) is dict
        and set(d) == {"action", "read", "interruption"}
        and type(d["read"]) is bool,
        BAD,
    )
    plan = s.by_id(PLAN, origin["plan"])
    require(plan and stamp(source["at"]) <= s.now < _period(plan)[1], BAD)
    minutes = integer(d["interruption"], 0, integer(request["spent"], 1))
    require(not minutes or origin["notified"], BAD)
    changed = label(d["action"]) != label(origin["choice"])
    require((not changed or request["used"]) and (not request["used"] or d["read"]), BAD)
    return dict(d, source_digest=digest(source))


def _record(s, p, item, result, note, banned, claims):
    origin = item["discovery"]
    voted = result["decision"]
    ordered(p, item, result)
    require(
        origin["plan"] == p["id"]
        and voted["source_digest"] == digest(item)
        and result["key"] == item["key"]
        and result["role"] == item["role"]
        and result["lane"] == item["lane"]
        and result.get("reviewed_note") == note
        and result["id"] not in banned
        and stamp(result["at"]) < _period(p)[1],
        BAD,
    )
    if origin["notified"]:
        signal = s.by_id("signal", item["id"] + 1)
        require(
            signal
            and signal["urgent"] is True
            and signal["role"] == item["role"]
            and signal["subject"] == item["key"]
            and signal["revision"] == item["version"]
            and signal["message"] == item["impact"],
            BAD,
        )
        ordered(item, signal, result)
    require(
        claims[locator(result["proof"])] == {item["id"]}
        and locator(result["proof"]) != locator(item["source"]),
        BAD,
    )
    for choice in (voted["action"], origin["choice"]):
        require(
            label(choice)
            not in {"待定", "暂缺", "未记录", "未决定", "待确认", "不详", "不清楚", "tbd"},
            BAD,
        )
    changed = locator(voted["action"]) != locator(origin["choice"])
    require((not changed or result["used"]) and (not result["used"] or voted["read"]), BAD)
    return dict(
        entry=item["id"],
        result=result["id"],
        lane=item["lane"],
        read=voted["read"],
        changed=changed,
        channel=origin["channel"],
        autonomous=origin["autonomous"],
        silent=not origin["notified"],
        minutes=result["minutes"],
        interruption_minutes=integer(voted["interruption"], 0, result["minutes"]),
        basis=digest([item, result]),
    )


def _cohort(s, p):
    start, end, _ = _period(p)
    items = []
    outcomes = {}
    claims = defaultdict(set)
    for item in s.get("explore"):
        if p["id"] < item["id"] and start <= stamp(item["at"]) < end:
            items.append(item)
        try:
            claims[locator(item["source"])].add(None)
        except ValueError:
            continue
    for result in s.get("outcome"):
        outcomes[result["entry"]] = result
        try:
            claims[locator(result["proof"])].add(result["entry"])
        except ValueError:
            continue
    notes = latest_notes(s)
    banned = {r["result_id"] for r in s.get("outcome_exclude")}
    sources = Counter(_material(r) for r in items)
    notices = {
        (r["role"], r["subject"], r["revision"])
        for r in s.get("signal")
        if r.get("urgent") and r.get("origin", "notice") in ("notice", "local")
    }
    rows = []
    skipped = []
    silent = Counter()
    for item in items:
        entry, lane = item["id"], item["lane"]
        origin = item.get("discovery")
        sample = False
        if origin and not origin["notified"]:
            sample = silent[lane] % p["audit_every"] == 0
            silent[lane] += 1
        try:
            row = _record(s, p, item, outcomes[entry], notes.get(entry), banned, claims)
            require(sources[_material(item)] == 1, BAD)
            if row["silent"]:
                require((item["role"], item["key"], item["version"]) not in notices, BAD)
        except (ValueError, KeyError, TypeError):
            skipped.append(entry)
            continue
        row.update(sample=sample, required=sample or row["changed"] or not row["silent"])
        rows.append(row)
    return rows, skipped, claims


def _check(s, d, p, rows, claims):
    require(
        set(d) - {"previous"} == {"op", "key", "expected", "entry", "result", "verdict", "proof"}
        and s.now >= _period(p)[2],
        BAD,
    )
    entry = integer(d["entry"], 1)
    previous = s.last(CHECK, str(entry))
    require(
        (not previous and "previous" not in d)
        or (
            previous
            and previous["verdict"] == "unknown"
            and integer(d.get("previous"), 1) == previous["id"]
            and stamp(previous["at"]) <= s.now
        ),
        BAD,
    )
    row = next((r for r in rows if r["entry"] == entry), None)
    require(
        row and row["required"] and row["result"] == integer(d["result"], 1),
        BAD,
    )
    verdict = d["verdict"]
    allowed = (
        ("effective", "ineffective")
        if row["changed"]
        else ("missed", "neutral")
        if row["silent"]
        else ("irrelevant", "neutral")
    )
    require(verdict in (*allowed, "unknown"), BAD)
    proof = locator(d["proof"])
    require(
        proof not in claims
        and proof != locator(s.by_id("explore", entry)["source"])
        and not any(old["receipt"] == proof for old in s.get(CHECK)),
        BAD,
    )
    return s.put(
        CHECK,
        str(entry),
        plan=p["id"],
        previous=d.get("previous"),
        basis=row["basis"],
        verdict=verdict,
        seal=digest([p["id"], row["basis"], verdict, proof, d.get("previous")]),
        receipt=proof,
        proof=d["proof"],
    )


def _counts(rows):
    counts = dict(total=len(rows))
    for k in (
        "read",
        "autonomous",
        "changed",
        "effective",
        "missed",
        "false_alarm",
        "silent",
        "sample",
        "useful",
        "minutes",
        "interruption_minutes",
    ):
        counts[k] = sum(int(r[k]) for r in rows)
    counts["channels"] = dict(Counter(r["channel"] for r in rows))
    counts["notified"] = counts["total"] - counts["silent"]
    return counts


def _direction(counts, weights, omit=None):
    groups = [counts[k] for k in LANES]
    if omit:
        index = LANES.index(omit["lane"])
        reduced = groups[index].copy()
        reduced["total"] -= 1
        reduced["notified"] -= int(not omit["silent"])
        for key in (
            "sample",
            "silent",
            "useful",
            "missed",
            "false_alarm",
            "minutes",
            "interruption_minutes",
        ):
            reduced[key] -= omit[key]
        groups[index] = reduced
    if any(not r["sample"] or r["total"] == r["silent"] for r in groups):
        return None
    rates = [Fraction(r["useful"], r["total"]) for r in groups]
    if rates.count(max(rates)) != 1 or rates.count(min(rates)) != 1:
        return None
    src, dst = rates.index(min(rates)), rates.index(max(rates))
    a, b = groups[src], groups[dst]
    if weights[src] < 10:
        return None
    for k, base in (
        ("missed", "sample"),
        ("false_alarm", "notified"),
        ("minutes", "total"),
        ("interruption_minutes", "total"),
    ):
        if a[k] * b[base] < b[k] * a[base]:
            return None
    return src, dst


def inspect(s, p):
    rows, skipped, claims = _cohort(s, p)
    _, end, due = _period(p)
    pending = []
    receipts = Counter(r["receipt"] for r in s.get(CHECK))
    for row in rows:
        check = s.last(CHECK, str(row["entry"]))
        verified = (
            check
            and check["basis"] == row["basis"]
            and check["plan"] == p["id"]
            and check["id"] > row["result"]
            and due <= stamp(check["at"]) <= s.now
            and receipts[check["receipt"]] == 1
            and check["receipt"] not in claims
            and check["receipt"] == locator(check["proof"])
            and check["seal"]
            == digest([p["id"], row["basis"], check["verdict"], check["receipt"], check["previous"]])
        )
        verdict = check["verdict"] if verified else "unknown"
        if row["required"] and verdict == "unknown":
            pending.append(row["entry"])
        row.update(
            effective=verdict == "effective",
            useful=verdict == "effective" and row["autonomous"],
            missed=verdict == "missed",
            false_alarm=verdict == "irrelevant",
        )
    counts = {k: _counts([r for r in rows if r["lane"] == k]) for k in LANES}
    allocation = _weights(s)
    weights = allocation["values"]
    proposal = weights.copy()
    phase = "insufficient"
    if s.now < end:
        phase = "collecting"
    elif s.now < due:
        phase = "tracking"
    elif allocation["id"] != p["weights"]:
        phase = "superseded"
    elif pending or skipped:
        phase = "incomplete"
    elif min(c["total"] for c in counts.values()) >= 3 and all(
        c["sample"] and c["silent"] < c["total"] for c in counts.values()
    ):
        phase = "hold"
        direction = _direction(counts, weights)
        if direction and all(_direction(counts, weights, row) == direction for row in rows):
            src, dst = direction
            proposal[src] -= 5
            proposal[dst] += 5
            phase = "owner_review"
    return dict(
        phase=phase,
        registered=len(rows) + len(skipped),
        lanes=counts,
        pending=pending,
        unverified=skipped,
        audit=[r["entry"] for r in rows if r["sample"]],
        due=due.isoformat(),
        suggestion=proposal,
        applied=False,
        field_evidence=False,
    )


def report(s, d):
    fields(d, "key")
    if d["op"] == PLAN:
        return _register(s, d)
    p = s.last(PLAN, d["key"])
    require(p and p["id"] == integer(d.get("expected"), 1), BAD)
    if d["op"] == CHECK:
        rows, _, claims = _cohort(s, p)
        return _check(s, d, p, rows, claims)
    require(set(d) == {"op", "key", "expected"}, BAD)
    return inspect(s, p)
