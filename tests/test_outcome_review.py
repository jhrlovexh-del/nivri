"""All preregistered pairs remain visible even if the fastest arm is wrong."""

from datetime import timedelta

import pytest
from test_opportunity_review import START, advance, evaluate, open_case, sign

from nivri.connect import agent
from nivri.service import execute
from nivri.store import database, encode
from nivri.team import setup


def preregister(s, count=2, **changes):
    setup(s, ["A", "B", "C", "D"])
    cases = [dict(material=f"独立案例{i}", baseline=f"a{i}", candidate=f"b{i}") for i in range(count)]
    return dict(
        dict(
            op="outcome_plan",
            key="compare",
            owner=1,
            reviewer=3,
            family="计算",
            difficulty="常规",
            minutes=60,
            cap_cents=200,
            currency="CNY",
            floor=90,
            test="原题复算",
            stop="超时",
            baseline="常规",
            candidate="团队",
            observe_seconds=0,
            cheapest=dict(method="手算", feasible=True, quality=91, minutes=30, cents=100),
            cases=cases,
        ),
        **changes,
    )


def run(s, key, *, paid=12, fail=False, **options):
    baseline = key.startswith("a")
    method = options.pop("method", "常规" if baseline else "团队")
    goal = options.pop("goal", "独立案例" + key[1:])
    displaced = options.pop("displaced", "补实验报告")
    execute(s, open_case(s, key, method=method, goal=goal, displaced=displaced))
    if fail:
        for i in (2, 3, 4, 5):
            advance(s, key, i)
        s.now += timedelta(seconds=100)
        evaluate(s, key, dict(quality=50, severe=2), result="fail")
        return None
    seconds = options.pop("seconds", 1000 if baseline else 800)
    delivery = sign(s, key, seconds=seconds, **options)
    return dict(
        delivery=delivery,
        source="工时" + key,
        member=[[1, 0, 50]],
        human=[[0, 100]],
        wait=[[120, 180]],
        rework=[],
        maintenance=[],
        payment=None if paid is None else dict(bill="票据" + key, currency="CNY", cents=paid),
    )


def report(s, plan, logs):
    return execute(s, dict(op="outcome_review", key="compare", expected=plan["id"], ledgers=logs))


def test_faster_with_one_severe_error_must_retain_the_baseline():
    with database(now=START) as s:
        plan = execute(s, preregister(s))
        logs = {key: run(s, key, severe=int(key == "b0")) for key in ("a0", "b0", "b1", "a1")}
        writes = s.conn.total_changes
        r = report(s, plan, logs)
        assert r["decision"] == "retain" and not r["adopted"] and not r["field_evidence"]
        assert r["registered"] == 2 and r["candidate"]["completion"] == [1, 2]
        assert r["baseline"]["completion"] == [2, 2] and r["candidate"]["severe"] == 1
        assert r["pairs"][0]["delta"]["elapsed_seconds"] == -200
        assert r["pairs"][0]["delta"]["severe"] == 1 and r["pairs"][0]["delta"]["quality"] == 0
        assert r["pairs"][1]["first"] == "candidate"
        assert s.conn.total_changes == writes
        assert "票据" not in encode(r) and "独立案例" not in encode(r)


def test_balanced_fully_observed_pairs_only_reach_human_review():
    with database(now=START) as s:
        plan = execute(s, preregister(s))
        logs = {k: run(s, k) for k in ("a0", "b0", "b1", "a1")}
        r = report(s, plan, logs)
        assert r["decision"] == "owner_review" and not r["adopted"] and r["net_savings"] is None
        assert r["scope"] == "registered_only" and all(p["order_verified"] for p in r["pairs"])
        assert r["baseline"]["metrics"]["elapsed_seconds"]["p90"] == 1000
        assert r["differences"]["elapsed_seconds"] == dict(
            observed=2, missing=0, minimum=-200, median=-200, p90=-200, maximum=-200
        )
        assert r["candidate"]["metrics"]["maintenance_seconds"]["median"] == 0
        missing = report(s, plan, dict(logs, b1=dict(logs["b1"], payment=None)))
        assert (
            missing["decision"] == "insufficient"
            and missing["differences"]["paid_cents"]["missing"] == 1
        )
        assert missing["pairs"][1]["delta"]["paid_cents"] is None
        assert report(s, plan, {})["decision"] == "insufficient"
        for changed in [
            dict(logs, b1=dict(logs["b1"], source=logs["a0"]["source"])),
            dict(logs, b0=dict(logs["b0"], payment=logs["b1"]["payment"])),
            dict(logs, extra=logs["a0"]),
        ]:
            with pytest.raises(ValueError):
                report(s, plan, changed)


@pytest.mark.parametrize(
    "change,decision",
    [
        (dict(quality=92), "retain"),
        (dict(paid=201), "retain"),
        (dict(paid=13), "retain"),
        (dict(assessed=False), "insufficient"),
        (dict(reviewer=4), "insufficient"),
        (dict(goal="换材料"), "insufficient"),
        (dict(method="换方法"), "insufficient"),
        (dict(seconds=3601), "retain"),
    ],
)
def test_noncomparable_or_regressed_candidate_never_advances(change, decision):
    with database(now=START) as s:
        plan = execute(s, preregister(s))
        logs = {k: run(s, k, **(change if k == "b1" else {})) for k in ("a0", "b0", "b1", "a1")}
        r = report(s, plan, logs)
        assert r["decision"] == decision and not r["adopted"]
        assert r["registered"] == len(r["pairs"]) == 2


def test_failures_elapsed_timeouts_and_absences_remain_visible():
    with database(now=START) as s:
        plan = execute(s, preregister(s, count=4))
        logs = {"a0": run(s, "a0")}
        run(s, "b0", fail=True)
        execute(s, open_case(s, "b1", method="团队", goal="独立案例1"))
        s.now += timedelta(minutes=61)
        logs["a1"] = run(s, "a1")
        r = report(s, plan, logs)
        assert r["registered"] == 4 and r["candidate"]["completion"] == [0, 4]
        assert r["candidate"]["counts"] == dict(failed=1, timeout=1, missing=2)
        assert r["candidate"]["observed_severe"] == 2 and r["candidate"]["severe"] is None
        assert r["pairs"][1]["candidate"]["censored"]
        assert r["candidate"]["metrics"]["elapsed_seconds"]["observed"] == 1
        assert r["decision"] == "retain" and r["baseline"]["completion"] == [2, 4]


def test_predeclared_order_must_match_observed_execution_and_maintenance_window():
    with database(now=START) as s:
        plan = execute(s, preregister(s, observe_seconds=90))
        logs = {k: run(s, k) for k in ("a0", "b0", "a1", "b1")}
        r = report(s, plan, logs)
        assert not r["pairs"][1]["order_verified"] and r["decision"] == "insufficient"
        assert r["pairs"][1]["delta"]["elapsed_seconds"] is None
        assert r["candidate"]["metrics"]["maintenance_seconds"]["missing"] == 1
        s.now += timedelta(seconds=90)
        final = report(s, plan, logs)
        assert final["candidate"]["metrics"]["maintenance_seconds"]["missing"] == 0
        assert final["decision"] == "insufficient"


def test_one_observed_pair_cannot_balance_the_order():
    with database(now=START) as s:
        plan = execute(s, preregister(s, count=1))
        r = report(s, plan, {k: run(s, k) for k in ("a0", "b0")})
        assert r["decision"] == "insufficient" and r["registered"] == 1


def test_preregistration_before_creation_and_no_borrowing_projects_or_reviewers():
    with database(now=START) as s:
        draft = preregister(s)
        cases = draft["cases"]
        for bad in (
            dict(reviewer=True),
            dict(reviewer=1),
            dict(baseline="团 队"),
            dict(minutes=0),
            dict(cases=[cases[0], dict(cases[1], material="独 立案例0")]),
            dict(cases=[cases[0], dict(cases[1], candidate="a0")]),
            dict(cap_cents=90),
        ):
            with pytest.raises(ValueError):
                execute(s, dict(draft, **bad))
        with pytest.raises(ValueError):
            agent(s, 1, draft)
        plan = execute(s, draft)
        for bad in (draft, dict(draft, key="另一次")):
            with pytest.raises(ValueError):
                execute(s, bad)
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="outcome_review", key="compare", expected=plan["id"]))
        with pytest.raises(ValueError):
            report(s, dict(id=True), {})
    with database(now=START) as s:
        draft = preregister(s)
        run(s, "a0")
        with pytest.raises(ValueError):
            execute(s, draft)


@pytest.mark.parametrize("order", [("b1", "a1", "a0", "b0"), ("a0", "b1", "b0", "a1")])
def test_matching_only_the_inner_order_does_not_balance_an_interleaved_batch(order):
    with database(now=START) as s:
        plan = execute(s, preregister(s))
        logs = {k: run(s, k) for k in order}
        result = report(s, plan, logs)
        assert result["decision"] == "insufficient" and not result["pairs"][1]["order_verified"]


def test_maintenance_must_be_after_acceptance_and_within_the_frozen_window():
    with database(now=START) as s:
        plan = execute(s, preregister(s, observe_seconds=100))
        logs = {k: run(s, k, seconds=800) for k in ("a0", "b0", "b1", "a1")}
        s.now += timedelta(seconds=400)
        for window in ([[0, 800]], [[799, 801]], [[800, 901]]):
            result = report(s, plan, dict(logs, a0=dict(logs["a0"], maintenance=window)))
            assert (
                result["decision"] == "insufficient"
                and result["pairs"][0]["baseline"]["maintenance_seconds"] is None
            )
        valid = report(s, plan, dict(logs, a0=dict(logs["a0"], maintenance=[[800, 900]])))
        assert valid["pairs"][0]["delta"]["maintenance_seconds"] == -100


@pytest.mark.parametrize(
    "change,expected", [(dict(severe=1), "failed"), (dict(seconds=3601), "timeout")]
)
def test_an_invalid_bill_never_hides_quality_or_a_deadline(change, expected):
    with database(now=START) as s:
        plan = execute(s, preregister(s))
        logs = {k: run(s, k, **(change if k == "b0" else {})) for k in ("a0", "b0", "b1", "a1")}
        logs["b0"]["payment"]["bill"] = "暂无凭据"
        r = report(s, plan, logs)
        assert r["decision"] == "retain" and r["pairs"][0]["candidate"]["status"] == expected
        assert r["candidate"]["observed_severe"] == change.get("severe", 0)
        assert r["pairs"][0]["candidate"]["paid_cents"] is None


def test_rework_keeps_prior_failed_review_even_after_a_clean_sign_off():
    with database(now=START) as s:
        plan = execute(s, preregister(s))
        logs = {"a0": run(s, "a0")}
        run(s, "b0", fail=True)
        advance(s, "b0", 4)
        pending = report(s, plan, logs)
        assert pending["candidate"]["observed_severe"] == 2
        s.now += timedelta(seconds=700)
        advance(s, "b0", 5)
        evaluate(s, "b0", dict(quality=93, severe=0))
        approved = advance(s, "b0", 6)
        logs["b0"] = dict(
            logs["a0"],
            delivery=approved["id"],
            source="工时b0",
            payment=dict(logs["a0"]["payment"], bill="票据b0"),
        )
        logs.update({k: run(s, k) for k in ("b1", "a1")})
        r = report(s, plan, logs)
        assert r["decision"] == "retain"
        assert r["candidate"]["completion"] == [2, 2]
        assert r["candidate"]["observed_severe"] == 2 and r["candidate"]["failed_reviews"] == 1
        assert r["pairs"][0]["candidate"]["severe"] == 0
