"""No attribution from incomplete, stale, corrupt or future rounds."""

import json

from test_blind_session import finish, fixture, start

from nivri import blind_cases as bc
from nivri.store import database, encode


def test_old_seats_and_missing_generations_break_comparison():
    from nivri.blind_followup import comparable

    first = dict(id=1, key="x", project_id=2, version=bc.VERSION, seats=[1, 2])
    next_round = dict(first, id=5, prior=1)
    assert comparable(first, next_round)
    for change in (
        dict(key="y"),
        dict(project_id=4),
        dict(version="changed"),
        dict(seats=[2, 1]),
        dict(prior=None),
        dict(id=1),
    ):
        assert not comparable(first, dict(next_round, **change))


def constant(n, body, reply, control):
    answer = json.loads(reply["text"])
    answer["decision"] = "成立"
    return dict(reply, text=encode(answer))


def test_identify_consistent_and_inconsistent_mistakes_without_new_calls(tmp_path):
    path, ref, board, bodies, call = fixture(tmp_path, constant)
    assert not call().get("diagnosis")
    first = start(call)
    original = finish(board, call, first)
    before = call(**first)
    assert before["current"] == original
    result = before["diagnosis"]
    assert result["rounds"] == [first["run"]] and result["repeated"] == []
    assert result["agree_wrong"] >= 4 and result["agree_wrong"] + result["agree_correct"] == 6
    assert result["unknown"] == result["both_assumed"] == 2
    assert result["members"][0]["constant"] == "成立"
    assert len(result["steps"]) == 6 and result["cost"] == 0
    with database(path) as s:
        plan = s.last("blind_plan", ref["key"])
        for row, step in zip(plan["cases"], result["steps"], strict=True):
            assert step.endswith(bc.reference(row)["decision"] + "。")
            assert str(row["a"]) in step and bc.reference(row)["amount"] in step
            assert ("未给门槛" in step) == (row["cutoff"] is None)
    second = start(call)
    final = finish(board, call, second)
    analysis = call()["diagnosis"]
    assert call()["current"] == final and before["diagnosis"] == call(**first)["diagnosis"]
    assert analysis["rounds"] == [first["run"], second["run"]]
    assert analysis["questions"] == 12 and analysis["both_assumed"] == 4
    assert analysis["repeated"] == ["unknown", "consensus"]
    assert analysis["members"][0]["decision"] == 4
    assert not final["automatic_switch"] and len(bodies) == 24


def test_missing_reply_does_not_create_a_fictitious_capability_gap(tmp_path):
    def defective(n, body, reply, control):
        return dict(reply, finish="length") if n == 1 else constant(n, body, reply, control)

    path, ref, board, bodies, call = fixture(tmp_path, defective)
    first = start(call)
    assert finish(board, call, first)["status"] == "incomplete"
    first_result = call()
    assert first_result["diagnosis"] == dict(status="delivery", faults=1, cost=0)
    second = start(call)
    finish(board, call, second)
    assert call()["diagnosis"]["rounds"] == [second["run"]]
    assert len(bodies) == 24


def test_only_unbroken_verified_history_is_admissible(tmp_path):
    path, ref, board, bodies, call = fixture(tmp_path, constant)
    first = start(call)
    finish(board, call, first)
    second = start(call)
    finish(board, call, second)
    with database(path) as s:
        s.put("blind_reply", str(first["run"]), side=0, text="unverified")
    assert call(**first)["current"]["status"] == "blocked"
    assert not call(**first).get("diagnosis")
    assert call()["diagnosis"]["rounds"] == [second["run"]]
    assert len(bodies) == 24
