"""Owner choices, current references and achievement must survive real workflow transitions."""

import threading
from datetime import datetime, timedelta, timezone

import pytest
from test_model import fixture, answer
from test_revision import run
from nivri.engine import Runtime, LocalModel, runs
from nivri.owner import OwnerChanges
from nivri.service import execute, state
from nivri.store import database, encode, export_file, restore_file


def setting(db, d, minutes=43, old=0):
    with database(db) as s:
        owner = OwnerChanges()
        update = dict(
            op="budget",
            key="demo",
            expected=d["expected"],
            previous=old,
            minutes=minutes,
            days=5,
            source="calendar",
        )
        p = owner.action(s, "personal", dict(op="owner_preview", change=update))
        r = owner.action(s, "personal", dict(op="owner_confirm", permit=p["permit"], change=update))
        return r["id"]


def lesson(s, value="83", **extras):
    return execute(
        s,
        dict(
            op="remember",
            key="cycle",
            layer="experience",
            role=1,
            fact=f"{value} ms",
            correction=f"use {value}",
            source="calibration",
            scope="bench",
            cause="old units",
            regression="repeat",
            days=3,
            confidence="high",
            recheck="on release",
            **extras,
        ),
    )["id"]


def test_superseded_case_requires_fresh_basis(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:

        def case(k, entry, expected):
            execute(
                s,
                dict(
                    op="case",
                    role=1,
                    key=k,
                    prompt="period",
                    entry=entry,
                    expected=expected,
                    basis="lab",
                ),
            )

        def check(k, value, version):
            return execute(
                s, dict(op="check_case", role=1, key=k, answer=value, version=version, proof="lab")
            )

        first = lesson(s)
        case("a", first, "83")
        assert check("a", "83", "1")["passed"]
        second = lesson(s, "47", replaces=first, why="new units")
        for d in [{}, dict(answer="83", version="2", proof="replay")]:
            with pytest.raises(ValueError, match="依据"):
                execute(s, dict(op="check_case", role=1, key="a", **d))
        assert len(list(s.get("check_case", "a"))) == 1
        case("b", second, "47")
        assert not check("b", "83", "2")["passed"]
        assert check("b", "47", "2")["passed"]
        assert "47" not in encode(execute(s, dict(op="check_case", role=1, key="b")))
        past = execute(s, dict(op="history", role=1, key="a"))["check_case"][0]
        assert past["passed"] and past["historical"]
        lesson(s, "19")
        with pytest.raises(ValueError, match="依据"):
            check("b", "47", "2")


def test_expired_case_even_without_correction(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        execute(
            s,
            dict(
                op="case", role=1, key="a", entry=lesson(s), prompt="test", expected="83", basis="lab"
            ),
        )
    with database(db, now=datetime.now(timezone.utc) + timedelta(days=4)) as s:
        with pytest.raises(ValueError, match="依据"):
            execute(s, dict(op="check_case", role=1, key="a"))


@pytest.mark.parametrize(
    ("level", "helped", "accepted"),
    [(2, False, True), (3, True, False), (3, False, False), (4, False, True), (5, False, True)],
)
def test_no_assisted_graduation(tmp_path, level, helped, accepted):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        delivered = s.put(
            "project", "p", stage=6, version="b", owner=1, contributors=[], review_id=55, title="lab"
        )
        exercise = execute(
            s,
            dict(
                op="practice",
                role=1,
                key="x",
                level=level,
                project="p",
                help="full" if helped else "none",
                actor="human",
                proof="qa",
                bottleneck="unit",
                method="lab",
                exercise="explain",
                counterexample="wrong unit",
                fix="convert",
                improvement="fewer steps",
                teaching="show",
            ),
        )
        d = dict(
            op="advance",
            role=1,
            key="p",
            expected=delivered["id"],
            version="b",
            proof="lesson",
            ability=exercise["id"],
        )
        if accepted:
            execute(s, d)
            assert s.last("project", "p")["stage"] == 7
        else:
            with pytest.raises(ValueError, match="独立"):
                execute(s, d)
            assert s.last("project", "p")["stage"] == 6
            assert s.last("practice", "x")["level"] == 3
            s.put(
                "project",
                "p",
                stage=7,
                version="b",
                owner=1,
                contributors=[],
                review_id=55,
                title="old",
                ability=exercise["id"],
                previous=delivered["id"],
            )
            archived = next(p for p in state(s)["projects"] if p["key"] == "p")
            assert archived["achievement"] == "unverified"
