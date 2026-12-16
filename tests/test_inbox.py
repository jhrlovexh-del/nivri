"""The queue follows project receipts, including the previous release's entries."""

import pytest

from nivri.demo import seed
from nivri.service import execute, state
from nivri.store import database
from nivri.team import context, pending


def signals(s, kind="pending"):
    return [x for x in state(s)[kind] if x["subject"] == "field"]


def review(s, result="pass", role=2):
    p = s.last("project", "field")
    return execute(
        s,
        dict(
            op="review",
            role=role,
            key="field",
            expected=p["id"],
            version=p["version"],
            claim="data",
            proof="receipt",
            counterexample="dropout",
            result=result,
        ),
    )


def move(s, stage, version="v1"):
    p = s.last("project", "field")
    return execute(
        s,
        dict(
            op="advance",
            role=4,
            key="field",
            expected=p["id"],
            stage=stage,
            version=version,
            proof="log",
            reason="new input",
            artifact="result",
            selfcheck="unit test",
            assumption="complete data",
            unknowns="sampling",
            failure_case="no reply",
        ),
    )


def test_review_lifecycle():
    with database() as s:
        seed(s)
        (task,) = signals(s)
        with pytest.raises(ValueError):
            review(s, role=4)
        assert signals(s) == [task]
        receipt = review(s)
        assert len(signals(s)) == 1
        assert not any(t["id"] == task["id"] for t in context(s, 3)["inbox"])
        (done,) = signals(s, "archive")
        assert done["closed_by"] == receipt["id"] and done["reason"] == "已登记复核"
        move(s, 6)
        assert not signals(s)
        assert {x["reason"] for x in signals(s, "archive")} == {"已登记复核", "已交付"}
        assert len(list(s.get("review"))) == 1
        assert len(pending(s)) == 2


def test_failed_round_is_not_a_pass():
    with database() as s:
        seed(s)
        review(s, "fail")
        with pytest.raises(ValueError):
            move(s, 6)
        assert len(signals(s)) == 1 and signals(s)[0]["urgent"]
        review(s, "unknown")
        assert len(signals(s)) == 1 and not signals(s)[0]["urgent"]
        assert signals(s, "archive")[0]["reason"] == "已有更新的复核"
        move(s, 4, "v2")
        assert not signals(s)
        move(s, 5, "v2")
        assert len(signals(s)) == 1 and signals(s)[0]["version"] == "v2"
        with pytest.raises(ValueError):
            move(s, 6)
        assert len(list(s.get("review"))) == 2


def test_only_project_receipts_close_bound_notices():
    with database() as s:
        seed(s)
        row = signals(s)[0]
        with pytest.raises(ValueError):
            execute(s, dict(op="resolve", ticket=row["id"], role=row["role"], proof="skip"))
        execute(
            s, dict(op="signal", role=3, key="field", revision=row["revision"], message="unrelated")
        )
        move(s, 4)
        (item,) = signals(s)
        assert item["message"] == "unrelated"
        assert signals(s, "archive")[0]["reason"] == "已退回修改"
        execute(s, dict(op="resolve", role=3, ticket=item["id"], proof="manual proof"))
        assert signals(s, "archive")[0]["proof"] == "manual proof"


def test_read_v01_without_rewriting_history():
    with database() as s:
        from nivri.team import setup

        setup(s, ["A", "B"])
        p = s.put("project", "field", owner=1, stage=5, version="1", title="Old")
        s.put(
            "signal",
            "v01a",
            role=2,
            subject="field",
            revision=str(p["id"]),
            message="Old · 待独立复核",
            urgent=False,
        )
        assert len(pending(s)) == 1
        r = s.put(
            "review", "field", role=2, owner=1, round=p["id"], result="pass", version="1", proof="test"
        )
        s.put(
            "signal",
            "v01b",
            role=1,
            subject="field",
            revision=str(r["id"]),
            message="Old · 复核结果 pass",
            urgent=False,
        )
        s.put(
            "project",
            "field",
            owner=1,
            stage=6,
            version="1",
            title="Old",
            previous=p["id"],
            review_id=r["id"],
        )
        before = s.conn.total_changes
        assert not signals(s) and len(signals(s, "archive")) == 2
        assert s.conn.total_changes == before
