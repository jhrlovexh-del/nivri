"""Compare only preregistered, matched project histories. No work is started here."""

from collections import Counter
from statistics import median

from . import net_benefit
from . import opportunity_review as effort
from .receipt_chain import ordered, stamp
from .store import clean, digest, fields, integer, require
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


def arm_order(index):
    return ARMS if index % 2 == 0 else ARMS[::-1]


def project_keys(s):
    keys = {}
    for (key,) in s.conn.execute("select distinct ref from entries where kind='project'"):
        keys.setdefault(effort.identity(key), set()).add(key)
    return keys


def prepare_registration(s, d):
    """Validate the entire ordered batch without reserving a single project."""
    fields(d, "key")
    require(len(d["key"]) <= 100, "批次编号最多 100 个字符。")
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
    if "valuation" in d:
        net_benefit.rate(d["valuation"])
        controls.add("valuation")
    require(set(d) == controls | {"op", "key"} and d["op"] == PLAN, BAD)
    require(not s.last(PLAN, d["key"]), "批次编号已登记，请核对现有批次。")
    labels = {
        "family": "任务类型",
        "difficulty": "难度",
        "test": "验收方法",
        "stop": "停止条件",
        "baseline": "通常方法",
        "candidate": "候选方法",
    }
    names = {key: effort.label(d[key], title) for key, title in labels.items()}
    require(names["baseline"] != names["candidate"], "通常方法和候选方法要能区分。")
    require(d["owner"] != d["reviewer"], "负责人和独立复核人必须不同。")
    seats = [member(s, d[k])["id"] for k in ("owner", "reviewer")]
    effort.quantity(d["minutes"], "每项限时（分钟）", 1, 60 * 24 * 365)
    effort.quantity(d["observe_seconds"], "签收后观察期（秒）", 0, 86400 * 365)
    alternative = d["cheapest"]
    require(type(alternative) is dict and "method" in alternative, BAD)
    effort.cheapest(
        dict(d, method=d["candidate"], choices=[alternative]),
        dict(minutes=d["minutes"], alternative=alternative["method"]),
    )
    require(
        alternative["cents"] <= effort.quantity(d["cap_cents"], "费用上限（分）"),
        "最低可行替代的预计费用不能超过每项费用上限。",
    )
    require(
        d["baseline"] == alternative["method"]
        or names["baseline"] != effort.label(alternative["method"]),
        "通常方法如与最低可行替代相同，请使用完全一致的写法。",
    )
    cases = d["cases"]
    require(type(cases) is list and 1 <= len(cases) <= 40, BAD)
    projects = {
        effort.label(c[a]) for old in s.get(PLAN) for c in old["controls"]["cases"] for a in ARMS
    }
    projects.update(project_keys(s))
    sources = set()
    for index, case in enumerate(cases, 1):
        require(type(case) is dict and set(case) == {"material", *ARMS}, BAD)
        material = effort.label(case["material"], f"第 {index} 对的材料代号")
        require(material not in sources, f"第 {index} 对的材料与前面重复。")
        sources.add(material)
        for arm in ARMS:
            key = effort.label(case[arm], f"第 {index} 对的项目编号")
            require(key not in projects, f"第 {index} 对的项目编号重复、已建项或已登记。")
            projects.add(key)
    data = {k: d[k] for k in controls}
    snapshot = dict(controls=data, seats=seats, basis=digest([data, seats]))
    clean([PLAN, d["key"], snapshot])
    return snapshot


def register(s, d):
    return s.put(PLAN, d["key"], **prepare_registration(s, d))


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


def _empty(status):
    return dict(
        dict.fromkeys(METRICS),
        status=status,
        start=None,
        end=None,
        refs=[],
        censored=False,
        observed_severe=0,
        failed_reviews=0,
        ungraded_reviews=0,
        cost_source="missing",
    )


def _review_history(s, history, spec, row):
    """Report occurrences across rounds separately from the final accepted grade."""
    probes = {p["id"]: p for p in history if p["stage"] == 5}
    for review in s.get("review", history[0]["key"]):
        probe = probes.get(review["round"])
        require(
            probe
            and review["role"] == spec["reviewer"]
            and review["owner"] == probe["owner"]
            and review["result"] in ("pass", "fail", "unknown")
            and review["version"] == probe["version"]
            and review["role"] not in (probe["owner"], *probe["contributors"]),
            BAD,
        )
        fields(review, "claim counterexample proof")
        ordered(probe, review)
        require(stamp(review["at"]) <= s.now, BAD)
        row["failed_reviews"] += int(review["result"] == "fail")
        if "assessment" in review:
            row["observed_severe"] += effort.assessment(review["assessment"])["severe"]
        else:
            row["ungraded_reviews"] += 1


def _costs(s, spec, ledger, start, data, row):
    # An invalid owner log cannot erase a verified grade or timeout.
    try:
        costs = effort.costs(s, ledger, start, data)
    except ValueError:
        row["cost_source"] = "invalid"
        if type(ledger) is not dict or "payment" not in ledger:
            return
        try:
            costs = effort.costs(s, dict(ledger, payment=None), start, data)
        except ValueError:
            return
    else:
        row["cost_source"] = costs["source"]
    row.update({k: costs[k] for k in COSTS if k in costs})
    row["refs"] = [costs[k] for k in ("log_ref", "bill_ref") if k in costs]
    horizon = spec["observe_seconds"]
    when = row["elapsed_seconds"]
    if (
        ledger
        and ledger["maintenance"]
        and not all(when <= a < b <= when + horizon for a, b in ledger["maintenance"])
    ):
        row.update(maintenance_seconds=None, cost_source="invalid")
    if (s.now - stamp(row["end"]["at"])).total_seconds() < horizon:
        row["maintenance_seconds"] = None


def check_alternative(spec, method, chosen):
    """A project's eligible alternative must not contradict the registered minimum."""
    minimum = spec["cheapest"]
    if method != minimum["method"]:
        require(chosen == minimum, "本项目的最低可行替代与批次登记不一致。")
        return
    require(chosen["cents"] <= spec["cap_cents"], "备选的费用不能超过登记上限。")
    require(
        (chosen["cents"], chosen["minutes"]) >= (minimum["cents"], minimum["minutes"]),
        "备选比已登记的最低可行替代更便宜或同价更快，请核对原批次。",
    )


def _read(s, plan, case, arm, ledger):
    spec = plan["controls"]
    key = case[arm]
    history = list(s.get("project", key))
    row = _empty("missing")
    if not history:
        return row
    start = history[0]
    row["start"] = start
    if len(history) < 2 or not s.last(effort.PLAN, key):
        row.update(status="unregistered")
        return row
    proposal = history[1]
    data = effort.report(s, dict(key=key, op="opportunity_review", expected=history[-1]["id"]))
    _review_history(s, history, spec, row)
    require(
        data["status"] in ("accepted", "pending")
        and data["method"] == spec[arm]
        and all(data[k] == spec[k] for k in ("floor", "currency"))
        and all(proposal[k] == spec[k] for k in ("test", "stop", "minutes")),
        BAD,
    )
    check_alternative(spec, data["method"], data["cheapest"])
    if data["status"] == "pending":
        _pending(s, history, spec, row)
        _context(s, plan, start, row["end"] or history[-1], case)
        return row
    require(data["reviewer"] == spec["reviewer"], BAD)
    end = s.by_id("project", data["delivery"])
    _context(s, plan, start, end, case)
    row.update(end=end, elapsed_seconds=data["elapsed_seconds"], status="qualified")
    if data["assessment"]:
        row.update(data["assessment"])
    _costs(s, spec, ledger, start, data, row)
    if row["elapsed_seconds"] > spec["minutes"] * 60:
        row["status"] = "timeout"
    elif row["paid_cents"] is not None and row["paid_cents"] > spec["cap_cents"]:
        row["status"] = "over_budget"
    elif data["qualified"] is not True:
        row["status"] = "ungraded" if data["qualified"] is None else "failed"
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
    observed = sum(r["observed_severe"] for r in rows)
    return dict(
        completion=[counts["qualified"], len(rows)],
        counts=dict(counts),
        severe=observed
        if all(r["severe"] is not None and not r["ungraded_reviews"] for r in rows)
        else None,
        observed_severe=observed,
        failed_reviews=sum(r["failed_reviews"] for r in rows),
        ungraded_reviews=sum(r["ungraded_reviews"] for r in rows),
        metrics={
            k: _distribution(
                [r[k] if not (r["censored"] and k == "elapsed_seconds") else None for r in rows]
            )
            for k in METRICS
        },
    )


def _before(end, start):
    return bool(end and start and end["id"] < start["id"] and stamp(end["at"]) <= stamp(start["at"]))


def _pair(a, b, expected, previous):
    first, second = (a, b) if expected == "baseline" else (b, a)
    valid = _before(first["end"], second["start"]) and (
        previous is None or _before(previous["end"], first["start"])
    )

    def show(row):
        return dict(
            status=row["status"],
            start=row["start"] and row["start"]["id"],
            end=row["end"] and row["end"]["id"],
            censored=row["censored"],
            observed_severe=row["observed_severe"],
            failed_reviews=row["failed_reviews"],
            ungraded_reviews=row["ungraded_reviews"],
            cost_source=row["cost_source"],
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
            b["observed_severe"] > 0
            or b["failed_reviews"] > pair["baseline"]["failed_reviews"]
            or b["status"] in ("failed", "timeout", "over_budget")
            or (delta["quality"] or 0) < 0
        ):
            return "retain"
    if len(pairs) % 2 or any(
        not p["order_verified"]
        or any(p[k]["status"] != "qualified" or p[k]["ungraded_reviews"] for k in ARMS)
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


def checked_plan(s, key, expected):
    plans = list(s.get(PLAN, key))
    require(len(plans) == 1 and integer(expected, 1) == plans[0]["id"], BAD)
    plan = plans[0]
    require(plan["basis"] == digest([plan["controls"], plan["seats"]]), BAD)
    return plan


def report(s, d):
    fields(d, "key")
    if d["op"] == PLAN:
        return register(s, d)
    require("expected" in d, BAD)
    plan = checked_plan(s, d["key"], d["expected"])
    spec = plan["controls"]
    if d["op"] == net_benefit.RECEIPT:
        return net_benefit.record(s, plan, d)
    settled = "valuation" in spec
    require(set(d) - (set() if settled else {"ledgers"}) == {"op", "key", "expected"}, BAD)
    receipts = []
    ledgers = d.get("ledgers", {})
    require(
        type(ledgers) is dict and set(ledgers) <= {case[a] for case in spec["cases"] for a in ARMS}, BAD
    )
    results = {a: [] for a in ARMS}
    refs = set()
    pairs = []
    previous = None
    for index, case in enumerate(spec["cases"]):
        for arm in ARMS:
            ledger = ledgers.get(case[arm])
            if settled:
                receipt = net_benefit.replay(s, plan, case[arm])
                receipts.append(receipt)
                ledger = receipt.get("ledger")
            try:
                row = _read(s, plan, case, arm, ledger)
            except (TypeError, KeyError, ValueError, AttributeError, IndexError, ArithmeticError):
                row = _empty("mismatch")
            require(not refs.intersection(row["refs"]), "不同任务不能共用同一工时行或账单行")
            refs.update(row["refs"])
            results[arm].append(row)
        first, last = arm_order(index)
        pairs.append(_pair(results["baseline"][-1], results["candidate"][-1], first, previous))
        previous = results[last][-1]
    result = dict(
        registered=len(pairs),
        order_verified=all(p["order_verified"] for p in pairs),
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
    if settled:
        net_benefit.assess(s, plan, receipts, result)
    return result
