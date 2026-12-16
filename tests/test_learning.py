from datetime import timedelta

import pytest

from nivri.learning import current, experiment, memory, practice, profile, skill
from nivri.roles import wheel
from nivri.store import database, export_file, restore_file, utc
from nivri.team import configure, exploration, members, plan, setup, tick


def test_dynamic_roles():
    with database() as s:
        setup(s, ["A", "B", "C", "D", "E", "F", "G", "H"])
        assert len(members(s)) == 8 and exploration(s, 8)
        assert plan(s, dict(role=1, kind="critical", contributors=[5]))["candidates"] == [6]
        with pytest.raises(ValueError):
            configure(s, dict(role=1, name="new", lens=4))
        assert not plan(s, dict(role=3, kind="routine"))["launch"]


def test_explore():
    slots = [wheel(2, utc().date() + timedelta(days=i))[0] for i in range(20)]
    assert [slots.count(t) for t in ["core", "adjacent", "open"]] == [12, 5, 3]


def test_memory():
    with database() as s:
        setup(s, ["x", "y"])
        d = dict(
            layer="project",
            scope="test",
            fact="blue",
            source="sheet",
            confidence="high",
            recheck="next run",
            days=2,
        )
        memory(s, 1, "a", "remember", d)
        assert not current(s, 2)
        memory(s, 1, "a", "remember", dict(d, fact="red", shared=True, authority="approved excerpt"))
        assert {r["state"] for r in current(s, 1)} == {"conflict"}
        assert current(s, 2)[0]["state"] == "active"
        with pytest.raises(ValueError):
            memory(s, 2, "a", "retire", dict(replaces=3, why="test"))
        memory(s, 1, "a", "retire", dict(replaces=current(s, 1)[0]["id"], why="updated"))
        assert current(s, 1)[1]["state"] == "active"
        s.now += timedelta(days=3)
        assert current(s, 1)[1]["state"] == "recheck"
        assert tick(s)["created"] >= 1 and not tick(s)["created"]


def test_skill():
    with database() as s:
        d = dict(
            version="1",
            proof="log",
            method="test",
            procedure="p",
            limits="q",
            tool="run",
            tests="samples",
            rollback="switch back",
            passed=True,
        )
        with pytest.raises(ValueError):
            skill(s, 1, "a", dict(d, stage=3))
        for n in range(4):
            skill(s, 1, "a", dict(d, stage=n))
        r = dict(real=True, passed=True, task="x", evidence="e")
        with pytest.raises(ValueError):
            skill(s, 1, "a", dict(d, stage=4, receipts=[r, r]))
        skill(s, 1, "a", dict(d, stage=4, receipts=[r, dict(r, task="y", evidence="f")]))
        skill(s, 1, "a", dict(d, stage=2, reason="regression"))
        assert s.last("skill", "a")["stage"] == 2


def test_practice():
    with database() as s:
        d = dict(
            actor="human",
            exercise="repeat",
            help="hints",
            proof="sample",
            bottleneck="boundary",
            method="test",
            level=4,
        )
        with pytest.raises(ValueError):
            practice(s, 1, "a", d)
        practice(s, 1, "a", dict(d, help="none", counterexample="zero", fix="guard"))
        s.now += timedelta(days=8)
        assert profile(s, 1)["a"]["review_due"]


def test_experiment():
    with database() as s:
        d = dict(
            candidate="b",
            baseline="a",
            sample="fixed",
            metric="time",
            source="test",
            risk="accuracy",
            rollback="a",
            old_ms=20,
            new_ms=10,
            old_errors=0,
            new_errors=1,
            cases=5,
            safe=True,
        )
        assert experiment(s, 1, "a", d)["decision"] == "reject"
        assert experiment(s, 1, "a", dict(d, new_errors=0))["decision"] == "pilot"


def test_migration(tmp_path):
    f = tmp_path / "backup"
    with database() as s:
        setup(s, ["A"])
        export_file(s, f)
    with database() as s:
        restore_file(s, f)
        assert members(s)[1]["name"] == "A"
    f.write_text(f.read_text(encoding="utf8").replace('"member"', '"broken"'), encoding="utf8")
    with pytest.raises(ValueError), database() as s:
        restore_file(s, f)
