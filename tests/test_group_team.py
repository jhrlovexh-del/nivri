"""Offline protocol checks. These replies are fixtures, never evidence for live models."""

import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from statistics import mean
from threading import Event

import pytest
from test_document_trace import modify
from test_goal_routing import propose, source
from test_selection_interruption import CHILD
from test_selection_team import room
from test_source_revisions import revise

from nivri import group_data, group_rules, portable, staging
from nivri import group_panel as panel
from nivri.store import database, encode

GOAL = "请两名本机成员根据项目样例，生成按设备计算耗时的 Python 工具。"
TABLE = """设备,时延,耗时
甲,1,4
甲,2,
甲,9,
乙,2,4
乙,6,
丙,5,8
丙,11,
丙,8,
未开放甲,7041,7043
未开放甲,7045,
未开放乙,100,250
未开放乙,200,
未开放乙,300,
未开放乙,400,
待处理,917123,
"""
WRONG = dict(algorithm="时延的中位数")
RIGHT = dict(algorithm="时延的平均")
HIT = dict(group="G1", value="2")
NO = dict(group="未发现", value="未发现")


def review(body):
    message = body["messages"][1]["content"]
    rows = message.split("另算一组输入　")[1].splitlines()[0]
    values = [Fraction(v) for v in re.findall(r"\(([^()]+)\)", rows)]
    return dict(value=str(mean(values)), verdict="通过")


def run(tmp_path, replies=(WRONG, RIGHT, HIT, RIGHT, review), table=TABLE, *, limit=5):
    def answer(stage, n):
        answer = replies[n - 1]
        return answer(seen[-1][1]) if callable(answer) else answer

    path, ref, board, seen, call, _, finish = room(tmp_path, answer)
    entry = source(path, ref, table)
    plan, cmd = propose(call, GOAL, limit=limit)
    assert plan["ready"] and plan["source"]["id"] == entry["id"]
    assert plan["limit"] == limit and not seen
    launch = call("start", **cmd)
    result = finish()
    assert result["id"] == launch["run"]
    return path, call, seen, result


def test_independent_proposals_witnessed_counterexample_and_review_of_the_exact_program(tmp_path):
    path, call, seen, result = run(tmp_path)
    assert result["status"] == "delivered", result["reason"]
    assert result["calls"] == 5 and result["reworks"] == 1
    assert [s for s, _ in seen] == [
        panel.BLIND,
        panel.BLIND,
        panel.CHALLENGE,
        panel.REVISE,
        panel.REVIEW,
    ]
    assert seen[0][1]["messages"] == seen[1][1]["messages"]
    assert seen[0][1]["model"] == seen[3][1]["model"] != seen[1][1]["model"]
    assert seen[2][1]["model"] == seen[4][1]["model"] == seen[1][1]["model"]
    assert all(not body["cache_prompt"] for _, body in seen)
    for hidden in ("7041", "7043", "7045", "917123", "未开放甲", "待处理", "仅本人"):
        assert hidden not in encode(seen)
    assert "应为 4" in encode(seen[3])
    result_data = result["group_result"]
    team = result_data["team"]
    assert team["credit"] == "复核人首答，主笔返工后也选中" and team["challenge"]["confirmed"]
    assert (
        team["author"]["proof"]
        != team["revision"]["proof"]
        == team["review"]["proof"]
        == result_data["proof"]
    )
    assert team["review"]["accepted"] and team["review"]["proof"][:12] in encode(seen[-1])
    assert len(team["review"]["choices"]) >= 3 and result_data["checked"]
    assert "复核人首答" in result["artifact"]["text"] and result["artifact"]["archive"]
    assert all(not e["text"] and e["sealed"] for e in result["events"] if e["action"] == "response")
    assert call()["current"] == result and len(seen) == 5
    out = tmp_path / "checked.jsonl"
    receipt = portable.export_checked(path, out)["deliveries"]
    assert staging.stage(out, tmp_path / "copy", expected=receipt["proof"])["deliveries"] == receipt


@pytest.mark.parametrize(
    "verdict,code",
    [
        ({"verdict": "通过", "value": "暂缓"}, "wrong"),
        ({"verdict": "通过"}, "unsigned"),
        (lambda b: dict(review(b), verdict="退回"), "returned"),
        (lambda b: dict(review(b), verdict="暂缓"), "returned"),
        (
            lambda b: dict(
                verdict="通过",
                value=next(
                    v
                    for v in b["response_format"]["schema"]["properties"]["value"]["enum"]
                    if v not in (review(b)["value"], "暂缓")
                ),
            ),
            "wrong",
        ),
    ],
)
def test_reject_missing_wrong_or_qualified_signoff_before_opening_holdout(tmp_path, verdict, code):
    path, call, seen, r = run(tmp_path, (RIGHT, RIGHT, NO, verdict))
    assert r["status"] == "blocked" and r["code"] == "group_" + code and not r["artifact"]
    assert not r["group_result"]["checked"] and "observations" not in r["group_result"]
    assert r["reworks"] == 0 and len(seen) == 4 and r == call()["current"]
    with database(path) as s:
        assert portable.inventory(s)


@pytest.mark.parametrize(
    "challenge,status",
    [
        (NO, "漏掉反例"),
        (dict(group="G1", value="4"), "组号或计算不符"),
        (dict(group="G1", value="暂缓"), "没有作出判断"),
    ],
)
def test_program_selection_gets_no_member_credit(tmp_path, challenge, status):
    _, _, _, r = run(tmp_path, (WRONG, WRONG, challenge, WRONG, review))
    assert r["status"] == "delivered"
    team = r["group_result"]["team"]
    assert team["credit"] == "仅程序选出，成员未提出" and team["challenge"]["status"] == status
    assert not team["challenge"]["confirmed"]


def test_failed_holdout_stops_without_returning_it_to_a_model(tmp_path):
    _, _, seen, r = run(tmp_path, (RIGHT, RIGHT, NO, review), TABLE.replace("7043", "7044"))
    assert r["status"] == "blocked" and r["code"] == "group_mismatch" and not r["artifact"]
    assert r["group_result"]["checked"] and "7044" not in encode(seen) and len(seen) == 4


@pytest.mark.parametrize(
    "stage,field",
    [
        ("request", "parents"),
        ("response", "model"),
        ("group_freeze", "proof"),
        ("group_decision", "seal"),
    ],
)
def test_spliced_proof_or_switched_member_retracts_zip(tmp_path, stage, field):
    path, call, seen, r = run(tmp_path)
    target = next(e for e in r["events"] if e["action"] == stage)
    modify(path, target["id"], lambda d: d.update({field: "changed"}))
    result = call()["current"]
    assert result["status"] == "blocked" and not result["artifact"] and len(seen) == 5


def test_local_only_preview_permissions_and_limit(tmp_path):
    _, _, board, seen, call, _, _ = room(tmp_path)
    goal = GOAL + "\n" + TABLE
    with pytest.raises(ValueError):
        propose(call, goal, limit=4)
    preview, cmd = propose(call, goal, limit=5)
    assert preview["limit"] == 5
    with pytest.raises(ValueError):
        call("start", **dict(cmd, goal=goal.replace("7043", "7045")))
    with pytest.raises(ValueError, match="预览"):
        call(
            "start",
            goal=GOAL,
            stamp=cmd["stamp"],
            limit=5,
            delivery="group_tool",
            table=TABLE,
            citation=None,
            previous_tool=None,
        )
    assert not seen and not board.thread
    other = tmp_path / "same"
    other.mkdir()
    _, _, _, _, same, _, _ = room(other, same=True)
    with pytest.raises(ValueError, match="本机成员"):
        propose(same, goal)


@pytest.mark.parametrize(
    "at",
    [
        "request",
        "response",
        "group_freeze",
        "group_math_request",
        "group_math_result",
        "group_decision",
    ],
)
def test_interruption_resumes_only_missing_actions(tmp_path, at):
    def answer(stage, n):
        if stage == panel.REVIEW:
            return review(seen[-1][1])
        return NO if stage == panel.CHALLENGE else RIGHT

    path, ref, board, seen, call, _, finish = room(tmp_path, answer)
    source(path, ref, TABLE)
    _, cmd = propose(call, GOAL)
    child = CHILD.replace(
        "text=sys.argv[4]",
        """text=(encode(dict(group="未发现",value="未发现")) if "开发反例" in body["messages"][0]["content"] else encode(dict(value="5", verdict="通过")) if "程序复核" in body["messages"][0]["content"] else sys.argv[4])""",
    )
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            child,
            str(Path(__file__).resolve().parents[1]),
            str(path),
            at,
            encode(RIGHT),
        ],
        input=encode(dict(op="mission_start", **ref, **cmd)).encode(),
        cwd=tmp_path,
        timeout=25,
        check=False,
    )
    assert result.returncode == 71
    info = call()
    prior = info["current"]
    args = dict(stamp=info["stamp"], run=prior["id"])
    assert prior["status"] == "interrupted" and not prior["artifact"]
    if at == "request":
        assert prior["code"] == "unresolved" and not prior["resumable"]
        with pytest.raises(ValueError, match="禁止重发"):
            call("resume", **args)
        assert not seen and not board.thread
    else:
        assert prior["resumable"]
        call("resume", **args)
        r = finish()
        assert r["status"] == "delivered" and r["calls"] == 4 and prior["calls"] + len(seen) == 4
        assert [stage for stage, _ in seen] == [
            panel.BLIND,
            panel.BLIND,
            panel.CHALLENGE,
            panel.REVIEW,
        ][prior["calls"] :]


def test_source_replaced_during_response_stops_routing(tmp_path):
    pause, release = Event(), Event()

    def answer(stage, n):
        pause.set()
        assert release.wait(10)
        return RIGHT

    path, ref, _, seen, call, _, finish = room(tmp_path, answer)
    original = source(path, ref, TABLE)
    _, cmd = propose(call, GOAL)
    call("start", **cmd)
    try:
        assert pause.wait(10)
        revise(path, ref, original["id"], TABLE.replace("7043", "7044"))
    finally:
        release.set()
    r = finish()
    assert r["status"] == "superseded" and not r["artifact"] and len(seen) == 1


def test_two_column_synthesis_keeps_operands_in_order_and_attributes_missing_answers(tmp_path):
    from test_group_rules import GOAL as goal
    from test_group_rules import UNIQUE

    def answer(stage, n):
        if stage == panel.REVIEW:
            body = seen[-1][1]
            fresh = body["messages"][1]["content"].split("另算一组输入　")[1].splitlines()[0]
            samples = [
                tuple(Fraction(v) for v in row.split(",")) for row in re.findall(r"\(([^()]+)\)", fresh)
            ]
            return dict(
                verdict="通过", value=str(sum(x for x, y in samples) / sum(y for x, y in samples))
            )
        if n == 1:
            return dict(algorithm="X的平均", left="—", right="流量")
        return dict(algorithm="(合计(X) ÷ 合计(Y))", left="流量", right="时长")

    path, ref, _, seen, call, _, finish = room(tmp_path, answer)
    source(path, ref, UNIQUE)
    _, cmd = propose(call, goal.replace("请", "请本机团队"))
    call("start", **cmd)
    result = finish()
    assert result["status"] == "delivered" and len(seen) == 4
    panel_data = result["group_result"]["team"]
    assert not panel_data["author"]["rule"] and not panel_data["challenge"]
    assert panel_data["revision"]["rule"] == ["group", "sum", 0, "/", 1]
    assert "复核人首答" in panel_data["credit"]


def test_ambiguity_withholds_both_review_input_and_holdout(tmp_path):
    table = TABLE.replace("甲,1,4\n甲,2,\n甲,9,", "甲,2,3\n甲,4,")
    _, _, seen, r = run(tmp_path, (RIGHT, WRONG, NO), table)
    assert r["code"] == "group_ambiguous" and r["group_result"]["question"]
    assert not r["artifact"] and len(seen) == 3 and not r["group_result"]["checked"]
    assert not r["group_result"]["team"]["review"]


def test_full_grammar_is_reachable_without_consulting_labels():
    for width in range(1, 5):
        fields = ("甲", "乙", "丙", "丁")[:width]
        for percent in (False, True):
            if percent and width < 2:
                continue
            menu, schema = panel.forms(fields, percent)
            assert set(menu.values()) == set(group_rules.space(width, percent))
            assert "暂缓" in schema["properties"]["algorithm"]["enum"]
    assert group_data.teamed(GOAL)
    assert group_data.instruction(GOAL.replace("两名本机成员", "本机团队")) == ("设备", "耗时")
