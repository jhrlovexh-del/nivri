"""Independent review capacity is versioned. Silent advice is not permission to send."""

import pytest
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture
from test_pairs import assign
from test_profiles import binding, profile

from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.service import execute, state
from nivri.store import database, encode
from nivri.team import plan, setup


def test_review_capacity_respects_implementation_role_binding_and_ceiling(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        change = dict(role=1, kind="critical", project="demo", contributors=[2])
        user = confirm(s, profile())
        assert plan(s, change)["missing"] == 1 and not plan(s, change)["candidates"]
        confirm(s, binding(s, user, "orca", recipient="synthetic"))
        assert not plan(s, change)["candidates"]
        confirm(s, binding(s, user))
        assert plan(s, change)["candidates"] == [3]
        assert not plan(s, dict(change, project="other"))["candidates"]
        assert not plan(s, dict(change, max_reviewers=0))["candidates"]
        decision = plan(s, dict(change, max_minutes=5, review_minutes=6))
        assert decision["missing"] == 1 and not decision["launch"]
        with pytest.raises(ValueError):
            plan(s, dict(change, max_minutes=30))
        assert not list(s.get("handoff"))


def test_offline_competition_for_one_unfilled_post():
    with database() as s:
        setup(s, ["Ada", "Bran"])
        for k in ("a", "b"):
            execute(
                s,
                dict(
                    op="project",
                    key=k,
                    role=1,
                    contributors=[2],
                    title="synthetic",
                    version="v1",
                    goal="demo",
                ),
            )
        before = s.conn.total_changes
        (gap,) = state(s)["coverage_gaps"]
        assert gap["projects"] == ["a", "b"] and gap["missing"] == 1
        assert len(gap["alternatives"]) >= 3 and not gap["launch"]
        assert s.conn.total_changes == before
        assert len(state(s)["members"]) == 2
        assert "coverage_gaps" not in encode(agent(s, 1, dict(op="context")))


def test_same_evidence_and_contrary_opinions_after_reveal_only():
    with database() as s:
        setup(s, ["One", "Two"])

        def go(op, **args):
            return execute(s, dict(op=op, key="case", **args))

        go("council", role=1, panel=[1, 2], question="Adopt?", material="synthetic brief")
        go(
            "opinion",
            role=1,
            position="yes",
            evidence="study A",
            falsifier="missing sample",
            unknowns="cost",
        )
        assert "pressure" not in go("meeting")
        assert "missing sample" not in encode(state(s))
        go(
            "opinion",
            role=2,
            position="no",
            evidence="Study A.",
            falsifier="negative outcome",
            unknowns="lab",
        )
        assert "pressure" not in go("meeting")
        check = go("reveal", chair=True)["pressure"]
        assert check["same_evidence"] == [[1, 2]] and len(check["counterexamples"]) == 2
        assert check["alternative"] and not check["decided"]
        go("decide", chair=True, decision="hold", dissent="yes", reopen="new evidence")
        assert go("meeting")["pressure"]["decided"]


@pytest.fixture
def comparison(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        confirm(s, profile())
        confirm(s, binding(s, {"role": 3, "id": state(s)["members"][2]["id"]}))
        source = assign(s, d, "check source", '{"total":"2"}')
        args = dict(draft(d), message="other field", role=2, json_object=True, json_fields="total:int")
        control = confirm(s, args)["id"]
        complete(s, control, n=2, text='{"total":"3"}')
        note = s.by_id("handoff", control)["note"]
        trial = confirm(
            s,
            dict(
                op="handoff",
                key="demo",
                note=note,
                expected=d["expected"],
                lesson=source,
                memory_ids=[],
                json_object=True,
                json_fields="total:int",
            ),
        )["id"]
        complete(s, trial, n=2, text='{"total":3}')
        receipt = confirm(s, dict(op="handoff_review", job=trial, reviewer=3))["id"]
        complete(s, receipt, n=3, result="pass", counterexample="check missing fields")
        assert not state(s)["cross_checks"]
        OwnerChanges().action(s, "personal", dict(op="handoff_accept", job=receipt))
        (row,) = state(s)["cross_checks"]
        assert (row["source"], row["control"], row["trial"], row["review"]) == (
            source,
            control,
            trial,
            receipt,
        )
        assert row["from_role"] == 1 and row["to_role"] == 2
        assert "check source" not in encode(row)
        measure = dict(
            op="reuse_cost",
            key="demo",
            role=2,
            trial=trial,
            control=control,
            minutes_before=8,
            minutes_after=5,
            adaptation=4,
            errors_before=1,
            errors_after=0,
            proof="observed",
            limits="restricted to object checks",
        )
        yield s, measure


def test_reuse_needs_control_different_lens_and_receipt_ids(comparison):
    s, measure = comparison
    source = state(s)["cross_checks"][0]["source"]
    with pytest.raises(ValueError):
        agent(s, 2, measure)
    with pytest.raises(ValueError):
        execute(s, dict(measure, control=source))
    # A previously recorded observation remains spent after its pair leaves the view.
    s.put("reuse_cost", "900", proof="timer-１２", context="old")
    for proof in ("timer-１２", " timer-12 "):
        with pytest.raises(ValueError):
            execute(s, dict(measure, proof=proof))
    assert not state(s)["cross_checks"][0].get("cost")
    execute(s, measure)
    result = state(s)["cross_checks"][0]
    assert result["net_minutes"] == -1 and result["improvement"] is False
    with pytest.raises(ValueError):
        execute(s, measure)
    assert not state(s)["adoptions"]
    s.put("reuse_cost", "901", proof="observed", context="legacy")
    (disputed,) = state(s)["cross_checks"]
    assert disputed["disputed"] and disputed["cost"]["proof"] == "observed"
    assert disputed["improvement"] is disputed["net_minutes"] is None


@pytest.mark.parametrize(
    "old,new,details,expected",
    [
        (3, 2, {}, None),
        (3, 2, dict(cases=7, old_failed_cases=[5, 6, 7], new_failed_cases=[3, 4]), False),
        (3, 2, dict(cases=7, old_failed_cases=[5, 6, 7], new_failed_cases=[5, 7]), True),
        (1, 2, {}, False),
        (1, 0, {}, True),
    ],
)
def test_cost_quality(comparison, old, new, details, expected):
    s, d = comparison
    execute(s, dict(d, minutes_before=12, errors_before=old, errors_after=new, **details))
    statements = []
    s.conn.set_trace_callback(statements.append)
    try:
        (row,) = state(s)["cross_checks"]
    finally:
        s.conn.set_trace_callback(None)
    assert len([line for line in statements if "'reuse_cost'" in line]) == 1
    assert row["net_minutes"] == 3
    assert row["improvement"] is expected
    assert row["missing_positions"] is (expected is None)
    assert not row["verified_transfer"]
    if details:
        assert row["cost"]["added_failures"] == ([] if expected else [3, 4])


def test_partial_or_invalid_comparison_cannot_consume_receipt(comparison):
    s, d = comparison
    for extra in [
        dict(cases=1),
        dict(added_failures=[]),
        dict(cases=1, old_failed_cases=[2], new_failed_cases=[]),
    ]:
        with pytest.raises(ValueError):
            execute(s, dict(d, **extra))
    execute(s, d)


def test_risk_and_cost_caps_cannot_be_treated_as_more_capacity():
    with database() as s:
        setup(s, ["A", "B", "C", "D"])
        args = dict(role=1, kind="strategy", max_cost_milli=6, review_cost_milli=4)
        outcome = plan(s, args)
        assert len(outcome["candidates"]) == 1 and outcome["missing"] == 1 and outcome["tier"] == 4
        assert outcome["estimated_cost_milli"] == 4 and not outcome["launch"]
        with pytest.raises(ValueError):
            plan(s, dict(args, max_cost_milli=True))
        with pytest.raises(ValueError):
            execute(s, dict(op="weights", values=[80, 20, 0], evidence="none"))
        assert state(s)["weights"] == [60, 25, 15]


def test_same_config_is_a_warning_not_proof_and_hidden_before_reveal(tmp_path):
    from test_profiles import apply, prepare

    from nivri.engine import LocalModel

    db, _ = fixture(tmp_path)
    with database(db) as s:
        gate = OwnerChanges(LocalModel("same-backend", 8111))
        for m in state(s)["members"]:
            cmd = binding(s, dict(role=m["number"], id=m["id"]), "model")
            apply(gate, s, cmd, prepare(gate, s, cmd))
        execute(
            s, dict(op="council", key="scope", role=1, panel=[1, 2], question="why", material="test")
        )
        for role in (1, 2):
            execute(
                s,
                dict(
                    op="opinion",
                    key="scope",
                    role=role,
                    position="go",
                    evidence=str(role),
                    falsifier="risk",
                    unknowns="cost",
                ),
            )
        assert "same_backend" not in encode(execute(s, dict(op="meeting", key="scope")))
        view = execute(s, dict(op="reveal", key="scope", chair=True))
        assert view["pressure"]["same_backend"] == [[1, 2]]
        assert "same-backend" not in encode(view) and "configuration" not in encode(view)
