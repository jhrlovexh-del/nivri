"""Quizzes are local, per source, independent of the skill/profile ladder."""

from datetime import timedelta

import pytest
from test_continuity import setting
from test_evolution import attempt, owner
from test_model import fixture

from nivri.connect import agent
from nivri.service import state
from nivri.store import database


@pytest.mark.parametrize("helped,wrong", [(False, False), (True, False), (False, True)])
def test_no_credit_for_assistance_or_replay(tmp_path, helped, wrong):
    db, d = fixture(tmp_path)
    with database(db) as s:
        from test_handoff import confirm

        budget = confirm(
            s,
            dict(
                op="budget",
                key="demo",
                expected=d["expected"],
                previous=0,
                minutes=43,
                days=30,
                source="fixture",
            ),
        )["id"]
    with database(db) as s:
        source = attempt(s, d, budget, "private", "今天练 58 分钟。", 58)
        cmd = dict(source=source)
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="lesson_drill", **cmd))
        before = state(s)["practice"]
        exercise = owner(s, "lesson_drill", **cmd)
        assert exercise["id"] == owner(s, "lesson_drill", **cmd)["id"]
        public = state(s)["lessons"][0]["drill"]
        assert set(public) == {"id", "question"} and "private" not in public["question"]
        private = s.by_id("lesson_drill", exercise["id"])
        assert private["question"] == public["question"]
        response = dict(
            source=source, drill=public["id"], minutes=private["expected"] + int(wrong), assisted=helped
        )
        with pytest.raises(ValueError):
            owner(s, "lesson_answer", **dict(response, assisted=1))
        owner(s, "lesson_answer", **response)
        with pytest.raises(ValueError):
            owner(s, "lesson_answer", **response)
        summary = state(s)["lessons"][0]["drill"]
        assert summary["correct"] == (not wrong)
        assert summary["assisted"] == helped
        assert (
            not summary["due"]
            and summary["attempts"] == 1
            and summary["independent"] == int(not wrong and not helped)
        )
        assert state(s)["practice"] == before
        with pytest.raises(ValueError):
            owner(s, "lesson_drill", **cmd)
        clock = s.now
    with database(db, now=clock + timedelta(days=1)) as s:
        assert state(s)["lessons"][0]["drill"]["due"] == (helped or wrong)
    with database(db, now=clock + timedelta(days=7)) as s:
        nxt = owner(s, "lesson_drill", **cmd)
        assert nxt["id"] != exercise["id"]
        assert state(s)["lessons"][0]["drill"]["question"] != public["question"]
    setting(db, d, 27, budget)
    with database(db) as s:
        with pytest.raises(ValueError):
            owner(s, "lesson_answer", **dict(response, drill=nxt["id"]))
