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


def test_doi_trial_cannot_relabel_familiar_work_as_transfer():
    train = [dict(domain="paper", left="doi:10.1234/Ab", right="https://doi.org/10.1234/Ab", same=True)]
    unseen = [
        dict(domain="software", left="10.4567/Z", right="https://doi.org/10.4567/Z", same=True),
        dict(domain="images", left="10.9876/data.01", right="10.9876/data.1", same=False),
    ]
    plan = freeze(train)
    assert plan["method"] == "doi" and plan["remaining"] == 0
    assert freeze(train, max_passes=0)["method"] == "exact"
    assert evaluate(train, unseen, plan)["decision"] == "review"
    alias = dict(domain="other", left="10.1234/ab", right="doi:10.1234/ab", same=True)
    with pytest.raises(ValueError, match="DOI"):
        evaluate(train, [*unseen, alias], plan)
    with pytest.raises(ValueError, match="DOI"):
        evaluate(train, [*unseen, dict(unseen[0], left="doi:10.4567/Z")], plan)
    miss = dict(domain="maps", left="10.8901/maps", right="https://doi.org/10.8901/MAPS", same=True)
    report = evaluate(train, [*unseen, miss], plan)
    assert report["decision"] == "stop" and not report["adopted"]
    assert report["remaining"] == [digest(miss)]
    assert locator(train[0]["left"]) != locator(train[0]["right"])


def test_public_citation_replay_preserves_stop_decision():
    import json
    from pathlib import Path

    def load(name):
        path = Path(__file__).resolve().parents[1] / "examples" / "citations" / (name + ".json")
        return json.loads(path.read_text("utf-8"))

    training, proposal, unseen = load("training"), load("proposal"), load("unseen")
    assert freeze(training) == proposal
    report = evaluate(training, unseen, proposal)
    assert report["remaining"] == [digest(unseen[2])]
    assert (report["baseline_errors"], report["candidate_errors"]) == (2, 1)
    assert report["rollback"] and report["decision"] == "stop" and not report["adopted"]
