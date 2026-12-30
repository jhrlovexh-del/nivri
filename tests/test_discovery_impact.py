"""A read or even a reported adoption is not evidence that exploration paid off."""

from datetime import UTC, datetime, timedelta

import pytest

from nivri.allocation import LANES, assess
from nivri.connect import agent
from nivri.service import execute
from nivri.store import database, encode
from nivri.team import setup

START = datetime(2026, 1, 1, tzinfo=UTC)


def begin(s, every=1):
    setup(s, ["A", "B"])
    return execute(
        s, dict(op="discovery_plan", key="spring", days=2, followup_days=5, audit_every=every)
    )["id"]


def review(s, plan):
    return execute(s, dict(op="discovery_review", key="spring", expected=plan))


def command(plan, key, lane="core", notify=False, active=True):
    return dict(
        op="explore",
        role=1,
        lane=lane,
        key=key,
        source="刊物" + key,
        version="v1",
        observation="修订",
        impact="避免重做",
        check="对原稿",
        urgent=notify,
        discovery=dict(
            plan=plan, channel="watch" if active else "request", autonomous=active, choice="下周开工"
        ),
    )


def observe(
    s,
    plan,
    key,
    *,
    notify=False,
    change=False,
    lane="core",
    active=True,
    used=True,
    minutes=10,
    interruption=None,
):
    origin = execute(s, command(plan, key, lane, notify, active))
    result = execute(
        s,
        dict(
            op="outcome",
            key=key,
            role=1,
            entry=origin["id"],
            used=used,
            spent=minutes,
            proof="决策" + key,
            decision=dict(
                read=used,
                action="延后并换方案" if change else "下周开工",
                interruption=(int(notify) if interruption is None else interruption),
            ),
        ),
    )
    return dict(
        op="discovery_check",
        key="spring",
        expected=plan,
        entry=origin["id"],
        result=result["id"],
        proof="复查" + key,
        verdict="effective" if change else "neutral",
    )


def test_many_short_reads_do_not_beat_one_useful_warning():
    with database(now=START) as s:
        plan = begin(s)
        reads = [observe(s, plan, "消息" + str(i), notify=True, minutes=1) for i in range(4)]
        benefit = observe(s, plan, "警示", notify=True, change=True, minutes=20, interruption=4)
        missed = observe(s, plan, "未推送", used=False)
        with pytest.raises(ValueError):
            execute(s, benefit)
        s.now += timedelta(days=6)
        assert review(s, plan)["phase"] == "tracking"
        s.now += timedelta(days=1)
        execute(s, benefit)
        for i, item in enumerate(reads):
            execute(s, dict(item, verdict="irrelevant" if i == 0 else "neutral"))
        execute(s, dict(missed, verdict="missed"))
        writes = s.conn.total_changes
        report = review(s, plan)
        counts = report["lanes"]["core"]
        assert (counts["read"], counts["changed"], counts["effective"]) == (5, 1, 1)
        assert (counts["missed"], counts["false_alarm"], counts["interruption_minutes"]) == (1, 1, 8)
        assert counts["minutes"] == 34 and counts["silent"] == 1
        assert report["phase"] == "insufficient" and report["suggestion"] == [60, 25, 15]
        assert not report["applied"] and not report["field_evidence"]
        assert s.conn.total_changes == writes and "延后" not in encode(report)


def test_every_other_silent_item_is_fixed_in_lane_order_and_cannot_be_cherry_picked():
    with database(now=START) as s:
        plan = begin(s, 2)
        items = [observe(s, plan, "样本" + str(i), used=False, lane=LANES[i % 2]) for i in range(8)]
        sample = [items[i]["entry"] for i in (0, 1, 4, 5)]
        s.now += timedelta(days=7)
        assert review(s, plan)["audit"] == sample
        for bad in [
            items[2],
            dict(items[0], verdict="effective"),
            dict(items[0], proof="决策样本0"),
            dict(items[0], entry=True),
        ]:
            with pytest.raises(ValueError):
                execute(s, bad)
        execute(s, dict(items[0], verdict="missed"))
        r = review(s, plan)
        assert r["pending"] == sample[1:] and r["registered"] == 8
        assert r["lanes"]["core"]["missed"] == 1
        assert r["lanes"]["core"]["sample"] == 2
        assert r["lanes"]["core"]["silent"] == 4


def cohort(s, plan, *, expensive=False):
    rows = []
    for lane, total in zip(LANES, (0, 2, 5), strict=True):
        for i in range(6):
            rows.append(
                observe(
                    s,
                    plan,
                    lane + str(i),
                    lane=lane,
                    change=i < total,
                    notify=i < 3,
                    minutes=50 if expensive and lane == "open" else 10,
                    interruption=(3 - LANES.index(lane)) if i < 3 else 0,
                )
            )
    return rows


@pytest.mark.parametrize("expensive", [False, True])
def test_evidence_must_be_stable_and_lower_cost_and_can_only_suggest(expensive):
    with database(now=START) as s:
        plan = begin(s)
        items = cohort(s, plan, expensive=expensive)
        assert review(s, plan)["phase"] == "collecting"
        assert not assess(s)["changed"]
        s.now += timedelta(days=7)
        for check in items[:-1]:
            execute(s, check)
        assert review(s, plan)["phase"] == "incomplete"
        assert not assess(s)["changed"]
        execute(s, items[-1])
        data = review(s, plan)
        assert data["phase"] == ("hold" if expensive else "owner_review")
        assert data["suggestion"] == ([60, 25, 15] if expensive else [55, 25, 20])
        assert assess(s)["suggestion"] == data["suggestion"]
        assert not data["applied"] and not s.last("weights", "team")


def test_requested_and_ineffective_work_cannot_earn_autonomous_credit():
    with database(now=START) as s:
        plan = begin(s)
        a = observe(s, plan, "委托", change=True, active=False)
        b = observe(s, plan, "无效", change=True, notify=True)
        s.now += timedelta(days=7)
        execute(s, a)
        execute(s, dict(b, verdict="ineffective"))
        with pytest.raises(ValueError):
            execute(s, b)
        counts = review(s, plan)["lanes"]["core"]
        assert counts["channels"] == dict(watch=1, request=1) and counts["autonomous"] == 1
        assert counts["changed"] == 2 and counts["effective"] == 1 and counts["useful"] == 0


def test_missing_origins_or_observations_are_kept_and_a_change_reopens_review():
    with database(now=START) as s:
        plan = begin(s)
        sent = observe(s, plan, "主动", notify=True, change=True)
        extra = command(plan, "旧入口")
        extra.pop("discovery")
        legacy = execute(s, extra)
        unmarked = execute(s, command(plan, "未跟进"))
        s.now += timedelta(days=7)
        execute(s, sent)
        assert review(s, plan)["unverified"] == [legacy["id"], unmarked["id"]]
        later = command(plan, "主动", notify=True)
        later.pop("discovery")
        execute(s, dict(later, observation="发现相反证据"))
        data = review(s, plan)
        assert data["registered"] == 3 and data["lanes"]["core"]["effective"] == 0
        assert sent["entry"] in data["unverified"] and data["phase"] == "incomplete"


def test_duplicates_and_malformed_inputs_cannot_create_extra_success():
    with database(now=START) as s:
        plan = begin(s)
        first = observe(s, plan, "甲", change=True)
        second = observe(s, plan, "乙", change=True)
        cmd = command(plan, "丙")
        for bad in [
            command(plan, "甲"),
            dict(cmd, urgent=1),
            dict(cmd, discovery=dict(cmd["discovery"], channel="request")),
            dict(cmd, discovery=dict(cmd["discovery"], plan=True)),
        ]:
            with pytest.raises(ValueError):
                execute(s, bad)
        with pytest.raises(ValueError):
            execute(s, dict(op="discovery_plan", key="next", days=5, followup_days=6, audit_every=1))
        s.now += timedelta(days=7)
        for invalid in [
            dict(first, proof="刊物甲"),
            dict(first, result=True),
            dict(first, verdict="missed"),
        ]:
            with pytest.raises(ValueError):
                execute(s, invalid)
        execute(s, first)
        with pytest.raises(ValueError):
            execute(s, dict(second, proof=first["proof"]))
        with pytest.raises(ValueError):
            execute(s, cmd)
        with pytest.raises(ValueError):
            agent(s, 1, second)
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="discovery_review", key="spring", expected=plan))
        assert review(s, plan)["pending"] == [second["entry"]]


def test_a_later_notice_cannot_be_a_silent_control():
    with database(now=START) as s:
        plan = begin(s)
        item = observe(s, plan, "后发", used=False)
        execute(
            s, dict(op="signal", role=1, key="后发", revision="v1", message="避免重做", urgent=True)
        )
        s.now += timedelta(days=7)
        with pytest.raises(ValueError):
            execute(s, dict(item, verdict="missed"))
        assert item["entry"] in review(s, plan)["unverified"]


def test_renaming_old_material_is_refused_across_windows():
    with database(now=START) as s:
        plan = begin(s)
        item = observe(s, plan, "材料A", change=True)
        s.now += timedelta(days=7)
        execute(s, item)
        other = execute(
            s, dict(op="discovery_plan", key="summer", days=2, followup_days=2, audit_every=1)
        )
        alias = dict(command(other["id"], "换名"), source="刊物材料Ａ")
        with pytest.raises(ValueError):
            execute(s, alias)


def test_unknown_can_only_be_resolved_by_an_explicit_follow_up():
    with database(now=START) as s:
        plan = begin(s)
        item = observe(s, plan, "延迟", change=True)
        s.now += timedelta(days=7)
        unknown = execute(s, dict(item, verdict="unknown", proof="尚在等待"))
        assert review(s, plan)["pending"] == [item["entry"]]
        with pytest.raises(ValueError):
            execute(s, item)
        execute(s, dict(item, previous=unknown["id"]))
        assert len(list(s.get("discovery_check"))) == 2
        assert review(s, plan)["lanes"]["core"]["effective"] == 1


def test_manual_weights_are_not_overridden_by_the_legacy_read_rate():
    with database(now=START) as s:
        plan = begin(s)
        values = [55, 30, 15]
        execute(s, dict(op="weights", values=values, evidence="本人调整"))
        for lane, minutes in zip(LANES, (20, 10, 5), strict=True):
            for i in range(5):
                observe(s, plan, lane + str(i), lane=lane, notify=i < 2, minutes=minutes)
        for day in (0, 3, 8):
            s.now = START + timedelta(days=day)
            assert assess(s)["suggestion"] == review(s, plan)["suggestion"] == values


@pytest.mark.parametrize(
    "choice,action", [("未提供", "换方案"), ("下周开工", "未知"), ("N/A", "新方案")]
)
def test_placeholder_choice_or_action_is_an_unresolved_observation(choice, action):
    with database(now=START) as s:
        plan = begin(s)
        cmd = command(plan, "空白")
        cmd["discovery"]["choice"] = choice
        entry = execute(s, cmd)["id"]
        execute(
            s,
            dict(
                op="outcome",
                key="空白",
                entry=entry,
                role=1,
                used=True,
                spent=1,
                proof="回执",
                decision=dict(read=True, interruption=0, action=action),
            ),
        )
        s.now += timedelta(days=7)
        assert review(s, plan)["unverified"] == [entry]


def test_a_different_discoverys_source_cannot_be_the_follow_up():
    with database(now=START) as s:
        plan = begin(s)
        first = observe(s, plan, "甲", notify=True, change=True)
        observe(s, plan, "乙")
        s.now += timedelta(days=7)
        with pytest.raises(ValueError):
            execute(s, dict(first, proof="刊物乙"))


def test_extra_silent_items_must_not_dilute_false_alarms():
    with database(now=START) as s:
        plan = begin(s)
        checks = []
        for lane, size, alerts, false, useful in (
            ("core", 8, 6, 3, 0),
            ("adjacent", 8, 3, 1, 2),
            ("open", 14, 2, 2, 10),
        ):
            for i in range(size):
                item = observe(
                    s, plan, lane + str(i), notify=i < alerts, change=i >= size - useful, lane=lane
                )
                checks.append(dict(item, verdict="irrelevant") if i < false else item)
        s.now += timedelta(days=7)
        for item in checks:
            execute(s, item)
        result = review(s, plan)
        assert result["suggestion"] == [60, 25, 15]
        assert result["lanes"]["open"]["notified"] == 2 and result["lanes"]["open"]["false_alarm"] == 2
