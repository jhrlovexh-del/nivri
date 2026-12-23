"""Controls for timing, scope and independent computation. No real member sessions."""

from nivri import team
from nivri.service import execute, state
from nivri.store import database


def test_scoped_observations_and_decision_order():
    with database() as s:
        team.setup(s, ["one", "two"])
        p = execute(
            s,
            dict(
                op="project",
                key="zone",
                role=1,
                title="calibration",
                goal="西区耗时均值不超过2秒",
                version="a",
            ),
        )

        def add(message, kind="evidence"):
            return execute(
                s, dict(op="note", role=1, key="zone", kind=kind, expected=p["id"], message=message)
            )

        add("东区耗时均值为3秒")
        add("西区耗时均值为2000ms")
        assert not list(s.get("finding"))
        actual = add("西区耗时采样(ms)：2100，2500，2300")
        add("西区耗时采样(ms)：2100，2500，2300")
        add("东区耗时均值另行测量", "decision")
        assert state(s)["projects"][0]["findings"][0]["decision_event"] is None
        decision = add("西区耗时均值重新测量", "decision")
        finding = state(s)["projects"][0]["findings"][0]
        assert actual["id"] < finding["id"] < finding["decision_event"] == decision["id"]
        assert finding["strength"] == "computed" and finding["detector"] == "rule"
        assert len(list(s.get("finding"))) == 1
        add("东区耗时均值移交", "decision")
        add("西区耗时均值为4秒")
        later = list(s.get("finding"))[-1]
        assert later["decision"] == decision["id"] and later["timing"] == "after_decision"


def test_blind_council_keeps_requested_challenge_separate():
    with database() as s:
        team.setup(s, ["one", "two"])
        base = dict(key="meeting", role=1)
        execute(
            s, dict(base, op="council", panel=[1, 2], question="请找反例", material="总耗时上限10分钟")
        )
        for n in [1, 2]:
            execute(
                s,
                dict(
                    base,
                    op="opinion",
                    role=n,
                    position="总耗时为12分钟",
                    evidence="test",
                    unknowns="test",
                    falsifier="test",
                ),
            )
        assert not list(s.get("assertion"))
        execute(s, dict(op="reveal", key="meeting", chair=True))
        result = state(s)["meetings"][0]["findings"]
        assert len(result) == 1 and result[0]["timing"] == "requested"
        assert result[0]["reveal"] < result[0]["id"]
