"""Daily language and the independent clock for opt-in retests."""

from datetime import timedelta

import pytest
from test_evolution import attempt, owner
from test_handoff import confirm
from test_model import fixture

from nivri.budget_review import review_budget
from nivri.handoff import live
from nivri.service import state
from nivri.store import database, encode


@pytest.mark.parametrize("duration", ["半个钟头", "半个小时", "30 分钟", "半钟头", "半个 钟头"])
def test_daily_peak(tmp_path, duration):
    db, d = fixture(tmp_path)
    with database(db) as s:
        budget = confirm(
            s,
            dict(
                op="budget",
                key="demo",
                expected=d["expected"],
                previous=0,
                minutes=43,
                days=7,
                source="fixture",
            ),
        )["id"]
        source = attempt(s, d, budget, "check", f"今天练20分钟，再练{duration}。", 20)
        job = live(s, source)
        assert job["status"] == "fail" and job["budget_check"] == "over_budget"
        assert job["budget_review"]["planned_minutes"] == 50
        with pytest.raises(ValueError):
            owner(s, "handoff_accept", job=source)
        raw = f"今天练20分钟，明天练{duration}。"
        check = review_budget(raw, dict(planned_minutes=30), 43)
        assert check["check"] == "consistent" and check["planned_minutes"] == 30
        assert all(raw[x["start"] : x["end"]] == x["text"] for x in check["spans"])


@pytest.mark.parametrize("days", [7, 30])
def test_due_even_when_permission_expires(tmp_path, days):
    db, d = fixture(tmp_path)
    with database(db) as s:
        budget = confirm(
            s,
            dict(
                op="budget",
                key="demo",
                expected=d["expected"],
                previous=0,
                minutes=43,
                days=days,
                source="private source",
            ),
        )["id"]
        src = attempt(s, d, budget, "private task", "今天练58分钟。", 58)
        question = owner(s, "lesson_drill", source=src)
        old = s.by_id("lesson_drill", question["id"])
        owner(s, "lesson_answer", source=src, drill=old["id"], minutes=old["expected"], assisted=False)
        clock = s.now
    with database(db, now=clock + timedelta(days=7, minutes=1)) as s:
        (lesson,) = state(s)["lessons"]
        assert lesson["drill"]["due"]
        if days == 7:
            assert lesson["practice_only"] and not lesson["enabled"] and not lesson["budget"]
            assert "private" not in encode(lesson)
            assert live(s, src)["status"] == "stale"
            with pytest.raises(ValueError):
                owner(s, "lesson_switch", source=src, enabled=True, expected=0)
        new = owner(s, "lesson_drill", source=src)
        again = s.by_id("lesson_drill", new["id"])
        assert again["question"] != old["question"] and "private" not in again["question"]
        assert new["id"] == owner(s, "lesson_drill", source=src)["id"]
        owner(s, "lesson_answer", source=src, drill=new["id"], minutes=again["expected"], assisted=True)
        assert state(s)["lessons"][0]["drill"]["independent"] == 1
        assert not state(s)["practice"]
        if days == 7:
            assert live(s, src)["status"] == "stale"
