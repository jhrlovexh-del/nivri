"""Negative tests for the public acceptance checklist."""

import pytest

from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.service import execute, state
from nivri.store import database
from nivri.team import context, pending, setup


def test_owner_intent_and_replacement():
    with database() as s:
        setup(s, ["A", "B"], "learn")
        d = dict(
            op="remember",
            role=1,
            layer="user",
            key="budget",
            scope="term",
            fact="30 minutes per day",
            source="owner",
            authority="confirmed locally",
            confidence="high",
            recheck="term",
            days=90,
        )
        for i in ("example", "discuss", None):
            with pytest.raises(ValueError):
                execute(s, dict(d, intent=i))
        owner = OwnerChanges()

        def approve(change):
            preview = owner.action(s, "personal", dict(op="owner_preview", change=change))
            return owner.action(
                s, "personal", dict(op="owner_confirm", change=change, permit=preview["permit"])
            )

        for i in ("example", "discuss", None):
            with pytest.raises(ValueError):
                approve(dict(d, intent=i))
        a = approve(dict(d, intent="confirmed"))
        assert not state(s)["memories"] and not context(s, 2)["active"]
        b = approve(dict(d, intent="confirmed", replaces=a["id"], why="rescheduled", fact="20 minutes"))
        records = execute(s, dict(op="recall", role=1, key="budget", history=True))
        assert records["usable"][0]["id"] == b["id"] and records["archive"][0]["id"] == a["id"]
        assert context(s, 1)["goal"] == "learn"


def test_lenses_and_budget():
    with database() as s:
        setup(s, ["A", "B", "C"])
        for i, kind in enumerate(("routine", "explain", "project", "critical", "strategy")):
            p = agent(s, 1, dict(op="plan", kind=kind, mode="core"))
            assert p["tier"] == i and not p["launch"]
        assert agent(s, 1, dict(op="plan", kind="explain", dispute=True))["tier"] == 4
        key = "one"
        a = agent(s, 1, dict(op="project", key=key, title="test", version="v1", goal="compare"))
        d = dict(
            op="advance",
            expected=a["id"],
            key=key,
            version="v1",
            proof="data",
            value="learning",
            alternative="read",
            displaced="study",
            why_now="window",
            cost="none",
            minutes=30,
            test="compare",
            salvage="recipe",
        )
        with pytest.raises(ValueError):
            agent(s, 1, d)
        assert agent(s, 1, dict(d, stop="over 30 minutes"))["id"] > a["id"]


def test_role_review_and_diagnostics():
    with database() as s:
        setup(s, ["A", "B"])
        m = context(s, 1)["member"]
        why = dict(
            op="member", role=1, name="A", lens=2, expected=m["id"], authority="owner", why="new work"
        )
        with pytest.raises(ValueError):
            agent(s, 1, why)
        execute(s, why)
        with pytest.raises(ValueError):
            execute(s, why)
        d = dict(
            op="reflect",
            period="monthly",
            observation="costly",
            evidence="receipt",
            next_check="next run",
        )
        with pytest.raises(ValueError):
            agent(s, 1, d)
        agent(s, 1, dict(d, gap="coverage", change="new fixture", test="rerun"))
        assert state(s)["members"][0]["gaps"]["latest_gap"] == "coverage"
        assert context(s, 1)["member"]["lens"] == 2


def test_adoption_and_followup():
    with database() as s:
        setup(s, ["A"])
        d = dict(
            op="experiment",
            role=1,
            key="x",
            candidate="trial",
            baseline="old",
            sample="A",
            metric="runtime",
            source="fixture",
            risk="loss",
            rollback="switch back",
            old_ms=10,
            new_ms=5,
            old_errors=0,
            new_errors=0,
            cases=4,
            safe=True,
        )
        a = execute(s, d)
        b = dict(
            op="adoption",
            role=1,
            key="x",
            choice="adopt",
            experiment=a["id"],
            authority="owner",
            evidence="same inputs",
            followup="on reuse",
        )
        execute(s, b)
        trial = execute(s, dict(d, new_errors=1))
        assert trial["decision"] == "reject"
        for old in (a, trial):
            with pytest.raises(ValueError):
                execute(s, dict(b, experiment=old["id"]))
        execute(s, dict(b, choice="revert", experiment=trial["id"]))
        assert len(list(s.get("adoption"))) == 2


def test_signals_do_not_multiply():
    with database() as s:
        setup(s, ["A"])
        d = dict(op="signal", key="notice", revision="r1", message="verify rule", urgent=True)
        for _ in range(100):
            agent(s, 1, d)
        assert len(pending(s)) == 1 and pending(s)[0]["urgent"]
        agent(s, 1, dict(d, revision="r2"))
        assert len(pending(s)) == 2
