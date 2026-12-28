"""Closed-loop recovery needs an old observation, a fresh first attempt and a new measurement."""

import json
import operator

import pytest
from test_lab_delivery import models, start

from nivri import workshop
from nivri.store import database, encode

HELD = "BPSK 实验，-4,0,4 dB，每点 256 比特，种子 733。"


@pytest.fixture
def lab(tmp_path, monkeypatch):
    calls = []

    def measure(code, values):
        calls.append(code)
        op = next(
            fn
            for sign, fn in (
                ("<", operator.lt),
                ("<=", operator.le),
                (">", operator.gt),
                (">=", operator.ge),
            )
            if "x " + sign + " 0.0" in code
        )
        return {"actual": [int(op(x, 0.0)) for x in values]}

    monkeypatch.setattr(workshop, "execute", measure)
    path = tmp_path / "team.db"
    log = []
    board, ref, origin = start(path, models(log, ("x < 0.0", "x <= 0.0")))
    assert origin["status"] == "delivered" and origin["reworks"] == 2
    assert len(calls) == 3
    calls.clear()
    return board, ref, path, origin, calls


def next_run(lab, choices=("x < 0.0", "x <= 0.0"), goal=HELD, **extra):
    board, ref, path, _, _ = lab
    log = []
    board.runtime.infer = models(log, choices)
    state = board.command(path, dict(op="mission_status", **ref))
    info = board.command(
        path,
        dict(
            op="mission_start",
            delivery="bpsk",
            goal=goal,
            limit=12,
            stamp=state["stamp"],
            **extra,
            **ref,
        ),
    )
    board.thread.join(12)
    assert not board.thread.is_alive()
    return board.command(path, dict(op="mission_status", **ref, **info))["current"], log


def test_a_new_mistake_uses_a_verified_lesson_without_coaching(lab):
    _, _, _, old, calls = lab
    current, log = next_run(lab)
    assert current["status"] == "delivered"
    assert current["reworks"] == 1 and len(calls) == 2
    assert [r[0] for r in log] == ["项目拆解", "编写算法", "实验解读", "实验复核"]
    assert "上次" not in str(log[1][1]["messages"])
    first = next(e for e in current["events"] if e["kind"] == "response" and e["stage"] == "编写算法")
    earlier = next(e for e in old["events"] if e["kind"] == "response" and e["stage"] == "编写算法")
    assert first["role"] != earlier["role"]
    freeze = next(e for e in current["events"] if e["kind"] == "trial_frozen")
    assert freeze["id"] < first["id"] and freeze["origin"] == old["id"]
    check = next(e for e in current["events"] if e["kind"] == "trial_compared")
    assert check["checked"] == 768 and check["fixed"] == 768 and check["lost"] == 0
    assert check["repeated"] and check["switch"] and check["actual"] == "failed"
    assert "code" not in current["artifact"]["owners"]
    assert current["artifact"]["stamp"] != old["artifact"]["stamp"]
    assert any(e["kind"] == "lesson_used" for e in current["events"])


def test_first_correct_never_replaced_or_counted_as_gain(lab):
    current, _ = next_run(lab, ("x >= 0.0",))
    assert current["status"] == "delivered" and current["reworks"] == 0
    check = next(e for e in current["events"] if e["kind"] == "trial_compared")
    assert not check["repeated"] and not check["switch"]
    assert check["fixed"] == check["lost"] == 0
    assert current["artifact"]["owners"]["code"]


def test_unknown_error_retains_ordinary_repair(lab):
    current, log = next_run(lab, ("x > 0.0", "x >= 0.0"))
    assert current["status"] == "delivered" and len(lab[-1]) == 2
    check = next(e for e in current["events"] if e["kind"] == "trial_compared")
    assert check["actual"] == "failed" and not check["repeated"] and not check["switch"]
    assert current["artifact"]["owners"]["code"]
    assert [r[0] for r in log].count("编写算法") == 2


@pytest.mark.parametrize("reason", ["same", "changed", "declined", "withdrawn"])
def test_reuse_only_on_independent_permitted_cases(lab, reason):
    board, ref, path, old, _ = lab
    kw = {}
    if reason == "same":
        kw["goal"] = HELD.replace("733", "115")
    if reason == "declined":
        kw["without_lesson"] = True
    if reason == "withdrawn":
        state = board.command(path, dict(op="mission_status", **ref))
        board.command(
            path, dict(op="mission_forget_lesson", **ref, stamp=state["stamp"], run=old["id"])
        )
        after = board.command(path, dict(op="mission_status", **ref))["current"]
        assert after["artifact"] and not after["teaches"]
    if reason == "changed":
        with database(path) as s:
            event = next(
                e
                for e in s.get("mission_event", str(old["id"]))
                if e["action"] == "measurement" and e.get("failure")
            )
            raw = json.loads(
                s.conn.execute("select payload from entries where id=?", (event["id"],)).fetchone()[0]
            )
            raw["failure"] = "复算失败，伪造原因"
            s.conn.execute("update entries set payload=? where id=?", (encode(raw), event["id"]))
    current, _ = next_run(lab, **kw)
    assert current["status"] == "delivered" and current["reworks"] == 2
    assert not any(e["kind"] == "trial_frozen" for e in current["events"])


def test_modified_trial_cannot_retain_success(lab):
    board, ref, path, _, calls = lab
    delivered, _ = next_run(lab)
    compare = next(e for e in delivered["events"] if e["kind"] == "trial_compared")
    with database(path) as s:
        raw = json.loads(
            s.conn.execute("select payload from entries where id=?", (compare["id"],)).fetchone()[0]
        )
        raw["fixed"] = 1
        s.conn.execute("update entries set payload=? where id=?", (encode(raw), compare["id"]))
    after = board.command(path, dict(op="mission_status", **ref))["current"]
    assert after["code"] == "lab_mismatch" and not after["artifact"] and len(calls) == 2


def test_minimal_distinguishing_inputs_and_regression_veto():
    from nivri import lab_lessons as ll

    gt, gte = "x > 0.0", "x >= 0.0"
    lt, lte = "x < 0.0", "x <= 0.0"
    assert ll.probes([lt, lte], gte) == [[-1, 0]]
    assert ll.probes([gt], gte) == [[0, 1]]
    assert ll.probes([gt, lte], gte) == [[-1, 0], [0, 1]]
    spec = dict(seed=823, db=[-2, 2], n=128)
    lesson = dict(wrong=[lt], correct=gt, probes=[[-1, 0]], seed=742)
    bad = ll.mismatch(lt, ll.signals(spec))
    verdict = ll.compare(lesson, spec, lt, bad)
    assert verdict["fixed"] == 256 and not verdict["switch"]  # Zero boundary still fails.
    with pytest.raises(ll.Halt):
        ll.compare(lesson, spec, lt, "")


def test_failure_of_a_learned_candidate_is_a_hard_stop(lab, monkeypatch):
    previous = workshop.execute

    def faulty(code, values):
        if "x >= 0.0" in code:
            return {"actual": [0] * len(values)}
        return previous(code, values)

    monkeypatch.setattr(workshop, "execute", faulty)
    run, _ = next_run(lab)
    assert run["code"] == "lab_mismatch" and not run["artifact"]
    assert not any(e["kind"] == "inspection" for e in run["events"])
    assert any(e["kind"] == "lesson_rejected" for e in run["events"])
    monkeypatch.setattr(workshop, "execute", previous)
    fresh, _ = next_run(lab, goal=HELD.replace("733", "755"))
    assert fresh["status"] == "delivered" and fresh["reworks"] == 2
    assert not any(e["kind"] == "trial_frozen" for e in fresh["events"])
