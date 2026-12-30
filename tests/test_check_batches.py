from copy import deepcopy

import pytest
from test_check_search import closed_cases

from nivri import check_batches as batches
from nivri import check_search as cs

PIECES = "批次,总件数(件),未送检(件),送检不合格(件)\n甲,124,10,14\n乙,0,0,0"
NETWORK = "场次,总时长(分钟),未接通(秒),接通后中断(毫秒)\n场一,1.25,10,5000"
SERIAL = "任务,总时长(秒),执行串行调用(毫秒),复核串行调用(毫秒),误差上限(毫秒)\n甲,2.15,1000,1000,8\n乙,2.18,1100,900,8"


@pytest.fixture(scope="module")
def program():
    return cs.learn(closed_cases(), set(), "selection")["program"]


@pytest.mark.parametrize(
    "goal,csv,expected",
    [
        ("核对合格件数是否不少于100件", PIECES, [(100, "成立"), (0, "不成立")]),
        ("判断合格件数是否达标", PIECES, [(100, "证据不足"), (0, "证据不足")]),
        ("核对合格件数是否大于 0 件。", PIECES, [(100, "成立"), (0, "不成立")]),
        ("核对可用时长是否不少于1分钟", NETWORK, [(60000, "成立")]),
        ("检查可用时长是否大于60秒", NETWORK, [(60000, "不成立")]),
        ("核对非调用时长是否不超过150毫秒", SERIAL, [(150, "证据不足"), (180, "不成立")]),
        ("核对非调用时长是否小于0.158秒", SERIAL, [(150, "证据不足"), (180, "不成立")]),
        ("核对非调用时长是否不超过0.158秒", SERIAL, [(150, "成立"), (180, "不成立")]),
    ],
)
def test_structural_match_and_independent_measurement(program, goal, csv, expected):
    plan = batches.prepare(goal, csv)
    baseline = batches.measure(plan)
    transferred = batches.measure(plan, program)
    assert transferred["rows"] == baseline["rows"]
    assert baseline["mode"] == "direct" and transferred["mode"] == "checked", transferred["reason"]
    assert [(x["value"], x["decision"]) for x in transferred["rows"]] == expected
    assert all(x["high"] >= x["value"] >= x["low"] >= 0 for x in baseline["rows"])
    assert transferred["calls"] == 0
    if csv == SERIAL:
        assert [transferred["rows"][0][k] for k in ("low", "high")] == [142, 158]


def test_select_by_behavior_ignore_historical_subject_order_and_fall_back(program, monkeypatch):
    rearranged = deepcopy(program)
    rearranged["value"].reverse()
    plan = batches.prepare("检查可用时长是否大于12秒", NETWORK)
    index = batches.select(rearranged)
    assert index != batches.select(program) and rearranged["value"][index] == [1, -1, -1, 0]
    assert batches.measure(plan, rearranged)["mode"] == "checked"
    rearranged["value"][index] = [1, 1, -1, 0]
    assert batches.select(rearranged) is None
    original = cs.isolate

    def fail(req):
        out = original(req)
        out[0][0] += 1
        return out

    monkeypatch.setattr(cs, "isolate", fail)
    result = batches.measure(plan, program)
    assert result["mode"] == "reverted" and result["reason"] == "disagreement"
    assert result["rows"] == batches.measure(plan)["rows"]


@pytest.mark.parametrize(
    "goal,data",
    [
        ("核对可用时长是否小于1件", NETWORK),
        ("核对可用时长是否小于1秒", NETWORK.replace("未接通", "掉线")),
        ("核对可用时长是否小于1秒", NETWORK.replace("1.25", "0.000001")),
        ("核对可用时长是否大于10秒", NETWORK.replace("5000", "-1")),
        ("不执行，核对可用时长是否大于1秒", NETWORK),
        ("核对合格件数是否不超过12件", PIECES.replace("14", "140")),
        ("核对合格件数是否不超过12件", PIECES.replace("10", "")),
        ("核对合格件数是否不超过12件", PIECES.replace("甲", "=3+3")),
        ("核对合格件数是否不超过12件", PIECES.replace("乙", "甲")),
        ("核对合格件数是否不超过12件", PIECES.replace("件", "分钟")),
        ("核对合格件数是否不超过12件", PIECES.replace("124", "124.5")),
        ("核对非调用时长是否不少于0秒", SERIAL.replace("串行", "并行")),
        ("核对非调用时长是否不少于0秒", SERIAL.replace("误差上限", "精度未知")),
    ],
)
def test_overlapping_losses_unsupported_units_no_intent_and_dangerous_rows_stop(goal, data):
    with pytest.raises(ValueError):
        batches.prepare(goal, data)
