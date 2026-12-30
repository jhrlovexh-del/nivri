"""Freeze a single learned check before drawing the disjoint challenge."""

from copy import deepcopy

import pytest

from nivri import check_search as cs
from nivri.store import digest


def closed_cases():
    return [
        cs.shape(
            kind,
            a,
            (a + 10 if kind == 1 else 0 if kind == 2 else b),
            b if kind in (1, 3, 5) else 0,
            0,
            None,
        )
        for kind in range(6)
        for a, b in ((23, 4), (29, 7))
    ]


def test_separate_then_freeze_and_judge_without_sending_keys(monkeypatch):
    records = closed_cases()
    excluded = {cs.bc.identity(c) for c in records}
    original = cs.isolate
    sent = []

    def spy(request):
        sent.append(request)
        return original(request)

    monkeypatch.setattr(cs, "isolate", spy)
    lock = cs.learn(records, excluded, "initial")
    assert lock["state"] == "unique" and 1 <= len(lock["examples"]) <= 16
    assert max(lock["before"]) > 1 and lock["after"] == [1] * 11
    assert all(len(row) == 4 for row in sent[0]["pool"])
    assert sent[-1]["op"] == "fit"
    seal = digest(lock)
    tests = cs.unseen("test-1", excluded)
    assert len(tests) == 96 and not {cs.bc.identity(c) for c in tests}.intersection(excluded)
    assert (
        len(
            {
                (
                    row["kind"],
                    row["op"],
                    None if row["cutoff"] is None else row["cutoff"] - cs.checked(row)[6],
                )
                for row in tests
            }
        )
        == 96
    )
    score = cs.judge(lock, seal, "test-1", excluded)
    assert score["passed"] and score["calls"] == 0 and score["answers"] == score["reference"]
    assert sent[-1]["op"] == "run" and all(len(row) == 6 for row in sent[-1]["rows"])
    assert score == cs.judge(lock, seal, "test-1", excluded)
    other = deepcopy(lock)
    other["program"]["direction"][0] = 1
    with pytest.raises(ValueError):
        cs.judge(other, seal, "test-1", excluded)
    verdict = cs.judge(other, digest(other), "test-1", excluded)
    assert not verdict["passed"] and len(verdict["failed"]) == 6
    other = deepcopy(lock)
    other["program"]["missing"] = 1
    assert len(cs.judge(other, digest(other), "test-1", excluded)["failed"]) == 24


def test_no_guess_when_probes_cannot_separate_or_evidence_was_reused(monkeypatch):
    rows = closed_cases()
    with pytest.raises(ValueError):
        cs.learn(rows[:6] * 2, set(), "reused")
    monkeypatch.setattr(cs, "probes", lambda rows, used, seed: (cs.cp.fit(rows, []), []))
    unready = cs.learn(rows, set(), "no-observation")
    assert not unready["program"] and unready["state"] == "ambiguous"
    with pytest.raises(ValueError):
        cs.judge(unready, digest(unready), "test-1", set())


def test_probation_is_lost_when_worker_or_labeler_changes(monkeypatch):
    rows = closed_cases()
    ready = cs.learn(rows, set(), "visible")
    monkeypatch.setattr(cs, "engine", lambda: "other")
    with pytest.raises(ValueError):
        cs.judge(ready, digest(ready), "test-1", set())
