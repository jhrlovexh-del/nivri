"""Local check receipts are re-executable. Field use requires separate evidence."""

import pytest
from test_model import fixture
from test_pairs import assign

from nivri.connect import agent
from nivri.service import execute, state
from nivri.store import database, encode


def declare(s, tool="missing-tool"):
    base = dict(
        op="skill",
        role=1,
        key="fields",
        version="1",
        proof="declaration",
        method="check",
        procedure="check every field",
        limits="one object",
        tool=tool,
        tests="claimed",
        rollback="manual",
        passed=True,
    )
    for stage in range(4):
        row = execute(s, dict(base, stage=stage))
    return row["id"]


def field_claim(s):
    receipts = [
        dict(task="case " + i, evidence="paper " + i, real=True, passed=True) for i in ("A", "B")
    ]
    return execute(
        s,
        dict(
            op="skill", role=1, key="fields", version="1", stage=4, proof="reported", receipts=receipts
        ),
    )


def test_nonexistent_tool_and_two_claims_cannot_establish_field_use(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        declare(s)
        row = field_claim(s)
        current = state(s)["skills"][-1]
        assert current["reported_stage"] == 4 and current["verified_stage"] is None
        assert current["verification"] == "declared"
        assert row["verified_stage"] is None and not state(s)["skill_runs"]
        with pytest.raises(ValueError):
            execute(s, dict(op="skill_freeze", key="fields", role=1, expected=row["id"], source=1))


def setup(s, d):
    src = assign(s, d, "case A", '{"total":"3"}')
    tool = declare(s, "nivri.output.inspect_reply")
    request = dict(op="skill_freeze", key="fields", role=1, expected=tool, source=src)
    return request


def test_replay_is_frozen_scoped_and_does_not_touch_delivery(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        request = setup(s, d)
        before = encode(state(s)["handoffs"])
        for bad in (
            dict(role=2),
            dict(source=0),
            dict(expected=1),
            dict(command="arbitrary"),
            dict(passed=True),
        ):
            with pytest.raises(ValueError):
                execute(s, request | bad)
        with pytest.raises(ValueError):
            agent(s, 1, request)
        frozen = execute(s, request)
        assert state(s)["skills"][-1]["verified_stage"] is None
        assert "case A" not in encode(frozen) and "total" not in encode(frozen)
    with database(db) as s:
        run = dict(op="skill_trial", key="fields", role=1, plan=frozen["id"])
        with pytest.raises(ValueError):
            execute(s, dict(run, new_errors=0))
        a = execute(s, run)
        b = execute(s, run)
        assert b["id"] != a["id"] and a["results"] == b["results"]
        assert a["results"]["baseline_errors"] > 0 and not a["results"]["candidate_errors"]
        assert a["results"]["held_out"] >= 2 and a["results"]["rollback_ok"]
        assert a["results"]["regression_fixed"] and a["results"]["decision"] == "review"
        assert state(s)["skills"][-1]["verified_stage"] == 3
        assert encode(state(s)["handoffs"]) == before and not state(s)["adoptions"]
        assert "case A" not in encode(state(s)["skill_runs"])
        field_claim(s)
        assert state(s)["skills"][-1]["verified_stage"] == 3
        execute(
            s, dict(op="skill", key="fields", role=1, version="1", stage=0, proof="stop", reason="stop")
        )
        assert state(s)["skills"][-1]["verified_stage"] is None
        with pytest.raises(ValueError):
            execute(s, run)


def test_changed_implementation_blocks_old_evidence(tmp_path, monkeypatch):
    db, d = fixture(tmp_path)
    with database(db) as s:
        plan = execute(s, setup(s, d))
        run = dict(op="skill_trial", key="fields", role=1, plan=plan["id"])
        execute(s, run)
        from nivri import bench

        monkeypatch.setattr(bench, "fingerprint", lambda: "new-code")
        assert state(s)["skills"][-1]["verified_stage"] is None
        with pytest.raises(ValueError):
            execute(s, run)


def test_degradation_and_read_only_fail_closed(tmp_path, monkeypatch):
    db, d = fixture(tmp_path)
    with database(db) as s:
        change = setup(s, d)
        with pytest.raises(ValueError):
            execute(s, dict(change, source=assign(s, d, "valid", '{"total":2}')))
        plan = execute(s, change)
        from nivri import bench

        run = dict(op="skill_trial", key="fields", role=1, plan=plan["id"])
        execute(s, run)
        with pytest.raises(ValueError):
            agent(s, 1, run)
        first = bench.classify

        def damaged(message, schema):
            if schema:
                return False
            return first(message, schema)

        monkeypatch.setattr(bench, "classify", damaged)
        result = execute(s, run)
        assert result["results"]["decision"] == "reject"
        assert result["results"]["regressions"]
        assert state(s)["skills"][-1]["verified_stage"] is None
        assert not state(s)["adoptions"]


def test_keep_two_families_and_no_automatic_skill_installation(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        plan = execute(s, setup(s, d))
        out = execute(s, dict(op="skill_trial", key="fields", role=1, plan=plan["id"]))
        r = out["results"]
        assert r["held_out"] >= 2 and r["candidate_errors"] == 0
        assert not r.get("transfer") and r["cases"] > r["held_out"]
        assert out["elapsed_ns"] > 0 and out["tool_sha256"] == plan["tool_sha256"]
        assert not list(s.get("adoption")) and len(list(s.get("handoff"))) == 1


def test_only_independently_accepted_repetitions_suggest_a_method(tmp_path):
    from test_pairs import review

    db, d = fixture(tmp_path)
    with database(db) as s:
        a = assign(s, d, "sum red", '{"total":2}')
        review(s, a)
        b = assign(s, d, "sum red!", '{"total":3}')
        review(s, b)
        c = assign(s, d, "sum blue", '{"total":4}')
        assert not state(s)["skill_candidates"]
        review(s, c)
        (item,) = state(s)["skill_candidates"]
        assert item["sources"] == [a, c] and item["role"] == 1
        assert item["tool"] == "nivri.output.inspect_reply"
        assert "sum red" not in encode(item) and not state(s)["skills"]


def test_no_grant_for_spoofed_stage_and_trial_expires(tmp_path):
    from datetime import timedelta

    db, d = fixture(tmp_path)
    with database(db) as s:
        plan = execute(s, setup(s, d))
        run = dict(op="skill_trial", key="fields", role=1, plan=plan["id"])
        execute(s, run)
        s.now += timedelta(days=30)
        with pytest.raises(ValueError):
            execute(s, run)
        assert state(s)["skills"][-1]["verified_stage"] is None
        with pytest.raises(ValueError):
            execute(
                s,
                dict(
                    op="skill",
                    key="fields",
                    role=1,
                    version="2",
                    stage=0,
                    proof="fake",
                    verified_stage=4,
                ),
            )


def test_scoped_reuse_stops_after_new_failure(tmp_path):
    from test_pairs import review

    db, d = fixture(tmp_path)
    with database(db) as s:
        req = setup(s, d)
        plan = execute(s, req)
        run = execute(s, dict(op="skill_trial", key="fields", role=1, plan=plan["id"]))
        field_claim(s)
        other = assign(s, d, "other type", '{"active":true}', spec="active:bool")
        assert "method" not in s.by_id("handoff", other)
        task = assign(s, d, "Count windows", '{"total":4}')
        assert s.by_id("handoff", task)["method"]["run"] == run["id"]
        from test_dispatch import draft
        from test_handoff import complete, confirm

        shared = confirm(
            s, dict(draft(d), role=2, message="Count trees", json_object=True, json_fields="total:int")
        )["id"]
        assert s.by_id("handoff", shared)["method"]["shared"]
        complete(s, shared, n=2, text='{"total":3}')
        assert s.last("method_check", str(shared))["passed"]
        assert not [x for x in state(s)["skills"] if x["role"] == 2]
        review(s, task)
        assert state(s)["skills"][-1]["reuse"]["accepted"] == [task]
        again = assign(s, d, "Count doors", '{"total":false}')
        assert state(s)["skills"][-1]["reuse"]["stopped"] == again
        final = assign(s, d, "Count rooms", '{"total":2}')
        assert "method" not in s.by_id("handoff", final)
        assert state(s)["skills"][-1]["verified_stage"] == 3
