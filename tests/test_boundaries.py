"""Only decisions common to the earlier API, never a missing field as a failing control."""

import pytest

from nivri.learning import skill
from nivri.store import database


def declare(s):
    data = dict(
        version="1",
        proof="test",
        method="test",
        procedure="local",
        limits="here",
        tool="check",
        tests="sample",
        rollback="previous",
        passed=True,
    )
    for i in range(4):
        skill(s, 1, "trial", dict(data, stage=i))
    base = dict(real=True, passed=True, task="T1", evidence="E1")
    return lambda **changed: skill(
        s, 1, "trial", dict(data, stage=4, receipts=[base, dict(base, **changed)])
    )


@pytest.mark.parametrize(
    ("task", "evidence"), [("Ｔ１", "E2"), ("T2", "Ｅ１"), ("Ｔ１", "Ｅ１"), ("T1", "E2"), ("T2", "E1")]
)
def test_each_claim_requires_independent_work_and_evidence(task, evidence):
    with database() as s:
        submit = declare(s)
        before = s.conn.total_changes
        with pytest.raises(ValueError, match="distinct field receipts"):
            submit(task=task, evidence=evidence)
        assert s.conn.total_changes == before
        assert s.last("skill", "trial")["stage"] == 3


@pytest.mark.parametrize(
    ("task", "evidence"), [("Ｔ２", "Ｅ２"), ("t1", "e1"), ("T¹", "E¹"), ("T①", "E①")]
)
def test_distinct_labels_remain_owner_supplied_declarations(task, evidence):
    with database() as s:
        claim = declare(s)(task=task, evidence=evidence)
        assert claim["reported_stage"] == 4 and claim["verified_stage"] is None
        row = s.last("skill", "trial")["receipts"][1]
        assert row["task"] == task and row["evidence"] == evidence


def test_reading_old_claims_preserves_history_and_reports_positions():
    from nivri.service import state
    from nivri.team import setup

    with database() as s:
        setup(s, ["A"])
        old = [dict(task="a", evidence="X1"), dict(task="A", evidence="Ｘ１")]
        s.put("skill", "trial", stage=4, role=1, version="1", proof="synthetic", receipts=old)
        s.put("skill", "trial", stage=4, role=1, version="1", proof="synthetic")
        before = s.conn.total_changes
        prior, current = state(s)["skills"]
        assert not prior["current"] and prior["receipts"] == old
        assert prior["claim_conflicts"] == [{"field": "evidence", "first": 1, "again": 2}]
        assert current["claim_conflicts"] == [{"field": "unknown"}]
        assert current["verified_stage"] is None and current["reported_stage"] == 4
        assert s.conn.total_changes == before
        assert all("claim_conflicts" not in row for row in s.get("skill"))


def test_synthesizes_cases_for_shared_decisions_and_unseen_field_combinations():
    from nivri.boundary import evaluate, infer
    from scripts.review_boundaries import discover

    result = discover()
    assert result["budget"]["model"]["minimal"] == [[0]]
    assert result["claims"]["model"]["minimal"] == [[0], [1]]
    assert all(
        not item["report"]["failures"] and item["report"]["controls_ok"] for item in result.values()
    )

    def composite(inputs):
        return any(inputs[i][0] != inputs[i][1] for i in (0, 2))

    model = infer(3, composite)
    assert model["minimal"] == [[0, 2]] and model["trials"] == 9
    finding = evaluate(model, composite)
    assert finding["controls_ok"] and [row["mode"] for row in finding["failures"]] == ["equivalent"]
    assert {tuple(r["fields"]) for r in finding["cases"] if r["mode"] == "repeat" and r["expect"]} == {
        (0,),
        (2,),
    }

    def too_strict(pairs):
        import unicodedata

        return any(
            unicodedata.normalize("NFKC", pairs[i][0]) != unicodedata.normalize("NFKC", pairs[i][1])
            for i in (0, 2)
        )

    assert not evaluate(model, too_strict)["controls_ok"]


def test_unknown_error_or_nonmonotone_results_do_not_become_learned_rules():
    from nivri.boundary import evaluate, infer, variant

    for size, f in [
        (6, lambda x: True),
        (2, lambda x: 0),
        (1, lambda x: False),
        (2, lambda x: sum(a == b for a, b in x) != 1),
    ]:
        with pytest.raises(ValueError):
            infer(size, f)
    outcomes = iter([True, False, False])
    with pytest.raises(ValueError):
        infer(1, lambda pairs: next(outcomes))
    for groups in [[], [[0], [0]], [[0], [0, 1]], [[True]], [[3]], [[1, 1]]]:
        with pytest.raises(ValueError):
            evaluate(dict(size=2, minimal=groups), lambda x: True)
    with pytest.raises(ValueError):
        variant(2, [0], "eval")
    with pytest.raises(RuntimeError):

        def broken(x):
            raise RuntimeError("fixture failed")

        infer(1, broken)
