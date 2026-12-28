"""A candidate can enter the existing review stage, never bypass it."""

from hashlib import sha256

import pytest

from nivri.service import execute
from nivri.store import database
from nivri.team import setup


def candidate(s, root, *, version=None, status="done", passed=True, lane="team"):
    job = "d" * 32
    setup(s, ["Owner", "Developer", "Reviewer", "Partner"], "Local sample")
    p = s.put(
        "project",
        "example",
        stage=4,
        owner=1,
        contributors=[4],
        title="Example",
        goal="Local",
        version="1",
    )
    files = {}
    for part, filename in (
        ("patch", "candidate.diff"),
        ("original", "source.whl"),
        ("wheel", "demo.whl"),
    ):
        path = root / "work" / job / lane / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        data = part.encode()
        path.write_bytes(data)
        files[part] = [filename, sha256(data).hexdigest()]
    s.put(
        "work_order",
        job,
        project="example",
        version=version or p["id"],
        lanes=[lane],
        scope=dict(project="sample", version="1", sha256=files["original"][1]),
        members=[dict(number=2)],
    )
    event = s.put("work_event", job, lane=lane, passed=passed, files=files, suite="通过")
    s.put("work_state", job, state=status)
    return dict(
        op="advance",
        key="example",
        role=1,
        expected=p["id"],
        version="1",
        stage=5,
        proof="change",
        assumption="private only",
        selfcheck="tested",
        failure_case="no input",
        unknowns="timing",
        work_event=event["id"],
    ), path


def review(s, project, role, result="pass"):
    return execute(
        s,
        dict(
            op="review",
            key="example",
            role=role,
            expected=project["id"],
            version="1",
            claim="consistent",
            proof="checked",
            result=result,
            counterexample="empty record",
        ),
    )


def deliver(s, project):
    return execute(
        s,
        dict(
            op="advance",
            key="example",
            role=1,
            expected=project["id"],
            version="1",
            stage=6,
            proof="received",
        ),
    )


def test_link_is_versioned_and_independent_until_delivery(tmp_path):
    with database(tmp_path / "personal.sqlite3") as s:
        cmd, wheel = candidate(s, tmp_path)
        signed = execute(s, cmd)
        p = s.last("project", "example")
        assert p["stage"] == 5 and p["work"]["event"] == cmd["work_event"]
        assert set(p["contributors"]) == {2, 4}
        assert 2 not in signed["route"]["candidates"]
        for member in [1, 2, 4]:
            with pytest.raises(ValueError, match="独立复核"):
                review(s, p, member)
        with pytest.raises(ValueError, match="通过凭据"):
            deliver(s, p)
        wheel.write_bytes(b"changed")
        with pytest.raises(ValueError, match="变更"):
            review(s, p, 3)
        review(s, p, 3, "fail")
        wheel.write_bytes(b"wheel")
        receipt = review(s, p, 3)
        wheel.with_name("source.whl").rename(wheel.with_name("missing"))
        with pytest.raises(ValueError, match="缺失"):
            deliver(s, p)
        wheel.with_name("missing").rename(wheel.with_name("source.whl"))
        deliver(s, p)
        done = s.last("project", "example")
        assert done["stage"] == 6 and done["review_id"] == receipt["id"] and done["work"] == p["work"]
        execute(
            s,
            dict(
                op="advance",
                key="example",
                role=1,
                expected=done["id"],
                stage=4,
                version="2",
                proof="new",
                reason="revision",
            ),
        )
        reset = s.last("project", "example")
        assert "work" not in reset and reset["contributors"] == [4] and "review_id" not in reset
        with pytest.raises(ValueError, match="版本"):
            execute(s, dict(cmd, expected=reset["id"], version="2"))


@pytest.mark.parametrize("change", [{"version": 999}, {"status": "running"}, {"passed": False}])
def test_unrelated_incomplete_and_failed_candidates_cannot_be_attached(tmp_path, change):
    with database(tmp_path / "personal.sqlite3") as s:
        cmd, _ = candidate(s, tmp_path, **change)
        with pytest.raises(ValueError, match="版本|候选|结束"):
            execute(s, dict(cmd, artifact="cannot override"))
        assert s.last("project", "example")["stage"] == 4


def test_tool_lane_never_credits_a_member(tmp_path):
    with database(tmp_path / "personal.sqlite3") as s:
        cmd, _ = candidate(s, tmp_path, lane="tool")
        execute(s, cmd)
        assert s.last("project", "example")["contributors"] == [4]
