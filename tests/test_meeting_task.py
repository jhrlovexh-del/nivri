import pytest
from test_handoff import complete, confirm
from test_model import fixture
from test_pairs import review

from nivri.connect import agent
from nivri.service import execute, state
from nivri.store import database


def seed(s):
    execute(
        s, dict(op="council", role=1, key="review", panel=[1, 2], question="Ready?", material="example")
    )
    for n in [1, 2]:
        execute(
            s,
            dict(
                op="opinion",
                role=n,
                key="review",
                position="verify",
                evidence="case",
                falsifier="missing",
                unknowns="cost",
            ),
        )
    execute(s, dict(op="reveal", key="review", chair=True))
    return execute(
        s,
        dict(
            op="decide",
            key="review",
            chair=True,
            decision="Validate sample",
            dissent="cost",
            reopen="incomplete",
        ),
    )["id"]


def test_decision_requires_confirmation_and_review(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        change = dict(
            op="meeting_task",
            meeting="review",
            decision=1,
            role=1,
            project="demo",
            expected=d["expected"],
            plan="replay",
            criteria="match",
        )
        with pytest.raises(ValueError):
            confirm(s, change)
        change["decision"] = seed(s)
        with pytest.raises(ValueError):
            agent(s, 1, change)
        confirm(s, change)
        with pytest.raises(ValueError):
            confirm(s, change)
        task = state(s)["meetings"][0]["task"]
        assert task["status"] == "pending" and not list(s.get("handoff"))
        job = confirm(
            s, dict(op="handoff", key="demo", expected=d["expected"], note=task["note"], memory_ids=[])
        )["id"]
        complete(s, job, text="checked")
        assert "result" not in state(s)["meetings"][0]["task"]
        review(s, job)
        assert state(s)["meetings"][0]["task"]["result"] == "checked"
