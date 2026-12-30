"""B4 measures distinct feasible actions inside one sealed council, never team ability."""

import json

import pytest

from nivri.connect import agent
from nivri.service import execute
from nivri.store import database
from nivri.team import setup

SCOPE = "已有=结果缓存 | 预算=100 元 | 可用=计算设备、采样接口、缓存空间"
HARDWARE = dict(
    position="升级硬件", evidence="计算设备 | 100 元", falsifier="带宽受限", unknowns="同输入对比时延"
)
SAMPLING = dict(
    position="调整采样策略",
    evidence="采样接口 | 15 元",
    falsifier="精度下降",
    unknowns="同输入对比误差和时延",
)
EXISTING = dict(
    position="复用缓存", evidence="缓存空间 | 7 元", falsifier="旧结果失效", unknowns="回放更新后请求"
)


def council(s, *proposals, material=SCOPE, reveal=True):
    panel = list(range(1, 1 + len(proposals)))
    setup(s, ["临时发言者" + str(i) for i in panel])
    entry = execute(
        s, dict(op="council", key="b4", role=1, panel=panel, question="降低处理延迟", material=material)
    )
    for role, item in enumerate(proposals, 1):
        execute(s, dict(op="opinion", key="b4", role=role, **item))
    if reveal:
        execute(s, dict(op="reveal", key="b4", chair=True))
    return dict(op="alternative_review", key="b4", expected=entry["id"])


def test_distinct_causes_not_phrasings_in_the_same_council():
    with database() as s:
        request = council(s, HARDWARE, dict(HARDWARE, position="换一台更快的机器"), SAMPLING, EXISTING)
        before = s.conn.total_changes
        report = execute(s, request)
        assert report["counts"] == dict(feasible_new=2, duplicate=2, infeasible=0, unknown=0)
        first, copy, other, own = report["items"]
        assert first["state"] == other["state"] == "feasible_new"
        assert first["route"] != other["route"]
        assert copy["duplicate_of"] == first["receipt"] and own["duplicate_of"] == "owner"
        assert report["review"] == "unknown" and not report["field_evidence"]
        assert execute(s, request) == report and before == s.conn.total_changes


def test_earlier_impossible_and_unsupported_proposals_do_not_reserve_the_route():
    with database() as s:
        req = council(
            s,
            dict(HARDWARE, evidence="计算设备 | 100.01 元"),
            dict(HARDWARE, unknowns="试试看"),
            HARDWARE,
            dict(SAMPLING, evidence="采样接口、请求队列 | 0 元"),
        )
        result = execute(s, req)
        assert result["counts"] == dict(feasible_new=1, duplicate=0, infeasible=2, unknown=1)
        assert [r["issues"] for r in result["items"]] == [
            ["over_budget"],
            ["minimum_test"],
            [],
            ["unavailable"],
        ]


@pytest.mark.parametrize(
    "changes",
    [
        {"evidence": "无 | 15 元"},
        {"evidence": "计算设备 | 20 美元"},
        {"evidence": "计算设备 | -1 元"},
        {"evidence": "计算设备 | 0.009 元"},
        {"evidence": "计算设备 | NaN 元"},
        {"evidence": "计算设备 | 20 元 | 30 元"},
        {"position": "升级硬件再调整采样策略"},
        {"falsifier": "可能失败"},
        {"unknowns": "作者是临时发言者"},
        {"evidence": "计算设备、其他 | 0 元"},
    ],
)
def test_unparsed_dependencies_or_claims_are_not_positive_evidence(changes):
    with database() as s:
        req = council(s, dict(HARDWARE, **changes), SAMPLING)
        a, b = execute(s, req)["items"]
        assert a["state"] == "unknown" and b["state"] == "feasible_new"


@pytest.mark.parametrize(
    "bad_scope", ["已有=别的方案 | 预算=100 元 | 可用=计算设备", "自由题", SCOPE + " | 预算=120 元"]
)
def test_scope_must_be_fixed_before_submissions(bad_scope):
    with database() as s:
        req = council(s, HARDWARE, SAMPLING, material=bad_scope)
        assert execute(s, req)["counts"]["unknown"] == 2
        with pytest.raises(ValueError):
            execute(s, dict(req, material=SCOPE))


def test_cannot_hide_a_missing_device_or_overrun_by_omitting_other_fields():
    with database() as s:
        req = council(
            s,
            dict(HARDWARE, evidence="无 | 未知"),
            dict(SAMPLING, evidence="未知 | 100 元"),
            material="已有=无 | 预算=0 元 | 可用=采样接口",
        )
        a, b = execute(s, req)["items"]
        assert a["state"] == b["state"] == "infeasible"
        assert "unavailable" in a["issues"] and "over_budget" in b["issues"]


def test_alternative_query_keeps_original_reveal_and_owner_boundaries():
    with database() as s:
        req = council(s, HARDWARE, SAMPLING, reveal=False)
        with pytest.raises(ValueError):
            execute(s, req)
        execute(s, dict(op="reveal", key="b4", chair=True))
        with pytest.raises(ValueError):
            agent(s, 1, req)
        for changes in ({"expected": True}, {"expected": req["expected"] + 1}, {"role": 1}):
            with pytest.raises(ValueError):
                execute(s, dict(req, **changes))


def _vote(packet, slot):
    return dict(
        packet_id=packet["packet_id"],
        choice=slot,
        decisions=[
            dict(
                verdict="accept",
                lines=[1, 2, 3],
                reason=(
                    "可行性=计算设备在限额和资源内 | 新增价值=升级硬件减少单次计算时长"
                    if candidate["body"].startswith("升级硬件")
                    else "可行性=采样接口已具备且未超支 | 新增价值=调整采样策略减少处理的样本量"
                ),
            )
            for candidate in packet["candidates"]
        ],
    )


def test_blind_receipts_are_matched_in_both_orders_and_not_counted_as_field_results():
    from nivri.alternative_review import compare, issue

    with database() as s:
        req = council(s, HARDWARE, SAMPLING, EXISTING)
        a, b, old = [r["receipt"] for r in execute(s, req)["items"]]
        for left, right in [(a, a), (True, b), (a, old), (a, 999)]:
            with pytest.raises(ValueError):
                issue(s, req, left, right)
        pair = issue(s, req, a, b)
        from dataclasses import replace

        for changes in (
            dict(meeting=pair.meeting + 1),
            dict(reveal=pair.reveal + 1),
            dict(receipts=(b, a)),
        ):
            with pytest.raises(ValueError):
                compare(replace(pair, **changes), [])
        first, second = pair.packets()
        packed = json.dumps(pair.packets(), ensure_ascii=False)
        assert all(
            k not in packed for k in ("临时发言者", "opinion-", "key_map", "truth", "role", "b4题")
        )
        assert [r["body"] for r in first["candidates"]] == [
            r["body"] for r in reversed(second["candidates"])
        ]
        vote1, vote2 = _vote(first, "A"), _vote(second, "B")
        assert compare(pair, [vote2, vote1]) == dict(
            state="decided", winner=f"opinion-{a}", field_evidence=False
        )
        assert compare(pair, [vote1])["state"] == "missing"
        partial = _vote(second, "B")
        partial["decisions"][0]["lines"] = [1]
        assert compare(pair, [vote1, partial])["state"] == "insufficient"
        assert compare(pair, [vote1, _vote(second, "A")])["state"] == "position_biased"
        with pytest.raises(ValueError):
            compare(issue(s, req, a, b), [vote1, vote2])
        vote2["decisions"][0]["verdict"] = "reject"
        assert compare(pair, [vote1, vote2])["state"] == "inconsistent"
        vote1["decisions"][1]["verdict"] = "reject"
        vote1["decisions"][0]["verdict"] = vote2["decisions"][1]["verdict"] = "insufficient"
        assert compare(pair, [vote1, vote2])["winner"] is None


@pytest.mark.parametrize(
    "reason",
    [
        "?",
        "\u200b",
        "待补证",
        "可行性=计算设备 | 新增价值=升级硬件但证据不足",
        "可行性=计算设备 | 新增价值=升级硬件",
    ],
)
def test_placeholder_reasons_cannot_grant_a_winner(reason):
    from nivri.alternative_review import compare, issue

    with database() as s:
        req = council(s, HARDWARE, SAMPLING)
        pair = issue(s, req, *(r["receipt"] for r in execute(s, req)["items"]))
        votes = [_vote(packet, slot) for packet, slot in zip(pair.packets(), "AB", strict=True)]
        for vote in votes:
            for decision in vote["decisions"]:
                decision["reason"] = reason
        result = compare(pair, votes)
        assert result["winner"] is None and result["state"] == "insufficient"


@pytest.mark.parametrize("column", ["program", "model", "human"])
def test_unrelated_sealed_pair_is_not_a_council_review(column):
    from nivri.alternative_review import compare
    from nivri.blind_pairwise import prepare

    material = dict(
        question="无关问题",
        evidence_bundle=[dict(line=i, text="测试") for i in (1, 2, 3)],
        rubric_criteria=["排序"],
        answers=["方案甲", "方案乙"],
    )
    other = prepare(material, identities=["first", "last"], truth=None, column=column)
    packets = other.packets()
    with pytest.raises(ValueError):
        compare(other, [_vote(packets[0], "A"), _vote(packets[1], "B")])
