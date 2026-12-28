"""Replay, independence and denial on the tool-assisted path."""

import pytest
from test_document_trace import modify
from test_group_team import HIT, NO, RIGHT, TABLE, WRONG, review, run

from nivri import group_calculator, portable
from nivri.store import database, encode


def assisted(tmp_path, replies=(WRONG, RIGHT, HIT, RIGHT, review), table=TABLE):
    return run(tmp_path, replies, table, limit=6)


def test_review_tied_to_blind_request_and_its_exact_result(tmp_path):
    path, call, seen, r = assisted(tmp_path)
    assert r["status"] == "delivered" and r["calls"] == 5
    assert "原稿读数 2　参考值 4" in encode(seen[2])
    assert "不符合的开发组有 0 个" in encode(seen[3])
    assert "计算器" not in encode(seen[0])
    assert "指定独立计算器" in encode(seen[1])
    assert "试算结果" not in encode(seen[1:4])
    team = r["group_result"]["team"]
    calc = team["calculation"]
    assert calc["independent"] and calc["matches"] and calc["role"] == team["critic"]["role"]
    assert calc["selection"] == team["critic"]["receipt"] and calc["rule"] == ["single", "mean", 0]
    assert calc["value"] == team["review"]["value"] == team["review"]["expected"]
    assert "本组试算结果　" + calc["value"] in encode(seen[-1])
    assert "独立心算" in r["artifact"]["text"]
    assert all(
        text not in encode(seen) for text in ("7041", "7043", "7045", "917123", "未开放甲", "待处理")
    )
    events = {e["id"]: e for e in r["events"]}
    assert events[calc["receipt"]]["request"] == calc["request"]
    assert events[calc["request"]]["choice"] == calc["selection"]
    assert events[events[team["review"]["receipt"]]["request"]]["parents"] == [calc["receipt"]]
    assert call()["current"] == r and len(seen) == 5
    assert portable.export_checked(path, tmp_path / "tool.jsonl")["deliveries"]


def test_revised_method_is_never_credited_as_independent(tmp_path):
    _, _, seen, r = assisted(tmp_path, (WRONG, WRONG, HIT, RIGHT, RIGHT, review))
    assert r["status"] == "delivered" and r["calls"] == 6
    assert [stage for stage, _ in seen][-2:] == ["试算申请", "程序复核"]
    assert "return mean(c0)" in encode(seen[-2]) and "本组试算结果" not in encode(seen[-2])
    team = r["group_result"]["team"]
    assert not team["calculation"]["independent"]
    assert team["calculation"]["selection"] != team["critic"]["receipt"]
    assert team["credit"] == "主笔返工" and "看过源码后重新选择" in r["artifact"]["text"]


@pytest.mark.parametrize(
    "choice,state",
    [
        (WRONG, "different"),
        (dict(algorithm="暂缓"), "declined"),
        (dict(algorithm="其他", path="example.csv"), "declined"),
    ],
)
def test_no_calculator_or_unusable_program_cannot_authorize_release(tmp_path, choice, state):
    _, _, seen, r = assisted(tmp_path, (RIGHT, WRONG, NO, choice))
    assert r["status"] == "blocked" and r["code"] == "group_" + state
    study = r["group_result"]
    assert not study["checked"] and not r["artifact"] and not study["team"]["review"]
    calc = study["team"]["calculation"]
    assert calc["matches"] is False and calc["state"] == state and len(seen) == 4
    assert ("receipt" in calc) == (state == "different")


def lie(body):
    correct = review(body)["value"]
    alternate = next(
        v
        for v in body["response_format"]["schema"]["properties"]["value"]["enum"]
        if v not in ("暂缓", correct)
    )
    return dict(value=alternate, verdict="通过")


@pytest.mark.parametrize(
    "reply,reason",
    [
        (lie, "wrong"),
        (lambda b: dict(review(b), verdict="退回"), "returned"),
        (lambda b: dict(review(b), verdict="暂缓"), "returned"),
        (dict(verdict="通过"), "unsigned"),
    ],
)
def test_tool_output_is_not_a_signature(tmp_path, reply, reason):
    _, _, seen, r = assisted(tmp_path, (RIGHT, RIGHT, NO, reply))
    study = r["group_result"]
    assert r["code"] == "group_" + reason and not r["artifact"] and not study["checked"]
    assert study["team"]["calculation"]["matches"] and not study["team"]["review"]["accepted"]
    assert len(seen) == 4 and not r["reworks"]


@pytest.mark.parametrize(
    "stage,field",
    [
        ("group_math_request", "choice"),
        ("group_math_request", "subject"),
        ("group_math_request", "inputs"),
        ("group_math_result", "request"),
        ("group_math_result", "value"),
        ("group_math_result", "binding"),
    ],
)
def test_math_chain_rejects_replacement(tmp_path, stage, field):
    path, call, seen, r = assisted(tmp_path)
    event = next(e for e in r["events"] if e["action"] == stage)
    modify(path, event["id"], lambda d: d.update({field: "changed"}))
    state = call()["current"]
    assert state["code"] == "group_invalid" and not state["artifact"] and len(seen) == 5
    with database(path) as s, pytest.raises(ValueError):
        portable.inventory(s)


def test_distinct_calculation_output_cannot_override_program(monkeypatch, tmp_path):
    original = group_calculator.calculate
    monkeypatch.setattr(group_calculator, "calculate", lambda *args: original(*args) + 1)
    _, _, seen, r = assisted(tmp_path, (RIGHT, RIGHT, NO))
    assert r["code"] == "group_inconsistent" and not r["artifact"] and len(seen) == 3
    assert not r["group_result"]["checked"]


def test_opening_frozen_cases_still_requires_matching_source(tmp_path):
    _, _, seen, r = assisted(tmp_path, (RIGHT, RIGHT, NO, review), table=TABLE.replace("7043", "7044"))
    assert r["code"] == "group_mismatch" and r["group_result"]["checked"]
    assert "7044" not in encode(seen) and not r["artifact"]
