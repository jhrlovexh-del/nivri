"""Lessons use live receipts and never transfer the source text into a new task."""

import pytest
from test_continuity import setting
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture
from test_review_budget import approve

from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.service import state
from nivri.store import database


def owner(s, op, **kw):
    return OwnerChanges().action(s, "personal", dict(op=op, **kw))


def attempt(s, d, budget, msg, answer, minutes, lesson=None):
    change = dict(draft(d), message=msg, memory_ids=[budget])
    if lesson:
        change["lesson"] = lesson
    auth = confirm(s, change)["id"]
    complete(s, auth, text=answer)
    review = confirm(s, dict(op="handoff_review", job=auth, reviewer=2, budget_id=budget))["id"]
    approve(s, review, planned_minutes=minutes)
    return review


def test_recurrence_suspends_trial_and_expired_source_retires_it(tmp_path):
    db, d = fixture(tmp_path)
    budget = setting(db, d, 43)
    with database(db) as s:
        source = attempt(s, d, budget, "Private A", "今天采集 25 分钟，再分析 25 分钟。", 25)
        before = s.conn.total_changes
        snap = state(s)
        (lesson,) = snap["lessons"]
        assert lesson["source"] == source and lesson["code"] == "sum"
        assert lesson["enabled"] and lesson["wins"] == 0 and lesson["used"] == 0
        assert state(s)["lessons"] == snap["lessons"] and s.conn.total_changes == before
        base = dict(draft(d), lesson=source, memory_ids=[budget], message="Check B")
        for extra in [
            dict(memory_ids=[]),
            dict(lesson=True),
            dict(lesson=source + 1),
            dict(lesson={"text": "inject"}),
        ]:
            with pytest.raises(ValueError):
                confirm(s, dict(base, **extra))
        ready = OwnerChanges()
        view = ready.action(s, "personal", dict(op="owner_preview", change=base))
        assert "同一天" in view["view"]["message"]
        assert all(
            x not in view["view"]["message"] for x in ["Private A", "采集", "25 分钟", "claimed pass"]
        )
        owner(s, "lesson_switch", source=source, enabled=False, expected=lesson["revision"])
        with pytest.raises(ValueError):
            ready.action(s, "personal", dict(op="owner_confirm", permit=view["permit"], change=base))
        with pytest.raises(ValueError):
            confirm(s, base)
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="lesson_switch", source=source, enabled=True))
        (paused,) = state(s)["lessons"]
        assert not paused["enabled"]
        with pytest.raises(ValueError):
            owner(s, "lesson_switch", source=source, enabled=True, expected=lesson["revision"])
        owner(s, "lesson_switch", source=source, enabled=True, expected=paused["revision"])
        clean = attempt(s, d, budget, "Check B", "今天练 17 分钟。", 17, source)
        assert state(s)["lessons"][0]["wins"] == 0
        owner(s, "handoff_accept", job=clean)
        (fixed,) = state(s)["lessons"]
        assert fixed["wins"] == 1 and fixed["used"] == 1 and fixed["recurrences"] == 0
        attempt(s, d, budget, "Check C", "今天练 55 分钟。", 55, source)
        (after,) = state(s)["lessons"]
        assert after["recurrences"] == 1 and after["used"] == 2 and not after["enabled"]
        with pytest.raises(ValueError):
            confirm(s, dict(base, message="Check D"))
    setting(db, d, 28, budget)
    with database(db) as s:
        assert not state(s)["lessons"]
        with pytest.raises(ValueError):
            confirm(s, base)


def test_unresolved_submission_is_never_automatic_learning(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        author = confirm(s, draft(d))["id"]
        complete(s, author, text="private material")
        assert not state(s)["lessons"]
        review = confirm(s, dict(op="handoff_review", job=author, reviewer=2))["id"]
        complete(
            s, review, n=2, result="fail", text="disagree", counterexample="private counterexample"
        )
        (lesson,) = state(s)["lessons"]
        assert lesson["code"] == "test" and "private" not in str(lesson)
        job = confirm(s, dict(draft(d), lesson=lesson["source"], message="Another"))["id"]
        msg = agent(s, 1, dict(op="handoff_claim", job=job))["message"]
        assert "反例" in msg and "private" not in msg
        owner(s, "handoff_stop", job=job)
        assert state(s)["lessons"][0]["used"] == 0


def test_review_hint_stays_on_review_and_never_selects_memory(tmp_path):
    db, d = fixture(tmp_path)
    budget = setting(db, d, 43)
    with database(db) as s:
        author = confirm(s, dict(draft(d), memory_ids=[budget]))["id"]
        complete(s, author, text="今天练 17 分钟。")
        ask = dict(op="handoff_review", job=author, reviewer=2)
        first = confirm(s, ask)["id"]
        approve(s, first)
        (hint,) = state(s)["lessons"]
        assert hint["review"] and hint["code"] == "basis"
        with pytest.raises(ValueError):
            confirm(s, dict(ask, job=first, lesson=first))
        with pytest.raises(ValueError):
            confirm(s, dict(draft(d), message="Another", memory_ids=[budget], lesson=first))
        nxt = confirm(s, dict(ask, job=first, lesson=first, budget_id=budget))["id"]
        assert "本次核对提示" in approve(s, nxt, planned_minutes=17)
        owner(s, "handoff_accept", job=nxt)
        stats = state(s)["lessons"][0]
        assert stats["wins"] == 0 and stats["repairs"] == 1


def test_original_law_quotation_is_not_a_training_session(tmp_path):
    db, d = fixture(tmp_path)
    budget = setting(db, d, 30)
    quote = "A match lasts for two equal halves of 45 minutes"
    prompt = f"根据以下规则给出今天的练习计划。\n{quote}, which may only be reduced if agreed."
    answer = f"题面引用：“{quote}”。今天练习20分钟。"
    with database(db) as s:
        review = attempt(s, d, budget, prompt, answer, 20)
        snap = state(s)
        row = next(r for r in snap["handoffs"] if r["id"] == review)
        assert row["status"] == "unknown"
        assert not snap["lessons"]
        report = row["budget_review"]
        assert report["check"] == "citation_review"
        assert report["planned_minutes"] is None
        assert report["reviewer"]["planned_minutes"] == 20
        assert "第 2 行" in " ".join(report["reasons"])
        assert "超" not in " ".join(report["reasons"])
        assert all(answer[r["start"] : r["end"]] == r["text"] for r in report["spans"])
        with pytest.raises(ValueError):
            owner(s, "handoff_accept", job=review)


@pytest.mark.parametrize(
    "excerpt",
    [
        "The time limit is longer than 20 hours.",
        "The user is warned before time expires and given at least 20 seconds to extend the time limit with a simple action",
    ],
)
def test_accessibility_quotation_does_not_become_work_or_a_lesson(tmp_path, excerpt):
    db, d = fixture(tmp_path)
    budget = setting(db, d, 30)
    prompt = f"区分规则和今天的安排。\n{excerpt}"
    answer = f"📖 原文如下。\r\n   > {excerpt}\r\n\r\n今天校对 12 分钟。"
    with database(db) as s:
        review = attempt(s, d, budget, prompt, answer, 12)
        snap = state(s)
        row = next(r for r in snap["handoffs"] if r["id"] == review)
        assert row["status"] == "unknown" and not snap["lessons"]
        report = row["budget_review"]
        assert report["check"] == "citation_review"
        assert "第 2 行" in report["reasons"][0]
        assert report["planned_minutes"] is None and report["reviewer"]["planned_minutes"] == 12
        assert all(answer[r["start"] : r["end"]] == r["text"] for r in report["spans"])
        with pytest.raises(ValueError):
            owner(s, "handoff_accept", job=review)
