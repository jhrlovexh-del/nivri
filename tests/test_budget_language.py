"""Short colloquial tasks, score units and dates in student projects."""

import pytest
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture

from nivri.budget_review import review_budget
from nivri.handoff import live
from nivri.store import database


@pytest.mark.parametrize(
    "raw",
    [
        "校赛得了90分。",
        "滤波器增益为 6 分贝。",
        "本题满分 100 分。",
        "成绩提高了8分。",
        "时间复杂度是 n 的二分之一次方。",
        "信噪比提高三分贝。",
        "每题10分。",
    ],
)
def test_unrelated_scores_and_units_need_no_budget(tmp_path, raw):
    db, d = fixture(tmp_path)
    with database(db) as s:
        a = confirm(s, draft(d))["id"]
        complete(s, a, text=raw)
        r = confirm(s, dict(op="handoff_review", job=a, reviewer=2))["id"]
        complete(s, r, n=2, result="pass", counterexample="different input")
        assert live(s, r)["status"] == "pass" and live(s, r)["budget_review"] is None


@pytest.mark.parametrize(
    ("raw", "limit", "peak"),
    [
        ("今天先练20分钟，明早复习30分钟。", None, 30),
        ("今晚练20分钟，明晚再读30分钟。", None, 30),
        ("今早练20分钟，今天再练30分钟。", None, 50),
        ("明晚练20分钟，明天再练30分钟。", None, 50),
        ("每题10分，今天训练30分钟。", None, 30),
        ("本题满分100分，今天练50分。", None, 50),
        ("今儿我只有半个小时，先练二十分钟。", 30, 20),
        ("时间预算已经由十七分钟改到四十三分钟。", 43, None),
        ("每日上限由17分钟改到43分钟。今天做30分钟。", 43, 30),
        ("今天只练 17 分钟。", None, 17),
    ],
)
def test_spoken_time_separates_limits_from_work(raw, limit, peak):
    report = review_budget(raw, dict(planned_minutes=peak, stated_limit=limit), 43)
    assert (report["stated_limit"], report["planned_minutes"]) == (limit, peak)
    expected = (
        "wrong_limit"
        if limit and limit != 43
        else "over_budget"
        if peak and peak > 43
        else "consistent"
    )
    assert report["check"] == expected
    assert all(raw[r["start"] : r["end"]] == r["text"] for r in report["spans"])


@pytest.mark.parametrize(
    "raw",
    [
        "今晚我就剩半小时，先读 25 分钟。",
        "今天剩下十分钟，先练十分钟。",
        "今天训练 30 分钟，隔天做 25 分钟。",
    ],
)
def test_remainder_or_uncertain_dates_cannot_be_used_as_daily_authority(raw):
    report = review_budget(raw, dict(planned_minutes=25), 43)
    assert report["check"] == "ambiguous"
    assert report["stated_limit"] is None
