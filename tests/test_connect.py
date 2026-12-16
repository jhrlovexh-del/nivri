import pytest

from nivri.connect import agent, sync
from nivri.service import execute
from nivri.store import database, encode
from nivri.team import pending, setup


def test_mirror():
    with database() as s:
        setup(s, ["A", "B"])
        with pytest.raises(ValueError):
            sync(s, [dict(id=1, role=1, body="private")])
        event = dict(id=9, role=1)
        assert sync(s, [event])["new"] == 1
        assert sync(s, [event])["new"] == 0
        assert sync(s, [])["closed"] == 0 and len(pending(s)) == 1
        assert sync(s, [], [9])["closed"] == 1 and not pending(s)
        assert sync(s, [event])["new"] == 0


def test_agent_scope():
    with database() as s:
        setup(s, ["A", "B"])
        for op in ("decide", "reveal", "member", "goal", "adoption", "grade", "practice", "state"):
            with pytest.raises(ValueError):
                agent(s, 1, dict(op=op))
        for data in (
            dict(op="context", role=2),
            dict(op="remember", layer="user"),
            dict(op="remember", layer="project", shared=True),
            dict(op="note", kind="request"),
            dict(op="signal", key="external.1"),
        ):
            with pytest.raises(ValueError):
                agent(s, 1, data)
        assert agent(s, 2, dict(op="context"))["member"]["name"] == "B"


def test_replay():
    with database() as s:
        setup(s, ["A", "B"])
        r = agent(
            s,
            1,
            dict(
                op="remember",
                key="time",
                layer="experience",
                scope="demo",
                fact="日期错一天",
                source="fixture-1",
                days=7,
                confidence="high",
                recheck="日界变化",
                cause="混用本地日期",
                correction="转为 UTC",
                regression="核对跨日时刻",
            ),
        )
        execute(
            s,
            dict(
                op="case",
                key="case1",
                role=1,
                entry=r["id"],
                prompt="01:00 +08:00 转 UTC",
                expected="17:00 前一天",
                basis="手算减 8 小时",
            ),
        )
        ask = dict(op="check_case", key="case1")
        assert "17:00" not in encode(agent(s, 1, ask))
        with pytest.raises(ValueError):
            agent(s, 2, ask)
        for i, v in enumerate(("01:00", "17:00 前一天")):
            assert agent(s, 1, dict(ask, version=str(i), proof="manual", answer=v))["passed"] == bool(i)
        assert len(agent(s, 1, dict(op="history", key="case1"))["check_case"]) == 2


def test_explanation_is_independent():
    with database() as s:
        setup(s, ["A"])
        practice = dict(
            op="practice",
            role=1,
            key="lists",
            actor="human",
            level=2,
            exercise="explain",
            proof="fixture",
            help="example",
            bottleneck="index",
            method="diagram",
        )
        with pytest.raises(ValueError):
            execute(s, practice)
        execute(s, dict(practice, help="none"))
