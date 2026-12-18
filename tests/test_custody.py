"""Exam custody and scheduler evidence stay on the local side."""

from datetime import timedelta

import pytest

from nivri.connect import agent
from nivri.service import execute, state
from nivri.store import database, encode
from nivri.team import setup, tick


def paper(s, **kw):
    return execute(s, dict(op="exam", role=1, version="b", holdout=True) | kw)


def test_reserve_reopen_release_failure_and_baseline(tmp_path):
    db = tmp_path / "test.sqlite3"
    with database(db) as s:
        setup(s, ["A", "B"])
        first = paper(s, holdout=False, version="a")
        base = dict(
            op="grade",
            role=1,
            key=first["key"],
            answers=["?"],
            seconds=5,
            cost_milli=0,
            repeats=0,
            fit=1,
            receipt="sample",
        )
        execute(s, base)
        hold = paper(s)
        key = hold["key"]
        prompt = s.last("exam", key)["question"]
        assert prompt not in encode(hold) and prompt not in encode(state(s))
        with pytest.raises(ValueError):
            execute(s, dict(base, key=key))
    with database(db) as s:
        open_exam = dict(op="exam_open", role=1, key=key)
        assert prompt not in encode(state(s)) and state(s)["reserved"][0]["key"] == key
        with pytest.raises(ValueError):
            agent(s, 1, open_exam)
        with pytest.raises(ValueError):
            execute(s, dict(open_exam, role=2))
        assert execute(s, open_exam)["question"] == prompt and not state(s)["reserved"]
        with pytest.raises(ValueError):
            execute(s, open_exam)
        command = dict(
            op="exam_failure", role=1, key=key, receipt="no reply", seconds=120, cost_milli=0
        )
        execute(s, command)
        for again in (dict(base, key=key), command):
            with pytest.raises(ValueError):
                execute(s, again)
        view = state(s)
        assert not view["exams"] and len(view["grades"]) == 1
        a, b = view["exam_counts"]
        assert a["issued"] == a["graded"] == 1 and a["pool"] == "practice"
        assert b["issued"] == b["failed"] == 1 and b["pool"] == "holdout"
        assert not b["graded"] and b["seconds"] == 120 and b["cost_milli"] == 0
        assert "expected" not in encode(view["exam_counts"])


def test_previously_seen_questions_are_not_holdouts(monkeypatch):
    with database() as s:
        setup(s, ["A", "B"])
        monkeypatch.setattr("nivri.exams.make", lambda lens: ("identical trial", ["a", "b"]))
        paper(s, holdout=False)
        with pytest.raises(ValueError):
            paper(s)
        with pytest.raises(ValueError):
            paper(s, holdout="true")


def test_scheduler_clock_gaps_not_backfilled_as_runs(tmp_path):
    db = tmp_path / "test.sqlite3"
    with database(db) as s:
        setup(s, ["A"])
        now = s.now
        assert not tick(s)["created"] and not tick(s)["created"]
        first = state(s)["inspection"]
        assert first["silent"] and first["missed_days"] == 0 and len(list(s.get("inspection"))) == 1
    with database(db, now=now + timedelta(days=9)) as s:
        assert tick(s)["created"] == 2
        assert not tick(s)["created"]
        second = state(s)["inspection"]
        assert second["missed_days"] == 8 and second["created"] == 2 and not second["silent"]
        execute(
            s,
            dict(
                op="reflect",
                role=1,
                period="daily",
                observation="steady",
                evidence="log",
                next_check="tomorrow",
            ),
        )
        assert len(list(s.get("inspection"))) == 2
        assert s.last("reflect", "1.daily")
