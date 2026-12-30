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


def test_repeat_tick_and_reviews():
    from datetime import timedelta

    with database() as s:
        setup(s, ["A"])
        assert sync(s, [])["reviews"] == 0
        s.now += timedelta(days=181)
        assert sync(s, [])["reviews"] == 4
        assert sync(s, [])["reviews"] == 0
        with pytest.raises(ValueError):
            execute(s, dict(op="resolve", role=1, ticket=pending(s)[0]["id"], proof="unchecked"))
        execute(
            s, dict(op="reflect", role=1, period="daily", observation="x", evidence="y", next_check="z")
        )
        assert len(pending(s)) == 3
        s.now += timedelta(days=1)
        assert sync(s, [])["reviews"] == 1


def test_exploration_feedback():
    from nivri.learning import balance

    with database() as s:
        setup(s, ["A"])
        for lane in ("core", "adjacent", "open"):
            for i in range(3):
                key = lane + str(i)
                e = execute(
                    s,
                    dict(
                        op="explore",
                        role=1,
                        key=key,
                        lane=lane,
                        source="a",
                        version="b",
                        observation="c",
                        impact="d",
                        check="e",
                    ),
                )
                result = dict(
                    op="outcome",
                    role=1,
                    entry=e["id"],
                    key=key,
                    used=lane != "core",
                    spent=10 if lane == "open" else 20,
                    proof="test-" + key,
                )
                execute(s, result)
                execute(s, result)
        assert balance(s)["suggestion"] == [55, 25, 20]
        assert balance(s)["counts"][2]["total"] == 3
        assert s.last("weights", "team") is None
        execute(s, dict(op="weights", values=[55, 25, 20], evidence="review"))
        assert not balance(s)["changed"]


def test_external_uint64_identifiers_survive_restore_and_close_independently(tmp_path):
    from nivri.store import export_file, restore_file

    # Published X-GM-MSGID example. Neighbour and max are synthetic controls.
    sample = 1278455344230334865
    keys = [sample, sample + 1, 2**64 - 1]
    assert float(sample) == float(sample + 1)
    events = [dict(id=i, role=1) for i in keys]
    with database() as s:
        setup(s, ["A"])
        assert sync(s, events)["new"] == 3
        assert sync(s, reversed(events))["new"] == 0
        assert [r["revision"] for r in pending(s)] == list(map(str, keys))
        export_file(s, tmp_path / "snapshot")
    with database() as s:
        restore_file(s, tmp_path / "snapshot")
        assert sync(s, [], [sample])["closed"] == 1
        assert sync(s, events)["new"] == 0
        assert [r["subject"] for r in pending(s)] == ["external." + str(k) for k in keys[1:]]
        assert sync(s, [], keys)["closed"] == 2
        assert not pending(s)


@pytest.mark.parametrize("bad", [0, -1, 2**64, True, 123.0, "001"])
def test_invalid_event_does_not_leave_a_partial_batch(bad):
    with database() as s:
        setup(s, ["A"])
        with pytest.raises(ValueError):
            sync(s, [dict(id=99, role=1), dict(id=bad, role=1)])
        assert not pending(s)
        with pytest.raises(ValueError):
            sync(s, [], closed=[bad])
        assert not list(s.get("inspection"))


def test_failed_role_mapping_rolls_back_only_the_current_batch():
    with database() as s:
        setup(s, ["A", "B"])
        first = dict(id=71, role=1)
        assert sync(s, [first])["new"] == 1
        events = [dict(id=72, role=2), dict(id=73, role=3)]
        with pytest.raises(ValueError):
            sync(s, events, closed=[71])
        assert [row["subject"] for row in pending(s)] == ["external.71"]
        events[-1]["role"] = 1
        assert sync(s, events, closed=[71]) == dict(new=2, closed=1, reviews=0)


def test_duplicate_batch_checks_every_row_but_notifies_each_role_once(monkeypatch):
    from nivri import connect

    calls = []
    notify = connect.notify

    def observed(s, n, subject, *args, **kwargs):
        calls.append((n, subject))
        return notify(s, n, subject, *args, **kwargs)

    monkeypatch.setattr(connect, "notify", observed)
    with database() as s:
        setup(s, ["A", "B"])
        events = [dict(id=42, role=n) for _ in range(50) for n in (1, 2)]
        with pytest.raises(ValueError):
            sync(s, events + [dict(events[0], body="private")])
        assert not calls
        assert sync(s, iter(events))["new"] == 2
        assert calls == [(1, "external.42"), (2, "external.42")]
        assert sync(s, [], [42])["closed"] == 2


def test_unknown_member_preserves_unrelated_changes_and_rolls_back_inspection():
    with database() as s:
        setup(s, ["A"])
        with pytest.raises(ValueError, match="没有这个成员"):
            sync(s, [dict(id=1, role=1), dict(id=2, role=2)])
        assert not list(s.get("inspection")) and not pending(s)
        assert sync(s, [dict(id=1, role=1)])["new"] == 1
        assert len(list(s.get("inspection"))) == 1


@pytest.mark.parametrize("first", ["local", "external", "legacy"])
def test_same_subject_different_source(first):
    from nivri.team import notify

    with database() as s:
        setup(s, ["A", "B"])
        event = dict(id=32, role=1)
        if first == "legacy":
            notify(
                s,
                1,
                "external.32",
                "32",
                "协作记录 #32 有变化。由负责人回原收件箱核对，处理后在来源处登记。",
            )
        if first == "external":
            assert sync(s, [event])["new"] == 1
        execute(
            s,
            dict(
                op="explore",
                role=1,
                key="external.32",
                version="32",
                source="local",
                observation="a",
                impact="local impact",
                check="b",
                lane="core",
                urgent=True,
            ),
        )
        assert sync(s, [event])["new"] == int(first == "local")
        assert len(pending(s)) == 2
        ext = next(r for r in pending(s) if r.get("origin") == "external")
        with pytest.raises(ValueError, match="来源"):
            execute(s, dict(op="resolve", role=1, ticket=ext["id"], proof="x"))
        assert sync(s, [], [32])["closed"] == 1
        assert sync(s, [event])["new"] == 0
        (local,) = pending(s)
        assert local["message"] == "local impact"
        execute(s, dict(op="resolve", role=1, ticket=local["id"], proof="done"))
        assert not pending(s)


def test_mirror_preserves_project_and_request_even_with_template_message():
    from nivri.team import notify

    with database() as s:
        setup(s, ["A", "B"])
        key = "external.4"
        message = "协作记录 #4 有变化。由负责人回原收件箱核对，处理后在来源处登记。"
        note = s.put("note", key, role=1, note_type="request", message=message)
        assert note["id"] == 4
        notify(s, 1, key, "4", message)
        notify(s, 2, key, "4", "待复核", origin="review_request")
        assert sync(s, [dict(id=4, role=1)])["new"] == 1
        assert sync(s, [], [4])["closed"] == 1
        assert [r["origin"] for r in pending(s)] == ["notice", "review_request"]
