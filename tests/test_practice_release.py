"""A learner's old evidence cannot silently become an attempt for a new release."""

from datetime import timedelta

import pytest

from nivri.service import execute, state
from nivri.store import database, utc
from nivri.team import setup


def test_same_label_does_not_revive_learner_evidence(tmp_path):
    db = tmp_path / "owner.sqlite3"
    now = utc()
    attempt = dict(
        op="practice",
        role=1,
        key="signal",
        project="course",
        actor="human",
        level=2,
        exercise="Explain sampling",
        proof="Separate the components",
        help="none",
        method="derive",
        bottleneck="aliasing",
    )
    with database(db, now=now) as s:
        setup(s, ["Teacher"], "Practice independently")
        execute(
            s,
            dict(
                op="project",
                mode="core",
                role=1,
                key="course",
                version="v1",
                title="Course",
                goal="Apply",
            ),
        )
        prior = execute(s, attempt)["id"]
    with database(db, now=now + timedelta(days=8)) as s:

        def advance(version):
            return execute(
                s,
                dict(
                    op="advance",
                    role=1,
                    key="course",
                    stage=0,
                    expected=s.last("project", "course")["id"],
                    version=version,
                    proof="change",
                    reason="change",
                ),
            )

        def profile():
            return execute(s, dict(op="context", role=1, project="course"))["profile"]

        def step():
            return execute(
                s, dict(op="next_step", key="course", expected=s.last("project", "course")["id"])
            )

        advance("v1")
        execute(s, dict(op="tick"))
        assert profile()["signal"]["id"] == prior
        assert any(x["subject"] == "practice.signal" for x in state(s)["pending"])
        advance("v2")
        advance("v1")
        assert not profile()
        assert step()["action"] == "try_first"
        snapshot = state(s)
        (notice,) = [x for x in snapshot["pending"] if x["subject"] == "practice.signal"]
        assert notice["prior_release"]
        current = execute(s, dict(op="context", role=1, project="course"))
        assert not any(x["subject"] == "practice.signal" for x in current["inbox"])
        (history,) = snapshot["learning_review"]
        assert not history["due"] and not history["current"] and history["first"] == prior
        fresh = dict(attempt, exercise="Measure timing", proof="Compare different intervals")
        with pytest.raises(ValueError, match="版本"):
            execute(s, dict(fresh, retest_of=prior))
        execute(s, dict(attempt, level=3, help="guided"))
        assert step()["action"] == "try_first"
        execute(s, fresh)
        assert step()["action"] == "assess"
    with database(db, now=now + timedelta(days=200)) as s:
        assert prior not in state(s)["older_retests"]
