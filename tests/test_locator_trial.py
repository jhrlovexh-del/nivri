"""Keep candidate selection, holdout verification and production behavior separate."""

import pytest

from nivri.evidence import locator
from nivri.locator_trial import evaluate, example, freeze
from nivri.store import digest


def test_scope_and_rollback():
    learn, unseen = example()
    plan = freeze(learn)
    assert plan["method"] == "width" and plan["misses"] > 0
    report = evaluate(learn, unseen, plan)
    assert report["decision"] == "review" and not report["adopted"]
    assert report["rollback"] and report["baseline_errors"] > report["candidate_errors"] == 0
    assert report["domains"] == ["cost", "growth"]
    assert "receipt" not in str(report)
    for record in (*learn, *unseen):
        assert (locator(record["left"]) == locator(record["right"])) == record["same"]


def test_holdout_cannot_choose_a_better_method_or_suppress_a_regression():
    learn, unseen = example()
    plan = freeze(learn)
    extra = dict(domain="growth", left="marker-a", right="marker-ａ", same=False)
    report = evaluate(learn, [*unseen, extra], plan)
    assert report["decision"] == "stop" and report["regressions"] == [digest(extra)]
    assert not report["adopted"] and plan == freeze(learn)
    with pytest.raises(ValueError):
        evaluate(learn, unseen, dict(plan, method="nfkc"))
    with pytest.raises(ValueError):
        evaluate(learn[:-1], unseen, plan)


def test_cost_and_evidence_constraints():
    learn, unseen = example()
    for bad in [learn, [], [dict(unseen[0], same=1)], [dict(unseen[0], left="")], unseen[:1]]:
        with pytest.raises(ValueError):
            evaluate(learn, bad, freeze(learn))
    repeated = dict(unseen[0], left=unseen[0]["right"], right=unseen[0]["left"])
    with pytest.raises(ValueError):
        evaluate(learn, [*unseen, repeated], freeze(learn))
    expensive = freeze(learn, max_passes=0)
    assert expensive["method"] == "exact" and evaluate(learn, unseen, expensive)["decision"] == "stop"
    assert freeze([x for x in learn if x["left"] == x["right"] or not x["same"]])["method"] == "exact"
