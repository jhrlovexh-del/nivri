"""A reported limit is an equality. Planned minutes are bounded from above."""

import pytest
from test_continuity import lesson, setting
from test_handoff import complete, confirm, request
from test_model import fixture

from nivri.connect import agent
from nivri.handoff import live, rows
from nivri.owner import OwnerChanges
from nivri.store import database, export_file, restore_file
from nivri.team import resolve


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


@pytest.mark.parametrize(
    "answer, labels, expected, reason",
    [
        ("今天采集 25 分钟，再分析 25 分钟。", {"planned_minutes": 25}, "fail", "over_budget"),
        ("今天采集 25 分钟，再分析 25 分钟。", {"stated_limit": 43}, "fail", "over_budget"),
        ("本人确认的每日上限是17分钟。", {"planned_minutes": 17}, "fail", "wrong_limit"),
        ("今天只练17分钟。", {"planned_minutes": 17}, "pass", "consistent"),
        (
            "不采用之前的 60 分钟。今天练 17 分钟。",
            {"planned_minutes": 60},
            "unknown",
            "annotation_mismatch",
        ),
    ],
)
def test_author_text_can_disprove_pass(tmp_path, answer, labels, expected, reason):
    db, _, budget, _, author = task(tmp_path, answer)
    with database(db) as s:
        review = confirm(s, dict(op="handoff_review", job=author, reviewer=2, budget_id=budget))["id"]
        approve(s, review, **labels)
        row = live(s, review)
        assert row["status"] == expected
        assert row["budget_check"] == reason
        assert row["reply"]["result"] == "pass"
        if expected != "pass":
            with pytest.raises(ValueError):
                OwnerChanges().action(s, "personal", dict(op="handoff_accept", job=review))


def test_relabel_from_original_after_excluded_proposal(tmp_path):
    answer = "不采用之前的 60 分钟。今天练 17 分钟。"
    db, _, budget, _, author = task(tmp_path, answer)
    with database(db) as s:
        change = dict(op="handoff_review", job=author, reviewer=2, budget_id=budget)
        first = confirm(s, change)["id"]
        approve(s, first, planned_minutes=60)
        original = live(s, first)
        proof = original["budget_review"]
        assert proof["minutes"] == 43 and proof["planned_minutes"] == 17
        assert proof["reviewer"]["planned_minutes"] == 60
        assert [(r["kind"], r["minutes"]) for r in proof["spans"]] == [("excluded", 60), ("plan", 17)]
        assert "不采用" in proof["spans"][0]["text"] and any("60" in why for why in proof["reasons"])
        second = confirm(s, dict(change, job=first))["id"]
        packet = approve(s, second, planned_minutes=17)
        assert answer in packet and "claimed pass" not in packet and "83 ms" not in packet
        assert rows(s)[-2]["reply"] == original["reply"]
        assert live(s, second)["status"] == "pass"
        gate = OwnerChanges()
        with pytest.raises(ValueError):
            gate.action(s, "personal", dict(op="handoff_accept", job=first))
        gate.action(s, "personal", dict(op="handoff_accept", job=second))
        assert gate.action(s, "personal", dict(op="handoff_reuse", job=second)) == {"text": answer}


@pytest.mark.parametrize(
    "answer, expected",
    [("今天用 17 分钟。", "unknown"), ("每日上限未知。", "unknown"), ("未安排实验。", "pass")],
)
def test_no_owner_budget_cannot_verify_time(tmp_path, answer, expected):
    db, d = fixture(tmp_path)
    change = request(db, d)
    with database(db) as s:
        author = confirm(s, change)["id"]
        complete(s, author, text=answer)
        review = confirm(s, dict(op="handoff_review", job=author, reviewer=2))["id"]
        approve(s, review)
        row = live(s, review)
        assert row["status"] == expected
        if expected == "unknown":
            assert row["budget_check"] == "withheld" and row["budget_review"]["minutes"] is None
            with pytest.raises(ValueError):
                OwnerChanges().action(s, "personal", dict(op="handoff_accept", job=review))
        else:
            assert row["budget_review"] is None


def test_recheck_legacy_approval_even_after_restore(tmp_path):
    db, _, budget, _, author = task(tmp_path, "今天采集 25 分钟，再分析 25 分钟。")
    with database(db) as s:
        review = confirm(s, dict(op="handoff_review", job=author, reviewer=2, budget_id=budget))["id"]
        approve(s, review, planned_minutes=25)
        # Reproduce the v0.12 approval and closed inbox notice, without patching the new gate.
        row = live(s, review)
        old = s.put("handoff_accept", str(review), receipt=row["reply"]["id"], parent=author)
        resolve(s, 1, row["ticket"], "v0.12")
        export_file(s, tmp_path / "backup")
    with database(tmp_path / "restored") as s:
        restore_file(s, tmp_path / "backup")
        row = live(s, review)
        assert row["accepted"] == old["id"] and row["reply"]["planned_minutes"] == 25
        assert row["status"] == "fail" and row["budget_review"]["planned_minutes"] == 50
        for op in ("handoff_accept", "handoff_reuse"):
            with pytest.raises(ValueError):
                OwnerChanges().action(s, "personal", dict(op=op, job=review))


@pytest.mark.parametrize("changed", ["author", "review"])
def test_historical_acceptance_cannot_transfer_to_a_different_receipt(tmp_path, changed):
    db, _, budget, _, author = task(tmp_path, "今天练 17 分钟。")
    with database(db) as s:
        review = confirm(s, dict(op="handoff_review", job=author, reviewer=2, budget_id=budget))["id"]
        approve(s, review, planned_minutes=17)
        gate = OwnerChanges()
        proof = gate.action(s, "personal", dict(op="handoff_accept", job=review))
        # A second historical receipt can have the same valid numbers but a different deliverable.
        if changed == "author":
            s.put("handoff_reply", str(author), result="done", text="替换项目。今天采集 17 分钟。")
        else:
            s.put("handoff_reply", str(review), result="pass", text="换了结论", planned_minutes=17)
        row = live(s, review)
        assert row["accepted"] == proof["id"] and row["status"] == "stale"
        with pytest.raises(ValueError):
            gate.action(s, "personal", dict(op="handoff_reuse", job=review))
