"""Finite counting tool, frozen predictions and negative transfer."""

import json
import os
import subprocess
import sys

import pytest

from nivri.service import execute, state
from nivri.store import database, export_file, restore_file
from nivri.team import setup

DATA = [[9, 3, 3, 3], [8, 2, 4, 4], [5, 2, 2, None], [7, 4, 1, None]]
GUARD = [
    [12, 3, 4, 4, 4],
    [11, 3, 4, 3, None],
    [13, 3, 4, 4, None],
    [9, 3, 4, 3, None],
    [20, 5, 4, 4, 4],
    [15, 5, 4, 3, None],
    [16, 5, 4, 3, None],
]


@pytest.fixture
def db():
    with database() as db:
        setup(db, ["a", "b"])
        yield db


def act(db, step, expected=0, **more):
    return execute(db, dict(op="quantity_" + step, expected=expected, **more))


def learn(db, rows=DATA, expected=0):
    return act(db, "fit", expected, source=1, rows=rows)


def predict(db, plan, inputs, source=2):
    return act(db, "predict", plan["id"], source=source, inputs=inputs)


def review(db, forecast, rows):
    return act(db, "review", forecast["id"], rows=rows, basis="reader", checked=True)


def snapshot(db):
    return state(db)["quantity_lab"]


@pytest.mark.parametrize("bad", [None, [True], [-1.0], [1, 2], [-2], ["private"]])
def test_failed_prediction_does_not_condemn_method_or_release_seen_inputs(db, monkeypatch, bad):
    p = learn(db)
    with monkeypatch.context() as patch:
        patch.setattr("nivri.quantity_lab._run", lambda _: bad)
        f = predict(db, p, [[37, 9]])
    view = snapshot(db)
    assert view["closed"] and view["cause"] == "worker"
    assert not {"counts", "problem", "predictions", "inputs"}.intersection(view)
    assert "private" not in str(view)
    again = learn(db, expected=f["id"])
    with pytest.raises(ValueError, match="重复"):
        predict(db, again, [[37, 9]], source=3)
    with pytest.raises(ValueError, match="重复"):
        predict(db, again, [[38, 9]], source=2)


def test_distinguish_then_hold_out(db):
    p = learn(db)
    view = snapshot(db)
    assert p["state"] == "frozen"
    assert view["model"]["candidate"] == [["exact", "A", "B"], ""]
    assert view["model"]["probe"] == [1, 2, 0, None]
    pred = predict(db, p, [[39, 3], [10, 4]])
    view = snapshot(db)
    assert "predictions" not in view and "model" not in view
    assert set(pred) == {"id", "state"}
    assert review(db, pred, [[39, 3, 13, 13], [10, 4, 2, None]])["state"] == "reviewed"
    assert snapshot(db)["counts"] == dict(total=2, old=1, new=0, introduced=0, fixed=1)
    for kind in ("handoff", "skill", "adoption", "practice", "outcome"):
        assert not list(db.get(kind))


def test_whole_unit_loss_stops_even_with_net_gain(db):
    p = learn(db)
    f = predict(db, p, [[10, 3], [11, 3], [12, 3]])
    r = review(db, f, [[10, 3, 3, None], [11, 3, 3, None], [12, 3, None, None]])
    assert r["state"] == "regressed"
    assert snapshot(db)["problem"] == [[12, 3, None, 4, None]]
    assert snapshot(db)["counts"]["introduced"] == 1
    with pytest.raises(ValueError):
        predict(db, r, [[27, 3]], 3)
    p = learn(db, expected=r["id"])
    with pytest.raises(ValueError):
        predict(db, p, [[10, 3]], 4)


def test_comparison_is_derived_not_assumed(db):
    p = learn(db, GUARD)
    assert p["state"] == "ambiguous"
    probe = snapshot(db)["model"]["probe"]
    assert probe == [4, 2, 1, 2, None]
    with pytest.raises(ValueError):
        predict(db, p, [[400, 4, 100]])
    with pytest.raises(ValueError):
        act(db, "probe", p["id"], rows=[[5, 2, 1, 2, None]])
    p = act(db, "probe", p["id"], rows=[[4, 2, 1, 2, None]])
    assert p["state"] == "frozen"
    assert snapshot(db)["model"]["candidate"] == [["exact", "A", "B"], "="]
    f = predict(db, p, [[24, 4, 6], [20, 4, 6], [28, 4, 6]])
    r = review(db, f, [[24, 4, 6, 6, 6], [20, 4, 6, 5, None], [28, 4, 6, 7, None]])
    assert r["state"] == "reviewed"
    act(db, "stop", r["id"])
    assert snapshot(db)["closed"]


def test_an_opposite_observation_learns_a_different_guard(db):
    p = learn(db, GUARD)
    act(db, "probe", p["id"], rows=[[4, 2, 1, 2, 2]])
    assert snapshot(db)["model"]["candidate"] == [["exact", "A", "B"], ">="]


def test_composed_interval_expression_and_out_of_domain(db):
    p = learn(db, [[10, 2, 20, 18], [12, 3, 36, 33], [8, 4, 32, 28]])
    assert snapshot(db)["model"]["candidate"] == [["*", ["-", "A", "1"], "B"], ""]
    assert predict(db, p, [[0, 3]])["state"] == "unsupported"
    assert snapshot(db)["cause"] == "range"
    assert snapshot(db)["closed"]


def test_no_suitable_program_or_no_benefit(db):
    p = learn(db, [[4, 2, 2, 73], [9, 3, 3, 1], [5, 2, 2, None]])
    assert p["state"] == "unexplained"
    p = learn(db, [[8, 2, 8, 8], [7, 3, 7, 7], [4, 2, 4, 4]], p["id"])
    assert p["state"] == "unchanged"


@pytest.mark.parametrize(
    "row",
    [
        [1, 0, 0, 0],
        [True, 1, 1, 1],
        [1, 2, 1, False],
        ["x", 2, 1, 1],
        [1, 2, -1, None],
        [1, 2, 3, 4, 5],
        [10**9 + 1, 1, 1, 1],
        DATA[0],
    ],
)
def test_invalid_or_duplicate_input(db, row):
    with pytest.raises(ValueError):
        learn(db, [*DATA, row])
    assert snapshot(db) is None


def test_repetition_stale_snapshot_and_label_leaks(db):
    p = learn(db)
    for source, inputs in ((1, [[14, 3]]), (2, [[8, 2]]), (3, [[4, 4], [4, 4]]), (4, [[7, 3, 2]])):
        with pytest.raises(ValueError):
            predict(db, p, inputs, source)
    with pytest.raises(ValueError):
        act(db, "predict", p["id"], source=2, inputs=[[16, 4]], labels=[4])
    f = predict(db, p, [[16, 4]])
    with pytest.raises(ValueError):
        act(db, "stop", p["id"])
    with pytest.raises(ValueError):
        review(db, f, [[16, 5, 4, 4]])
    with pytest.raises(ValueError):
        act(db, "review", f["id"], rows=[[16, 4, 4, 4]], checked=True, basis="guess")
    r = review(db, f, [[16, 4, 4, 4]])
    with pytest.raises(ValueError):
        review(db, f, [[16, 4, 4, 4]])
    with pytest.raises(ValueError):
        predict(db, r, [[17, 4]])
    with pytest.raises(ValueError):
        predict(db, r, [[16, 4]], 3)


def test_restore_and_engine_drift_cannot_reopen(db, tmp_path, monkeypatch):
    from nivri import quantity_lab as q

    p = learn(db)
    f = predict(db, p, [[12, 3]])
    path = tmp_path / "data"
    export_file(db, path)
    with database() as saved:
        restore_file(saved, path)
        assert snapshot(saved)["state"] == "restored"
        with pytest.raises(ValueError):
            review(saved, f, [[12, 3, 4, 4]])
    monkeypatch.setattr(q, "engine", lambda: "new")
    assert snapshot(db)["state"] == "expired"
    with pytest.raises(ValueError):
        review(db, f, [[12, 3, 4, 4]])


def test_worker_receives_only_inputs_and_fixed_program(db, monkeypatch):
    from nivri import quantity_lab as q

    p = learn(db)
    run = subprocess.run

    def witness(args, **kw):
        assert args == [sys.executable, "-I", "-B", "-S", str(q.WORKER)]
        assert set(kw["env"]) <= {"SystemRoot", "WINDIR"}
        assert not os.listdir(kw["cwd"])
        assert json.loads(kw["input"]) == dict(program=[["exact", "A", "B"], ""], inputs=[[37, 9]])
        raise subprocess.TimeoutExpired(args, 3)

    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", witness)
        assert predict(db, p, [[37, 9]])["state"] == "unsupported"
    assert snapshot(db)["cause"] == "timeout"
    assert snapshot(db)["closed"]
    assert subprocess.run is run
    with pytest.raises(ValueError):
        q._run(dict(program=[["shell", "A", "B"], ""], inputs=[[37, 9]]))


def test_refine_failed_material_without_relabelling_or_reusing_it(db):
    p = learn(db, [[27, 3, 9, 9], *DATA[1:]])
    f = predict(db, p, [r[:2] for r in GUARD])
    r = review(db, f, [[a, b, v, y] for a, b, c, v, y in GUARD])
    assert snapshot(db)["missing"] == [row[:2] for row in GUARD]
    with pytest.raises(ValueError):
        act(db, "refine", r["id"], values=[4])
    with pytest.raises(ValueError):
        act(db, "refine", r["id"], values=[4] * len(GUARD), rows=DATA)
    retry = act(db, "refine", r["id"], values=[4] * len(GUARD))
    assert retry["state"] == "ambiguous"
    final = act(db, "probe", retry["id"], rows=[[4, 2, 1, 2, None]])
    assert final["state"] == "frozen"
    with pytest.raises(ValueError):
        predict(db, final, [[12, 3, 5]], 7)
    live = predict(db, final, [[40, 4, 10], [36, 4, 10]], 7)
    assert review(db, live, [[40, 4, 10, 10, 10], [36, 4, 10, 9, None]])["state"] == "reviewed"


def test_minimum_can_transfer_to_read_budget(db):
    plan = learn(db, [[7, 5, 5, 5], [2, 5, 5, 2], [0, 3, 3, 0], [6, 6, 6, 6]])
    assert snapshot(db)["model"]["candidate"] == [["min", "A", "B"], ""]
    result = predict(db, plan, [[1, 100], [40, 40]])
    assert review(db, result, [[1, 100, 100, 1], [40, 40, 40, 40]])["state"] == "reviewed"
