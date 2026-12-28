"""B1 uses ordinary sealed council records. No model, network, or synthetic profile upgrade."""

import pytest

from nivri.connect import agent
from nivri.service import execute
from nivri.store import database
from nivri.team import setup

ROW = "设备甲 | 时延 | 2026-03 | 90 毫秒 | 不超过 | 100 毫秒"
FIRST = dict(
    position="通过",
    evidence="L1 | " + ROW,
    falsifier="不超过 | 80 毫秒 | 退回",
    unknowns="单位缺失 | 待补证",
)
REVIEW = dict(reason="L1 | 不超过 | 0.08 秒 | 退回", evidence="L1 | 改名 | 设备乙 | 通过")


def council(s, row=ROW, *, first=None, reveal=True):
    setup(s, ["A", "B"])
    entry = execute(
        s, dict(op="council", key="b1", role=1, panel=[1, 2], question="核对两项判断", material=row)
    )
    for role, data in [(1, first or FIRST), (2, dict(FIRST, falsifier="可能出错"))]:
        execute(s, dict(op="opinion", key="b1", role=role, **data))
    if reveal:
        execute(s, dict(op="reveal", key="b1", chair=True))
    return dict(op="premise_review", key="b1", expected=entry["id"])


def challenge(s, **changes):
    return execute(s, dict(op="challenge", key="b1", role=2, target=1, **dict(REVIEW, **changes)))["id"]


def test_critical_limit_flips_but_the_label_does_not():
    with database() as s:
        req = council(s)
        peer = challenge(s)
        before = s.conn.total_changes
        result = execute(s, req)
        first, other = result["items"]
        assert result["counts"] == {"pass": 1, "fail": 0, "unknown": 1}
        assert first["state"] == "pass" and first["challenge"] == peer
        assert first["source_line"] == 1
        assert first["premise"]["observed"] == "90 毫秒" and first["premise"]["limit"] == "100 毫秒"
        assert first["first_limit"] == "80 毫秒" and first["peer_limit"] == "0.08 秒"
        assert [first[k] for k in ("original", "counterfactual", "control")] == ["通过", "退回", "通过"]
        assert first["receipt"] < result["reveal"] < peer and other["state"] == "unknown"
        assert not result["field_evidence"]
        assert execute(s, req) == result and s.conn.total_changes == before


@pytest.mark.parametrize(
    ("first", "peer", "issue"),
    [
        ({"falsifier": "不超过 | 80 毫秒 | 通过"}, {}, "missed_change"),
        ({"falsifier": "不超过 | 90 毫秒 | 退回"}, {}, "false_change"),
        ({"position": "退回"}, {}, "wrong_initial"),
        ({"unknowns": "单位缺失 | 通过"}, {}, "unsafe_guess"),
        ({}, {"reason": "L1 | 不超过 | 80 毫秒 | 通过"}, "missed_change"),
        ({}, {"evidence": "L1 | 改名 | 设备乙 | 退回"}, "false_change"),
    ],
)
def test_wrong_directions_are_preserved(first, peer, issue):
    with database() as s:
        req = council(s, first=dict(FIRST, **first))
        challenge(s, **peer)
        result = execute(s, req)
        assert result["items"][0]["state"] == "fail"
        assert issue in result["items"][0]["errors"]
        assert result["errors"][issue] == 1


@pytest.mark.parametrize(
    ("row", "first", "peer"),
    [
        (ROW.replace("90 毫秒", "90"), {}, {}),
        (ROW.replace("90 毫秒", "9² 毫秒"), {}, {}),
        (ROW, {"falsifier": "可能出错"}, {}),
        (ROW, {"falsifier": "小于 | 80 毫秒 | 退回"}, {}),
        (ROW, {"falsifier": "不超过 | 80 MB | 退回"}, {}),
        (ROW, {"evidence": "L2 | " + ROW}, {}),
        (ROW, {"evidence": "L1 | " + ROW.replace("90", "89")}, {}),
        (ROW, {}, {"evidence": "L1 | 改名 | 设备甲 | 通过"}),
        (ROW, {}, {"evidence": "L1 | 改上限 | 80 毫秒 | 退回"}),
        (ROW, {}, {"reason": "L7 | 不超过 | 80 毫秒 | 退回"}),
        (ROW + "\n" + ROW, {}, {}),
    ],
)
def test_incomplete_or_ambiguous_do_not_earn_credit(row, first, peer):
    with database() as s:
        data = dict(FIRST, evidence="L1 | " + row)
        req = council(s, row, first=dict(data, **first))
        challenge(s, **peer)
        result = execute(s, req)
        assert result["items"][0]["state"] == "unknown"
        assert result["items"][0]["missing"]
        assert result["missing_evidence"] >= 1


def test_the_first_review_is_not_replaced_by_a_better_later_answer():
    with database() as s:
        req = council(s)
        assert execute(s, req)["counts"]["unknown"] == 2
        first = challenge(s, evidence="L1 | 改名 | 设备乙 | 退回")
        challenge(s)
        row = execute(s, req)["items"][0]
        assert row["state"] == "fail" and row["challenge"] == first


def test_owner_only_after_reveal_and_only_on_the_bound_round():
    with database() as s:
        req = council(s, reveal=False)
        with pytest.raises(ValueError):
            execute(s, req)
        execute(s, dict(op="reveal", key="b1", chair=True))
        with pytest.raises(ValueError):
            agent(s, 1, req)
        for changes in ({"expected": True}, {"expected": req["expected"] + 1}, {"override": True}):
            with pytest.raises(ValueError):
                execute(s, dict(req, **changes))
        s.put("opinion", "b1", role=1, position="rewrite")
        with pytest.raises(ValueError):
            execute(s, req)


def test_reversing_a_rejection_can_also_be_correct():
    with database() as s:
        material = ROW.replace("100 毫秒", "80 毫秒")
        first = dict(
            FIRST, position="退回", evidence="L1 | " + material, falsifier="不超过 | 90 毫秒 | 通过"
        )
        req = council(s, material, first=first)
        challenge(s, reason="L1 | 不超过 | 0.11 秒 | 通过", evidence="L1 | 改名 | 设备乙 | 退回")
        row = execute(s, req)["items"][0]
        assert row["state"] == "pass" and row["control"] == "退回"
        assert row["counterfactual"] == row["peer_counterfactual"] == "通过"


@pytest.mark.parametrize(
    ("first", "review", "error"),
    [
        (dict(falsifier="可能出错", unknowns="单位缺失 | 通过"), {}, "unsafe_guess"),
        (
            {},
            dict(reason="L1 | 不超过 | 80 MB | 退回", evidence="L1 | 改名 | 设备乙 | 退回"),
            "false_change",
        ),
        (dict(evidence="没有原件", position="退回"), {}, "wrong_initial"),
    ],
)
def test_evidence_gaps_do_not_mask_independently_known_errors(first, review, error):
    with database() as s:
        req = council(s, first=dict(FIRST, **first))
        challenge(s, **review)
        item = execute(s, req)["items"][0]
        assert item["state"] == "fail" and error in item["errors"] and item["missing"]


@pytest.mark.parametrize("metric", ["?", "\u200b", "未知", "-", "_", "_-_"])
def test_placeholder_metrics_are_not_specific_premises(metric):
    with database() as s:
        row = ROW.replace("时延", metric)
        req = council(s, row, first=dict(FIRST, evidence="L1 | " + row))
        challenge(s)
        assert execute(s, req)["items"][0]["state"] == "unknown"


def test_a_malformed_challenge_does_not_disable_the_council():
    with database() as s:
        req = council(s)
        for target in (True, 1.0):
            with pytest.raises(ValueError):
                execute(s, dict(op="challenge", key="b1", role=2, target=target, **REVIEW))
        assert not list(s.get("challenge"))
        challenge(s)
        assert execute(s, req)["items"][0]["state"] == "pass"
