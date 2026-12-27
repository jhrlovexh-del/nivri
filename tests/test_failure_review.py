"""Diagnostics cannot alter an answer, re-send work or treat incomplete receipts as evidence of skill."""

import json
import subprocess
from unittest.mock import patch

import pytest
from test_check_application import TASK, perform, ready_check, setup
from test_check_batches import program as program
from test_document_trace import modify
from test_goal_routing import propose
from test_section_editing import GOAL, actors
from test_section_planning import automatic

from nivri import check_application, document_trace, failure_review, missions
from nivri import check_batches as batch
from nivri.store import database, encode

OTHER = "请为新生写一份校园夜游主持稿。必须包含：集合、观星"
WRONG = "社团的活动可以增进友谊和提升动手能力。"


@pytest.mark.parametrize(
    "failure,reason",
    [
        (subprocess.TimeoutExpired(["sample-sensitive"], 4), "timeout"),
        (TimeoutError("sample-sensitive"), "timeout"),
        (FileNotFoundError("sample-sensitive"), "worker"),
        (subprocess.CalledProcessError(1, "sample-sensitive"), "worker"),
        (json.JSONDecodeError("bad", "sample-sensitive", 1), "invalid_output"),
        (ValueError("TimeoutExpired sample-sensitive"), "execution"),
    ],
)
def test_environment_must_have_a_typed_cause(failure, reason, program):
    plan = batch.prepare(TASK["goal"], TASK["table"])

    def stop(*args):
        raise ValueError("do not show sample-sensitive") from failure

    with patch.object(batch, "run", side_effect=stop) as step:
        value = batch.measure(plan, program)
    assert value["reason"] == reason and value["mode"] == "reverted" and step.call_count == 1
    assert value["rows"] == batch.measure(plan)["rows"] and "sample-sensitive" not in encode(value)


@pytest.mark.parametrize(
    "wrong",
    [None, [], [False, True], [[100, True]] * 6, [[100, 3]] * 6, [[-1, 1]] * 6, [[100, 0.0]] * 6],
)
def test_malformed_output_is_not_a_counterexample(program, wrong):
    plan = batch.prepare(TASK["goal"], TASK["table"])
    with patch.object(batch, "run", return_value=wrong):
        result = batch.measure(plan, program)
    assert result["reason"] == "invalid_output" and result["rows"] == batch.measure(plan)["rows"]


@pytest.mark.parametrize("where", ["replay", "measure", "direct"])
def test_a_timeout_is_distinct_but_still_stops_use_in_both_projects(tmp_path, where):
    _, act, run, other, _, exam, _, bodies = setup(tmp_path)
    run()
    run()
    act("lend", project=other["id"], stamp=ready_check(exam)["stamp"])
    baseline = perform(act, TASK, other, method=False)["current"]
    before = len(bodies)

    def timeout(*args):
        if where == "direct":
            raise subprocess.TimeoutExpired("sample-sensitive", 4)
        raise ValueError("technical") from subprocess.TimeoutExpired("sample-sensitive", 4)

    with patch.object(
        batch if where == "measure" else check_application,
        "run" if where == "measure" else "audited_program",
        side_effect=timeout,
    ) as step:
        item = perform(act, TASK, other)["current"]
    assert step.call_count == 1 and not item["live"] and len(bodies) == before
    assert item["result"]["rows"] == baseline["result"]["rows"]
    assert item["result"]["reason"] == "timeout" and "sample-sensitive" not in encode(item)
    assert exam()["check"]["state"] == "retired" and exam()["check"]["reason"] == "timeout"
    assert not act("preview", other, **TASK)["methods"] and not act("preview", **TASK)["methods"]


def failed(tmp_path):
    log = []
    board, call, run = automatic(tmp_path, actors(log, second=WRONG, again=WRONG), GOAL)
    assert run["status"] == "blocked" and run["code"] == "stalled"
    return board, call, run


def test_read_only_explanation_cites_the_responsible_replies_not_a_personality(tmp_path):
    board, call, run = failed(tmp_path)
    info = run["diagnosis"]
    assert info["kind"] == "scope" and info["verified"] and info["part"] == 2
    replies = [x for x in run["events"] if x["kind"] == "response" and x["part"] == 2]
    assert info["receipts"] == [x["id"] for x in replies] and info["role"] == replies[0]["role"]
    assert info["seconds"] == round(sum(x["seconds"] for x in replies), 3)
    with patch.object(board.runtime, "infer", side_effect=AssertionError):
        preview, old = propose(call, OTHER)
        assert preview["history"]["count"] == 2
        assert all(x not in encode(preview) for x in (WRONG, "手工社团", "1811", "local-181"))
        assert "history" not in propose(call, OTHER.replace("主持稿", "通知"))[0]
        assert len(call()["history"]) == 1
        path = tmp_path / "personal.sqlite3"
        modify(path, replies[-1]["id"], lambda r: r.update(text="已变化"))
        assert call()["current"]["diagnosis"]["kind"] == "unverified"
        assert "history" not in propose(call, OTHER)[0]
        with pytest.raises(ValueError):
            call("start", **old)


def test_new_binding_or_project_cannot_inherit_a_warning(tmp_path):
    _, _, run = failed(tmp_path)
    with database(tmp_path / "personal.sqlite3") as s:
        p = s.last("project", "team")
        r = s.by_id("mission", run["id"])
        _, seats = document_trace.archived_seats(s, r)
        chosen = missions.choose(p, seats)
        assert failure_review.prior(s, p, OTHER, chosen)
        changed = [{**a, "binding": 777} for a in seats]
        assert not failure_review.prior(s, p, OTHER, missions.choose(p, changed))
        assert not failure_review.prior(s, {**p, "id": 101010}, OTHER, chosen)


@pytest.mark.parametrize(
    "code,kind",
    [
        ("truncated", "capacity"),
        ("app_timeout", "environment"),
        ("lab_offline", "environment"),
        ("unresolved", "unknown"),
        ("cancelled", None),
        ("app_cancelled", None),
        ("lab_mismatch", "input"),
        ("budget", "budget"),
        ("uncertain", "evidence"),
    ],
)
def test_non_member_failures_never_allocate_blame(code, kind):
    info = failure_review.describe(None, {}, None, code, None)
    assert (info or {}).get("kind") == kind and "role" not in (info or {})
