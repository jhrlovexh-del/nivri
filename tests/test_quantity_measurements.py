"""A zero reading is not a unit width. A stopped method only returns as a new hypothesis."""

import json
import subprocess

import pytest
from test_quantity import act, predict, review, snapshot

from nivri import quantity_program as arithmetic
from nivri.service import execute
from nivri.store import database
from nivri.team import setup

TRAIN = [[10, 0, 10, 10], [15, 4, 15, 11], [8, 3, 8, 5]]
LOSS = [[0, 0, 0, None], [30, 2, 30, 28], [9, 0, 9, 9], [7, 4, 7, None], [17, 15, 17, 2]]
CONTEXT = [0, 1, 1, 2, 1]


@pytest.fixture
def db():
    with database() as s:
        setup(s, ["one", "two"])
        yield s


def fit(db):
    return act(db, "fit", source=11, rows=TRAIN, measure=True)


def lose(db):
    plan = fit(db)
    assert snapshot(db)["model"]["candidate"] == [["-", "A", "B"], ""]
    f = predict(db, plan, [r[:2] for r in LOSS], 12)
    assert snapshot(db)["measure"] and "model" not in snapshot(db)
    receipt = review(db, f, LOSS)
    assert receipt["state"] == "regressed"
    assert snapshot(db)["missing"] == [r[:2] for r in LOSS]
    return receipt


def test_measurement_recovery_rechecks_fresh_evidence(db):
    r = lose(db)
    with pytest.raises(ValueError):
        predict(db, r, [[13, 2]], 13)
    for bad in [[], [0] * 4, [False, 1, 1, 2, 1], [-1, 1, 1, 2, 1]]:
        with pytest.raises(ValueError):
            act(db, "refine", r["id"], values=bad)
    fresh = act(db, "refine", r["id"], values=CONTEXT)
    assert fresh["state"] == "frozen"
    assert snapshot(db)["model"]["candidate"] == [["-", "A", "B"], ["C=", 1]]
    # Moving a previously seen pair to a new C must not create a fresh test.
    for rows, src in [([[30, 2, 9]], 13), ([[15, 4, 0]], 13), ([[88, 0, 1]], 12)]:
        with pytest.raises(ValueError):
            predict(db, fresh, rows, src)
    f = predict(db, fresh, [[24, 0, 1], [24, 3, 2], [5, 5, 1], [10, 2, 0]], 13)
    result = review(
        db, f, [[24, 0, 1, 24, 24], [24, 3, 2, 24, None], [5, 5, 1, 5, 0], [10, 2, 0, 10, None]]
    )
    assert result["state"] == "reviewed"
    assert snapshot(db)["counts"] == dict(total=4, old=3, new=0, introduced=0, fixed=3)
    next_batch = predict(db, result, [[10, 6, 1]], 14)
    assert review(db, next_batch, [[10, 6, 1, 10, 10]])["state"] == "regressed"
    assert "missing" not in snapshot(db)


@pytest.mark.parametrize("level", [0, 7, 101, 10**9])
def test_condition_learned_from_readings_not_a_named_tag(level):
    other = [x for x in range(5) if x != level]
    rows = [[a, b, n if n != 1 else level, u, v] for (a, b, u, v), n in zip(LOSS, CONTEXT)]
    rows[0][2] = other[0]
    rows[3][2] = other[1]
    plan = arithmetic.infer(rows, measure=True)
    assert plan["state"] == "frozen"
    assert plan["candidate"] == [["-", "A", "B"], ["C=", level]]
    assert arithmetic.predict(plan["candidate"], [[11, 0, level], [19, 0, other[0]]], measure=True) == [
        11,
        None,
    ]


def test_new_unseen_measurement_can_distinguish_conditions(db):
    r = lose(db)
    new = act(db, "refine", r["id"], values=[4, 6, 6, 4, 6])
    m = snapshot(db)["model"]
    assert new["state"] == "ambiguous"
    a, b, c, *targets = m["probe"]
    assert c not in (4, 6) and targets[0] != targets[1]
    assert {tuple(m[k][1]) for k in ("candidate", "rival")} == {("C=", 6), ("C!=", 4)}
    final = act(db, "probe", new["id"], rows=[[a, b, c, a, None]])
    assert final["state"] == "frozen"
    assert snapshot(db)["model"]["candidate"][1] == ["C=", 6]


@pytest.mark.parametrize("bad", [None, 0, 1, "true", {}, []])
def test_no_implicit_mode_switch(db, bad):
    with pytest.raises(ValueError):
        act(db, "fit", source=11, rows=TRAIN, measure=bad)
    assert snapshot(db) is None


def test_mode_fixed_at_fit_cannot_be_injected_at_prediction_or_review(db):
    with pytest.raises(ValueError):
        act(db, "fit", source=11, rows=TRAIN)
    p = fit(db)
    with pytest.raises(ValueError):
        act(db, "predict", p["id"], source=12, inputs=[[7, 0]], measure=True)
    f = predict(db, p, [[7, 0]], 12)
    with pytest.raises(ValueError):
        act(db, "review", f["id"], rows=[[7, 0, 7, 7]], checked=True, basis="reader", measure=False)
    assert review(db, f, [[7, 0, 7, 7]])["state"] == "reviewed"


def test_worker_does_not_receive_expected_or_history(db, monkeypatch):
    p = fit(db)
    run = subprocess.run

    def watch(args, **options):
        assert json.loads(options["input"]) == dict(
            measure=True, program=[["-", "A", "B"], ""], inputs=[[4, 0]]
        )
        return run(args, **options)

    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", watch)
        f = predict(db, p, [[4, 0]], 12)
    assert f["state"] == "sealed"
    assert review(db, f, [[4, 0, 4, 4]])["state"] == "reviewed"


@pytest.mark.parametrize(
    "guard", [["C=", True], ["C=", -1], ["C!="], ["C>", 2], ["C!=", 10**9 + 1], {"C=": 0}]
)
def test_unrecognised_conditions_fail_closed(guard):
    with pytest.raises(ValueError):
        arithmetic.predict(["A", guard], [[3, 0, 1]], measure=True)
    with pytest.raises(ValueError):
        arithmetic.predict(["A", ["C=", 1]], [[3, 2, 1]])


def test_zero_divisor_still_unsupported_even_if_guard_would_reject(db):
    assert arithmetic.predict([["exact", "A", "B"], ["C=", 1]], [[13, 0, 0]], measure=True) == [
        arithmetic.INVALID
    ]
    p = act(
        db,
        "fit",
        source=16,
        rows=[[9, 3, 3, 3], [8, 2, 4, 4], [5, 2, 2, None], [7, 4, 1, None]],
        measure=True,
    )
    assert predict(db, p, [[3, 0]], 17)["state"] == "unsupported"
    assert snapshot(db)["closed"]
    assert execute(db, dict(op="state"))["quantity_lab"]["closed"]
