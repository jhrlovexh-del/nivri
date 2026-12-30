"""Independent synthetic cases. No real accounts, project data or external calls."""

import ast

import pytest
from test_bench import setup as bench_setup
from test_dispatch import draft
from test_handoff import confirm
from test_model import fixture
from test_pairs import assign, review

from nivri import bench, induction
from nivri.connect import agent
from nivri.service import execute, state
from nivri.store import database, encode

SPEC = "sent:int,queued:int,all:int"


def decision(d, **options):
    return dict(op="next_step", key=d["key"], expected=d["expected"], **options)


def example(s, d, label, counts):
    data = dict(zip(("sent", "queued", "all"), counts, strict=True))
    return assign(s, d, label, encode(data), spec=SPEC)


def test_induce_from_earlier_reviewed_work_only(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        a = review(s, example(s, d, "private alpha", (2, 3, 5)))
        b = review(s, example(s, d, "private beta", (4, 7, 11)))
        bad = review(s, example(s, d, "private gamma", (6, 9, 14)), False)
        job = example(s, d, "private delta", (8, 10, 19))
        before = s.conn.total_changes
        answer = execute(s, decision(d))
        assert answer["action"] == "challenge" and answer["job"] == job
        assert not answer["launch"] and [r["role"] for r in answer["reviewers"]] == [2]
        method = answer["method"]
        assert method["basis"] == {"accepted": [a, b], "rejected": [bad]}
        assert method["failed_rules"] == [1] and not method["independent_proof"]
        assert "private" not in encode(answer)
        source = ast.parse(method["code"])
        assert len(source.body) == 1 and isinstance(source.body[0], ast.FunctionDef)
        assert any(isinstance(item, ast.Add) for item in ast.walk(source))
        assert s.conn.total_changes == before
        assert execute(s, decision(d, job=job, max_reviewers=0))["action"] == "blocked"
        with pytest.raises(ValueError):
            agent(s, 2, decision(d))
        with pytest.raises(ValueError):
            execute(s, {**decision(d), "expected": 999})
        # A later receipt must not change the historical basis for this decision.
        review(s, example(s, d, "other", (9, 14, 21)))
        assert execute(s, decision(d, job=job))["method"] == method
        review(s, job)
        assert execute(s, decision(d, job=job))["action"] == "reuse"
        future = example(s, d, "private epsilon", (21, 34, 55))
        assert execute(s, decision(d, job=future))["method"]["status"] == "unexplained"


def test_duplicate_task_and_waiting_review_do_not_trigger_more_work(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        review(s, example(s, d, "red", (2, 5, 7)))
        review(s, example(s, d, " RED! ", (8, 3, 11)))
        review(s, example(s, d, "blue", (9, 3, 11)), False)
        job = example(s, d, "green", (2, 7, 8))
        assert execute(s, decision(d, job=job))["method"]["status"] == "insufficient"
        rid = confirm(s, dict(op="handoff_review", job=job, reviewer=2))["id"]
        answer = execute(s, decision(d, job=job))
        assert answer["action"] == "wait" and answer["job"] == rid
        with pytest.raises(ValueError):
            execute(s, decision(d, job=job, forced=True))
        ticket = confirm(s, draft(d))["id"]
        assert execute(s, decision(d, job=ticket))["action"] == "wait"


def test_no_forced_hypothesis_or_handwritten_output():
    schema = dict(width="int", height="int", pixels="int")
    good = [dict(width=5, height=3, pixels=15), dict(width=9, height=4, pixels=36)]
    bad = [dict(width=2, height=6, pixels=14)]
    unseen = dict(width=7, height=6, pixels=42)
    result = induction.propose(schema, good, bad, unseen)
    assert result["status"] == "consistent"
    assert any(isinstance(item, ast.Mult) for item in ast.walk(ast.parse(result["code"])))
    ambiguous = [dict(width=2, height=2, pixels=2), dict(width=5, height=5, pixels=5)]
    assert induction.propose(schema, ambiguous, bad, unseen)["status"] == "ambiguous"
    assert induction.propose(schema, good, [good[0]], unseen)["status"] == "unexplained"


def test_refresh_never_replays_an_unchanged_completed_trial(tmp_path, monkeypatch):
    db, d = fixture(tmp_path)
    with database(db) as s:
        frozen = execute(s, bench_setup(s, d))
        execute(s, dict(op="skill_trial", role=1, key="fields", plan=frozen["id"]))
        monkeypatch.setattr(bench, "compare", lambda _: pytest.fail("unexpected replay"))
        assert state(s)["skills"][-1]["verified_stage"] == 3
        monkeypatch.setattr(bench, "fingerprint", lambda: "different")
        assert state(s)["skills"][-1]["verified_stage"] is None


def test_decision_changes_with_budget_and_review_not_project_name(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        assert execute(s, decision(d))["action"] == "assess"
        step = dict(op="advance", key="demo", role=1, version="v1", proof="local")
        assessment = dict(
            value="reduce rework",
            alternative="manual",
            displaced="optional",
            why_now="release",
            cost="no fee",
            minutes=45,
            test="compare",
            salvage="trace",
            stop="no primary evidence",
        )
        row = execute(s, dict(step, expected=d["expected"], **assessment))
        confirm(
            s,
            dict(
                op="budget",
                key="demo",
                expected=row["id"],
                previous=0,
                source="这个项目每天安排半小时",
                minutes=30,
                days=7,
            ),
        )
        advice = execute(s, dict(op="next_step", key="demo", expected=row["id"]))
        assert advice["action"] == "rescope" and advice["available_minutes"] == 30
        for _ in range(3):
            row = execute(s, dict(step, expected=row["id"]))
        row = execute(
            s,
            dict(
                step,
                expected=row["id"],
                selfcheck="read",
                failure_case="null",
                assumption="unchanged units",
                unknowns="precision",
                artifact="draft",
            ),
        )
        req = dict(op="next_step", key="demo", expected=row["id"])
        assert execute(s, req)["reviewers"][0]["role"] == 2
        judge = dict(
            op="review",
            key="demo",
            expected=row["id"],
            version="v1",
            role=2,
            claim="draft",
            counterexample="unit switch",
            proof="direct",
        )
        for result, action in (("unknown", "clarify"), ("fail", "revise"), ("pass", "deliver")):
            execute(s, dict(judge, result=result))
            assert execute(s, req)["action"] == action
        delivery = execute(s, dict(step, expected=row["id"]))
        assert execute(s, dict(req, expected=delivery["id"]))["action"] == "delivered"


def test_reviewer_blockers_do_not_recommend_hiring_for_a_paused_route(tmp_path):
    from test_profiles import binding

    from nivri.team import member

    db, d = fixture(tmp_path)
    with database(db) as s:
        job = assign(s, d, "estimate", '{"total":12}')
        cap = execute(s, decision(d, job=job, max_reviewers=0))
        assert cap["action"] == "blocked" and "budget" in cap["blockers"]
        model = confirm(s, dict(op="model_add", model="offline", port=8001, tokens=128, timeout=60))
        confirm(s, binding(s, dict(member(s, 2), role=2), "model", model_key=model["key"]))
        confirm(s, dict(op="model_pause", model_key=model["key"], paused=True))
        before = s.conn.total_changes
        result = execute(s, decision(d, job=job))
        assert set(result["blockers"]) == {"paused"} and not result["launch"]
        assert s.conn.total_changes == before
