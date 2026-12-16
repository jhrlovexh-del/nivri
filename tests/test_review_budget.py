"""A reported limit is an equality. Planned minutes are bounded from above."""

import pytest
from test_continuity import lesson, setting
from test_handoff import confirm, request
from test_model import fixture

from nivri.connect import agent
from nivri.handoff import live
from nivri.owner import OwnerChanges
from nivri.store import database


def task(tmp_path, answer):
    db, d = fixture(tmp_path)
    budget = setting(db, d, 43, setting(db, d, 17))
    with database(db) as s:
        private = lesson(s)
    change = request(db, d, [budget, private])
    with database(db) as s:
        job = confirm(s, change)["id"]
        mail = agent(s, 1, dict(op="handoff_claim", job=job))
        assert "83 ms" in mail["message"]
        agent(s, 1, dict(op="handoff_reply", job=job, claim=mail["claim"], text=answer, result="done"))
    return db, d, budget, private, job


def approve(s, job, **numbers):
    mail = agent(s, 2, dict(op="handoff_claim", job=job))
    cmd = dict(
        op="handoff_reply",
        job=job,
        claim=mail["claim"],
        result="pass",
        text="claimed pass",
        counterexample="check units",
        **numbers,
    )
    agent(s, 2, cmd)
    assert agent(s, 2, cmd)["duplicate"]
    return mail["message"]


def test_same_wrong_reply_requires_independent_budget(tmp_path):
    db, _, budget, private, author = task(tmp_path, "每日上限为 17 分钟。")
    with database(db) as s:
        review = dict(op="handoff_review", job=author, reviewer=2)
        first = confirm(s, review)["id"]
        m = approve(s, first)
        assert "43 分钟" not in m and "83 ms" not in m
        assert live(s, first)["status"] == "unknown"
        gate = OwnerChanges()
        with pytest.raises(ValueError):
            gate.action(s, "personal", dict(op="handoff_accept", job=first))
        with pytest.raises(ValueError):
            confirm(s, dict(review, job=first, budget_id=private))
        second = confirm(s, dict(review, job=first, budget_id=budget))["id"]
        message = approve(s, second, stated_limit=17)
        assert "43 分钟" in message and "83 ms" not in message
        row = live(s, second)
        assert row["parent"] == author and row["status"] == "fail"
        assert row["reply"]["result"] == "pass" and row["budget_check"] == "wrong_limit"
        with pytest.raises(ValueError):
            gate.action(s, "personal", dict(op="handoff_accept", job=second))


@pytest.mark.parametrize(
    "value,expected", [(17, "pass"), (43, "pass"), (45, "fail"), (None, "unknown")]
)
def test_shorter_plan_is_not_wrong_budget(tmp_path, value, expected):
    db, d, budget, _, author = task(tmp_path, f"安排 {value} 分钟。" if value else "未提到时间")
    with database(db) as s:
        r = confirm(s, dict(op="handoff_review", job=author, reviewer=2, budget_id=budget))["id"]
        approve(s, r, **({"planned_minutes": value} if value is not None else {}))
        assert live(s, r)["status"] == expected
    setting(db, d, 21, budget)
    with database(db) as s:
        assert live(s, r)["status"] == "stale"
        with pytest.raises(ValueError):
            OwnerChanges().action(s, "personal", dict(op="handoff_accept", job=r))


def test_reviewer_switch_and_withdrawal_block_reuse(tmp_path):
    db, _, budget, _, author = task(tmp_path, "每日上限为 43 分钟。")
    with database(db) as s:
        gate = OwnerChanges()
        change = dict(op="handoff_review", job=author, reviewer=2, budget_id=budget)
        pre = gate.action(s, "personal", dict(op="owner_preview", change=change))
        with pytest.raises(ValueError):
            gate.action(
                s,
                "personal",
                dict(op="owner_confirm", change=dict(change, reviewer=1), permit=pre["permit"]),
            )
        r = confirm(s, change)["id"]
        msg = agent(s, 2, dict(op="handoff_claim", job=r))
        gate.action(s, "personal", dict(op="handoff_stop", job=r))
        with pytest.raises(ValueError):
            agent(
                s,
                2,
                dict(
                    op="handoff_reply",
                    job=r,
                    claim=msg["claim"],
                    result="pass",
                    text="ok",
                    counterexample="none",
                    stated_limit=43,
                ),
            )
