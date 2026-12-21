from datetime import timedelta

import pytest

from nivri.service import execute
from nivri.store import database
from nivri.team import pending, setup, tick


def reflect(s, role):
    return execute(
        s,
        dict(
            op="reflect",
            role=role,
            period="daily",
            observation="读了变更",
            evidence="日记",
            next_check="复查",
        ),
    )


def test_daily_work_review_stays_until_independent_receipt():
    with database() as s:
        setup(s, ["A", "B", "C"])
        key = "review.daily"
        p = execute(
            s, dict(op="project", role=1, key=key, title="每日变更复核", version="v1", goal="核实回退")
        )
        for step in range(1, 6):
            p = execute(
                s,
                dict(
                    op="advance",
                    role=1,
                    key=key,
                    expected=p["id"],
                    stage=step,
                    version="v1",
                    proof="变更记录",
                    value="核对",
                    alternative="复做",
                    displaced="阅读",
                    why_now="发布",
                    stop="偏差",
                    salvage="归档",
                    cost="0",
                    test="还原",
                    minutes=10,
                    assumption="同环境",
                    unknowns="异机",
                    failure_case="不可恢复",
                    artifact="变更包",
                    selfcheck="已跑",
                ),
            )
        (ticket,) = pending(s)
        n = ticket["role"]
        s.now += timedelta(days=1)
        tick(s)
        reflect(s, n)
        assert ticket in pending(s)
        assert not list(s.get("review"))
        execute(
            s,
            dict(
                op="review",
                role=n,
                key=key,
                expected=p["id"],
                version="v1",
                claim="缺依据",
                proof="无法复现",
                counterexample="缺文件",
                result="fail",
            ),
        )
        (result,) = [r for r in pending(s) if r.get("origin") == "review_result"]
        reflect(s, 1)
        assert result in pending(s)
        with pytest.raises(ValueError, match="通过凭据"):
            execute(
                s,
                dict(
                    op="advance", role=1, key=key, expected=p["id"], stage=6, version="v1", proof="日记"
                ),
            )


@pytest.mark.parametrize("local_first", [True, False])
def test_review_prompt_does_not_swallow_an_urgent_discovery(local_first):
    with database() as s:
        setup(s, ["A"])
        s.now += timedelta(days=1)
        if not local_first:
            tick(s)
        execute(
            s,
            dict(
                op="explore",
                role=1,
                key="review.daily",
                version="0",
                source="local",
                observation="异常",
                impact="核查链路",
                check="复现",
                lane="core",
                urgent=True,
            ),
        )
        tick(s)
        assert len(pending(s)) == 2
        reflect(s, 1)
        (local,) = pending(s)
        assert local["message"] == "核查链路"
        execute(s, dict(op="resolve", role=1, ticket=local["id"], proof="已核实"))
        assert not pending(s)


def test_old_mistaken_closure_cannot_replace_a_review_on_read():
    from nivri.inbox import inbox

    with database() as s:
        setup(s, ["A", "B"])
        p = s.put("project", "review.daily", stage=5, title="核对", owner=1, version="1")
        task = s.put(
            "signal",
            "legacy",
            role=2,
            subject=p["key"],
            revision=str(p["id"]),
            message="核对 · 待独立复核",
            urgent=False,
        )
        s.put("resolved", str(task["id"]), ticket=task["id"], role=2, proof="日记")
        before = s.conn.total_changes
        active, archive = inbox(s)
        assert [r["id"] for r in active] == [task["id"]] and not archive
        assert s.conn.total_changes == before
        receipt = s.put(
            "review", p["key"], role=2, owner=1, round=p["id"], result="fail", proof="缺文件"
        )
        assert inbox(s)[1][0]["closed_by"] == receipt["id"]


@pytest.mark.parametrize("prior", [True, False])
def test_old_reminder_after_upgrade(prior):
    from nivri.learning import PROMPTS
    from nivri.store import digest

    with database() as s:
        setup(s, ["A"])
        ref = str(reflect(s, 1)["id"]) if prior else "0"
        s.now += timedelta(days=1)
        key = "review.daily"
        s.put(
            "signal",
            digest([1, key, ref]),
            subject=key,
            revision=ref,
            message=PROMPTS["daily"],
            role=1,
            urgent=False,
        )
        assert tick(s)["created"] == 0
        assert pending(s)[0].get("origin") == "reflection"
        reflect(s, 1)
        assert not pending(s)
        assert "origin" not in next(s.get("signal"))


def test_repeating_quiet_tick_checks_only_current_keys():
    with database() as s:
        setup(s, list("ABCDEF"))
        s.now += timedelta(days=181)
        assert tick(s)["created"] == 24
        queries = []
        s.conn.set_trace_callback(queries.append)
        assert tick(s)["created"] == 0
        assert len([q for q in queries if "kind='signal'" in q]) <= 24


def test_matching_daily_prompt_in_a_request_is_not_a_reminder():
    from nivri.learning import PROMPTS

    with database() as s:
        setup(s, ["A"])
        key = "review.daily"
        project = execute(
            s, dict(op="project", role=1, key=key, title="每日核查", version="1", goal="保留请求")
        )
        execute(
            s,
            dict(
                op="note",
                role=1,
                key=key,
                expected=project["id"],
                kind="request",
                message=PROMPTS["daily"],
            ),
        )
        s.now += timedelta(days=1)
        tick(s)
        reflect(s, 1)
        (task,) = pending(s)
        assert task["message"] == PROMPTS["daily"] and task["origin"] == "notice"
        execute(s, dict(op="resolve", role=1, ticket=task["id"], proof="核对完毕"))
        assert not pending(s)
