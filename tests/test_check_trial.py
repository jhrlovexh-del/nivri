import json
import subprocess

import pytest
from test_blind_followup import constant
from test_blind_session import finish, fixture, start

from nivri import check_search as search
from nivri.store import database, export_file, restore_file


def room(tmp_path):
    path, ref, board, bodies, exam = fixture(tmp_path, constant)

    def call(op, **fields):
        return board.command(path, dict(op="mission_check_" + op, **ref, **fields))

    def run():
        return finish(board, exam, start(exam))

    return path, ref, board, bodies, exam, call, run


def test_automatic_learning_occurs_after_second_seal_with_no_model_or_score_changes(tmp_path):
    path, ref, board, bodies, exam, call, run = room(tmp_path)
    first = run()
    assert exam()["check"]["state"] == "waiting"
    second = run()
    info = exam()["check"]
    assert info["state"] == "ready" and info["passed"] == 96 and not info["adopted"]
    assert info["runs"] == [first["id"], second["id"]]
    assert 0 <= info["asked"] <= 16 and info["calls"] == 0 and not info["paused"]
    assert "check" not in exam(run=first["id"]) or not exam(run=first["id"])["check"]
    assert exam()["current"] == second and len(bodies) == 24
    with database(path) as s:
        closed = s.last("blind_end", str(second["id"]))
        locked = s.last("check_lock", str(second["id"]))
        reserved = s.last("check_seed", str(second["id"]))
        verdict = s.last("check_result", str(second["id"]))
        assert closed["id"] < locked["id"] < reserved["id"] < verdict["id"]
        assert "seed" not in json.dumps(locked) and len(set(reserved["ids"])) == 96
    with pytest.raises(ValueError):
        call("build", run=second["id"])
    with pytest.raises(ValueError):
        call("build", run=first["id"])
    assert len(bodies) == 24


def test_disabled_and_old_workspaces_may_replay_once_without_new_inference(tmp_path):
    path, ref, board, bodies, exam, call, run = room(tmp_path)
    call("pause")
    run()
    second = run()
    assert exam()["check"]["paused"]
    with pytest.raises(ValueError):
        call("build", run=second["id"])
    with database(path) as s:
        assert not list(s.get("check_lock"))
    call("allow")
    assert exam()["check"]["state"] == "available"
    with pytest.raises(ValueError):
        call("build", run=second["id"], truth="manual")
    assert call("build", run=second["id"])["state"] == "ready"
    assert len(bodies) == 24
    with database(path) as s:
        export_file(s, tmp_path / "offline.jsonl")
    other = tmp_path / "copy.db"
    with database(other) as s:
        restore_file(s, tmp_path / "offline.jsonl")
    after = board.command(other, dict(op="mission_bench_status", **ref))
    assert after["check"]["state"] == "archived" and after["check"]["paused"]
    assert after["current"] == second and len(bodies) == 24


def test_wrong_results_are_retired_even_if_the_fitting_set_was_perfect(tmp_path, monkeypatch):
    path, ref, board, bodies, exam, call, run = room(tmp_path)
    official = search.isolate

    def defect(request):
        result = official(request)
        if request["op"] == "run":
            result[0][0] += 1
        return result

    monkeypatch.setattr(search, "isolate", defect)
    run()
    second = run()
    view = exam()["check"]
    assert view["state"] == "rejected" and view["passed"] == 95
    monkeypatch.setattr(search, "isolate", official)
    with pytest.raises(ValueError):
        call("build", run=second["id"])
    assert len(bodies) == 24


def test_resume_does_not_get_a_second_set_of_test_questions(tmp_path, monkeypatch):
    path, ref, board, bodies, exam, call, run = room(tmp_path)
    call("pause")
    run()
    second = run()
    call("allow")
    original = search.judge
    seeds = []

    def fail(lock, seal, seed, excluded):
        seeds.append(seed)
        raise RuntimeError("interruption")

    monkeypatch.setattr(search, "judge", fail)
    with pytest.raises(RuntimeError):
        call("build", run=second["id"])
    assert exam()["check"]["state"] == "interrupted"
    monkeypatch.setattr(search, "judge", original)
    assert call("build", run=second["id"])["state"] == "ready"
    with database(path) as s:
        assert [r["seed"] for r in s.get("check_seed")] == seeds
        assert len(list(s.get("check_lock"))) == len(list(s.get("check_result"))) == 1
    assert len(bodies) == 24


def test_early_timeout_keeps_receipts_and_can_be_resumed_explicitly(tmp_path, monkeypatch):
    path, ref, board, bodies, exam, call, run = room(tmp_path)
    original = search.isolate

    def timeout(request):
        raise ValueError("local worker") from subprocess.TimeoutExpired("private arguments", 4)

    monkeypatch.setattr(search, "isolate", timeout)
    run()
    second = run()
    info = exam()["check"]
    assert info["state"] == "interrupted" and info["reason"] == "timeout"
    with database(path) as s:
        assert not list(s.get("check_seed")) and "private" not in str(list(s.get("check_wait")))
    monkeypatch.setattr(search, "isolate", original)
    assert call("build", run=second["id"])["state"] == "ready"
    assert len(bodies) == 24 and exam()["current"] == second


def test_tampered_receipts_do_not_produce_current_rules(tmp_path):
    path, ref, board, bodies, exam, call, run = room(tmp_path)
    run()
    latest = run()
    key = str(latest["id"])
    with database(path) as s:
        s.put("check_result", key, passed=True, seal="fabricated")
    assert exam()["check"]["state"] == "blocked"
    with pytest.raises(ValueError):
        call("build", run=latest["id"])
    assert len(bodies) == 24
