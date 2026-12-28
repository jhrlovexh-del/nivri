"""Compare only preregistered, matched project histories. No work is started here."""

from collections import Counter
from statistics import median

from . import opportunity_review as effort
from .receipt_chain import ordered, stamp
from .store import digest, fields, integer, require
from .team import member

PLAN = "outcome_plan"
ARMS = ("baseline", "candidate")
COSTS = (
    "elapsed_seconds",
    "human_seconds",
    "paid_cents",
    "wait_seconds",
    "rework_seconds",
    "maintenance_seconds",
    "covered_seconds",
    "member_seconds",
)
METRICS = ("quality", "severe", *COSTS)
BAD = "请核对事前名单、材料、执行顺序、预算和原始回执。"


def register(s, d):
    controls = {
        "family",
        "difficulty",
        "minutes",
        "cap_cents",
        "currency",
        "floor",
        "test",
        "stop",
        "owner",
        "reviewer",
        "cheapest",
        "cases",
        "observe_seconds",
        *ARMS,
    }
    require(set(d) == controls | {"op", "key"} and not s.last(PLAN, d["key"]), BAD)
    for name in ("family", "difficulty", "test", "stop", *ARMS):
        effort.label(d[name])
    require(effort.label(d["baseline"]) != effort.label(d["candidate"]), BAD)
    require(d["owner"] != d["reviewer"], BAD)
    seats = [member(s, d[k])["id"] for k in ("owner", "reviewer")]
    integer(d["minutes"], 1, 60 * 24 * 365)
    integer(d["observe_seconds"], 0, 86400 * 365)
    alternative = d["cheapest"]
    require(type(alternative) is dict and "method" in alternative, BAD)
    effort.cheapest(
        dict(d, method=d["candidate"], choices=[alternative]),
        dict(minutes=d["minutes"], alternative=alternative["method"]),
    )
    require(alternative["cents"] <= integer(d["cap_cents"]), BAD)
    cases = d["cases"]
    require(type(cases) is list and 1 <= len(cases) <= 40, BAD)
    projects = {
        effort.label(c[a]) for old in s.get(PLAN) for c in old["controls"]["cases"] for a in ARMS
    }
    sources = set()
    for case in cases:
        require(type(case) is dict and set(case) == {"material", *ARMS}, BAD)
        material = effort.label(case["material"])
        require(material not in sources, BAD)
        sources.add(material)
        for arm in ARMS:
            key = effort.label(case[arm])
            require(key not in projects and not s.last("project", case[arm]), BAD)
            projects.add(key)
    data = {k: d[k] for k in controls}
    return s.put(PLAN, d["key"], controls=data, seats=seats, basis=digest([data, seats]))


def _context(s, plan, origin, end, case):
    spec = plan["controls"]
    ordered(plan, origin)
    require(origin["goal"] == case["material"] and origin["owner"] == spec["owner"], BAD)
    current = {r["number"]: r["id"] for r in s.get("member") if r["id"] <= end["id"]}
    require([current.get(spec[k]) for k in ("owner", "reviewer")] == plan["seats"], BAD)


def _pending(s, history, spec, row):
    """An unfinished project stays in the population. Do not infer a grade from age."""
    start, last = history[0], history[-1]
    review = s.last("review", last["key"])
    deadline = spec["minutes"] * 60
    if review and review["round"] == last["id"] and review["result"] == "fail":
        ordered(last, review)
        require(
            last["stage"] == 5
            and review["role"] == spec["reviewer"]
            and review["version"] == last["version"]
            and review["role"] not in (last["owner"], *last["contributors"]),
            BAD,
        )
        effort.independent(s, s.last(effort.PLAN, last["key"]), review["role"], before=review["id"])
        grade = effort.assessment(review["assessment"]) if "assessment" in review else {}
        row.update(grade, status="failed", end=review, elapsed_seconds=effort.elapsed(start, review))
    elif (s.now - stamp(start["at"])).total_seconds() > deadline:
        row.update(status="timeout", elapsed_seconds=deadline, censored=True)
    else:
        row.update(status="pending")


def _read(s, plan, case, arm, ledger):
    spec = plan["controls"]
    key = case[arm]
    history = list(s.get("project", key))
    row = dict.fromkeys(METRICS)
    row.update(status="missing", start=None, end=None, refs=[], censored=False)
    if not history:
        return row
    start = history[0]
    row["start"] = start
    if len(history) < 2 or not s.last(effort.PLAN, key):
        row.update(status="unregistered")
        return row
    proposal = history[1]
    data = effort.report(
        s, dict(key=key, op="opportunity_review", expected=history[-1]["id"], ledger=ledger)
    )
    require(
        data["status"] in ("accepted", "pending")
        and data["method"] == spec[arm]
        and all(data[k] == spec[k] for k in ("floor", "currency"))
        and all(proposal[k] == spec[k] for k in ("test", "stop", "minutes")),
        BAD,
    )
    if data["method"] != spec["cheapest"]["method"]:
        require(data["cheapest"] == spec["cheapest"], BAD)
    if data["status"] == "pending":
        _pending(s, history, spec, row)
        _context(s, plan, start, row["end"] or history[-1], case)
        return row
    require(data["reviewer"] == spec["reviewer"], BAD)
    end = s.by_id("project", data["delivery"])
    _context(s, plan, start, end, case)
    costs = data["costs"]
    row.update(end=end, elapsed_seconds=data["elapsed_seconds"], status="qualified")
    row.update({k: costs[k] for k in COSTS if k in costs})
    row["refs"] = [costs[k] for k in ("log_ref", "bill_ref") if k in costs]
    if data["assessment"]:
        row.update(data["assessment"])
    if row["elapsed_seconds"] > spec["minutes"] * 60:
        row["status"] = "timeout"
    elif row["paid_cents"] is not None and row["paid_cents"] > spec["cap_cents"]:
        row["status"] = "over_budget"
    elif data["qualified"] is not True:
        row["status"] = "ungraded" if data["qualified"] is None else "failed"
    horizon = spec["observe_seconds"]
    if ledger and ledger["maintenance"]:
        require(all(span[1] <= row["elapsed_seconds"] + horizon for span in ledger["maintenance"]), BAD)
    if (s.now - stamp(end["at"])).total_seconds() < horizon:
        row["maintenance_seconds"] = None
    return row


def _distribution(values):
    known = sorted(x for x in values if x is not None)
    result = dict(observed=len(known), missing=len(values) - len(known))
    if not known:
        return result
    return dict(
        result,
        minimum=known[0],
        median=median(known),
        p90=known[(9 * len(known) - 1) // 10],
        maximum=known[-1],
    )


def _summary(rows):
    counts = Counter(r["status"] for r in rows)
    observed = sum(r["severe"] for r in rows if r["severe"] is not None)
    return dict(
        completion=[counts["qualified"], len(rows)],
        counts=dict(counts),
        severe=observed if all(r["severe"] is not None for r in rows) else None,
        observed_severe=observed,
        metrics={
            k: _distribution(
                [r[k] if not (r["censored"] and k == "elapsed_seconds") else None for r in rows]
            )
            for k in METRICS
        },
    )


def _pair(a, b, expected):
    first, second = (a, b) if expected == "baseline" else (b, a)
    valid = bool(
        first["end"]
        and second["start"]
        and first["end"]["id"] < second["start"]["id"]
        and stamp(first["end"]["at"]) <= stamp(second["start"]["at"])
    )

    def show(row):
        return dict(
            status=row["status"],
            start=row["start"] and row["start"]["id"],
            end=row["end"] and row["end"]["id"],
            censored=row["censored"],
            **{k: row[k] for k in METRICS},
        )

    return dict(
        first=expected,
        order_verified=valid,
        baseline=show(a),
        candidate=show(b),
        delta={
            k: b[k] - a[k]
            if valid
            and a[k] is not None
            and b[k] is not None
            and not (k == "elapsed_seconds" and (a["censored"] or b["censored"]))
            else None
            for k in METRICS
        },
    )


def _decision(pairs):
    for pair in pairs:
        delta = pair["delta"]
        b = pair["candidate"]
        if (
            (b["severe"] or 0) > 0
            or b["status"] in ("failed", "timeout", "over_budget")
            or (delta["quality"] or 0) < 0
        ):
            return "retain"
    if len(pairs) % 2 or any(
        not p["order_verified"]
        or any(p[k]["status"] != "qualified" for k in ARMS)
        or None in p["delta"].values()
        for p in pairs
    ):
        return "insufficient"
    # Only flag fully observed non-dominated improvements for a human to inspect.
    if any(p["delta"][k] > 0 for p in pairs for k in COSTS):
        return "retain"
    if any(p["delta"][k] < 0 for p in pairs for k in COSTS) or any(
        p["delta"]["quality"] > 0 for p in pairs
    ):
        return "owner_review"
    return "retain"


def report(s, d):
    fields(d, "key")
    if d["op"] == PLAN:
        return register(s, d)
    require(set(d) - {"ledgers"} == {"op", "key", "expected"}, BAD)
    plans = list(s.get(PLAN, d["key"]))
    require(len(plans) == 1 and integer(d["expected"], 1) == plans[0]["id"], BAD)
    plan = plans[0]
    spec = plan["controls"]
    require(plan["basis"] == digest([spec, plan["seats"]]), BAD)
    ledgers = d.get("ledgers", {})
    require(
        type(ledgers) is dict and set(ledgers) <= {case[a] for case in spec["cases"] for a in ARMS}, BAD
    )
    results = {a: [] for a in ARMS}
    refs = set()
    pairs = []
    for index, case in enumerate(spec["cases"]):
        for arm in ARMS:
            try:
                row = _read(s, plan, case, arm, ledgers.get(case[arm]))
            except (TypeError, KeyError, ValueError, AttributeError, IndexError, ArithmeticError):
                row = dict(
                    dict.fromkeys(METRICS),
                    status="mismatch",
                    start=None,
                    end=None,
                    refs=[],
                    censored=False,
                )
            require(not refs.intersection(row["refs"]), "不同任务不能共用同一工时行或账单行")
            refs.update(row["refs"])
            results[arm].append(row)
        pairs.append(_pair(results["baseline"][-1], results["candidate"][-1], ARMS[index % 2]))
    return dict(
        registered=len(pairs),
        scope="registered_only",
        baseline=_summary(results["baseline"]),
        candidate=_summary(results["candidate"]),
        pairs=pairs,
        differences={k: _distribution([p["delta"][k] for p in pairs]) for k in METRICS},
        decision=_decision(pairs),
        adopted=False,
        field_evidence=False,
        net_savings=None,
    )
