"""PyPA version order as target. Times are synthetic, never a speed measurement."""

import pytest

from nivri.service import execute, state
from nivri.store import database
from nivri.team import setup


def trial(**changes):
    return dict(
        dict(
            op="experiment",
            role=1,
            key="versions",
            candidate="sort -V",
            baseline="sort",
            sample="PyPA three pairs",
            metric="wrong pairs",
            source="PyPA ordering",
            risk="order",
            rollback="restore",
            old_ms=20,
            new_ms=10,
            old_errors=1,
            new_errors=1,
            cases=3,
            safe=True,
        ),
        **changes,
    )


def decide(s, row, choice="adopt"):
    return execute(
        s,
        dict(
            op="adoption",
            role=1,
            key="versions",
            choice=choice,
            experiment=row["id"],
            authority="owner",
            evidence="comparison",
            followup="next use",
        ),
    )


def test_shifted_failures():
    with database() as s:
        setup(s, ["A"])
        row = execute(s, trial(old_failed_cases=[1], new_failed_cases=[2]))
        assert row["decision"] == "reject"
        assert row["added_failures"] == [2]
        with pytest.raises(ValueError):
            decide(s, row)


@pytest.mark.parametrize(
    "changes,expected",
    [
        ({}, "hold"),
        (dict(old_failed_cases=[1]), "hold"),
        (dict(new_failed_cases=[1]), "hold"),
        (dict(old_failed_cases=[1], new_failed_cases=[1]), "pilot"),
        (dict(old_errors=2, old_failed_cases=[2, 1], new_failed_cases=[1], new_ms=20), "pilot"),
        (dict(old_errors=2, old_failed_cases=[2, 1], new_failed_cases=[3]), "reject"),
        (dict(new_errors=0), "pilot"),
        (dict(new_errors=0, cases=2), "hold"),
        (dict(new_errors=0, new_ms=21), "hold"),
        (dict(new_errors=0, safe=False), "reject"),
        (dict(old_errors=0), "reject"),
    ],
)
def test_decisions(changes, expected):
    with database() as s:
        setup(s, ["A"])
        row = execute(s, trial(**changes))
        assert row["decision"] == expected == state(s)["experiments"][0]["decision"]
        if expected == "pilot":
            decide(s, row)
        else:
            with pytest.raises(ValueError):
                decide(s, row)


@pytest.mark.parametrize("value", [None, False, 1, "1", [True], [1.0], [0], [4], [], [1, 2], [[1]]])
def test_bad_positions(value):
    with database() as s:
        setup(s, ["A"])
        with pytest.raises(ValueError):
            execute(s, trial(new_failed_cases=value))
        with pytest.raises(ValueError):
            execute(s, trial(old_errors=2, old_failed_cases=[1, 1]))
        assert not list(s.get("experiment"))


def test_legacy_advice_preserves_history():
    with database() as s:
        setup(s, ["A"])
        data = trial()
        for name in ("op", "key", "safe"):
            del data[name]
        row = s.put("experiment", "versions", decision="pilot", **data)
        view = state(s)["experiments"][0]
        assert view["decision"] == "hold" and view["recorded_decision"] == "pilot"
        with pytest.raises(ValueError):
            decide(s, row)
        decide(s, row, "decline")
        decide(s, row, "revert")
        assert s.last("experiment", "versions")["decision"] == "pilot"
