"""Every paragraph is evidence. Losing one, inventing an approval, or spending its budget must fail."""

from unittest.mock import patch

import pytest
from test_document_trace import modify
from test_missions import result
from test_section_planning import automatic

from nivri import section_editing as ed
from nivri import section_planning as plan
from nivri.store import encode

GOAL = "请为手工社团写一篇迎新主持稿。必须包含：入场、实践"
FIRST = "请把橙色名牌贴在左肩，和邻座交换姓名。"
SECOND = "请把方纸沿对角线折叠，展示成品。"
REVISION = "请把方纸沿对角线折叠，再展开并指给同桌看中间的折痕。"
FINAL = f"入场：{FIRST}\n实践：{SECOND}"
COMMENTS = {
    "入场": "橙色名牌便于初次见面的人互相辨认。",
    "实践": "对角线明确了操作方向，便于跟随演示。",
}
BRIEF = plan.sections(GOAL)


def check(decision="通过", title="实践", **changes):
    return dict(结论=decision, 重点栏目=title, 逐栏意见=COMMENTS | changes)


def actors(log, first=FIRST, second=SECOND, again=REVISION, opinions=None):
    def infer(body, control):
        stage = body["messages"][0]["content"].split("】")[0][1:]
        message = body["messages"][1]["content"]
        spec = body["response_format"]["schema"]
        assert spec["additionalProperties"] is False
        log.append((stage, message, control.config.port))
        if stage == "复核":
            assert all(
                x not in message
                for x in ("退回", "任务", "重点栏目", "前置成果", "原稿", "橙色名牌便于")
            )
            assert set(spec["properties"]["结论"]["enum"]) == {"通过", "返工", "证据不足"}
            answer = opinions.pop(0) if opinions else check()
        else:
            assert stage in ("执行", "局部返工")
            (label,) = spec["required"]
            assert label in ("入场", "实践")
            value = first if label == "入场" else second
            if stage == "局部返工":
                value = again
            answer = {label: value} if isinstance(value, str) else value
        return result(body, encode(answer))

    return infer


@pytest.mark.parametrize(
    "wrong",
    [
        {"入场": FIRST},
        {},
        {"实践": None},
        {"实践": SECOND, "入场": FIRST},
        "实践：请认真完成折纸练习。",
        "请给大家自行填写占位符。",
        "请注意",
        "请听大家说。\n入场：请大家接龙。",
        "请请请请请请",
        "手工能够提高动手能力和想象力。",
        FIRST,
    ],
)
def test_only_broken_group_is_repaired_before_review(tmp_path, wrong):
    log = []
    board, call, run = automatic(tmp_path, actors(log, second=wrong), GOAL)
    assert run["status"] == "delivered", run.get("code")
    assert run["artifact"]["text"] == FINAL.replace(SECOND, REVISION)
    assert [x[0] for x in log] == ["执行", "执行", "局部返工", "复核"]
    assert "修改依据" in log[-2][1] and (wrong == FIRST or FIRST not in log[-2][1])
    if wrong != FIRST:
        assert "待修内容" not in log[-2][1]
    assert all(s not in log[-1][1] for s in ("判断", "修改依据"))
    (back,) = [e for e in run["events"] if e["kind"] == "return"]
    assert back["part"] == 2 and back["affected"] == [2] and back["review"] is None
    with patch.object(board.runtime, "infer", side_effect=AssertionError):
        assert call()["current"]["artifact"] == run["artifact"]


@pytest.mark.parametrize(
    "bad",
    [
        {**check(), "逐栏意见": {"入场": COMMENTS["入场"]}},
        check(title="别处"),
        check(入场="很好，此处完成任务。"),
        check(实践=SECOND),
        check(实践="建议修改对角线的方向。"),
        check(实践="对角线缺乏说明，有误。"),
        check(入场=COMMENTS["实践"]),
        check(实践="对角线让人知道如何做。「字迹」生动。"),
        check(实践=FINAL),
        check(实践="对角线说明了方向。" + SECOND + "非常好。"),
        dict(verdict="通过", line=3, reason="对角线能帮助准确对齐。"),
    ],
)
def test_review_cannot_be_laundered_into_a_pass(tmp_path, bad):
    log = []
    _, _, run = automatic(tmp_path, actors(log, opinions=[bad, bad]), GOAL)
    assert run["code"] == "section_review" and run["calls"] == 4 and not run["artifact"]
    assert len([e for e in run["events"] if e["kind"] == "invalid"]) == 2
    assert not any(e["kind"] == "decision" for e in run["events"])


def test_missing_evidence_stops_even_with_spare_calls(tmp_path):
    _, _, run = automatic(tmp_path, actors([], opinions=[check("证据不足")]), GOAL)
    assert run["code"] == "uncertain" and run["calls"] == 3 and not run["artifact"]


def test_return_rewrites_only_the_named_source_and_needs_a_new_approval(tmp_path):
    rejected = check("返工", 实践="对角线折叠以后请解释如何查看折痕。")
    ok = check(实践="给同桌看折痕便于同伴检查操作。")
    log = []
    board, call, run = automatic(tmp_path, actors(log, opinions=[rejected, ok]), GOAL, limit=5)
    assert [x[0] for x in log] == ["执行", "执行", "复核", "局部返工", "复核"]
    assert "如何查看折痕" in log[3][1] and FIRST not in log[3][1]
    assert run["status"] == "delivered" and run["artifact"]["text"] == FINAL.replace(SECOND, REVISION)
    decisions = [e for e in run["events"] if e["kind"] == "decision"]
    before, after = decisions
    assert before["sha256"] != after["sha256"]
    assert after["review"] == run["artifact"]["review"]
    assert before["draft"] != after["draft"]
    assert all(x["line"] == i for i, x in enumerate(after["check"]["findings"], 1))
    modify(
        tmp_path / "personal.sqlite3",
        after["id"],
        lambda x: x["check"]["findings"][0].update(reason="已替换。"),
    )
    with patch.object(board.runtime, "infer", side_effect=AssertionError):
        assert not call()["current"]["artifact"]


@pytest.mark.parametrize("cap", [5, 6])
def test_serial_change_invalidates_reader_of_the_old_paragraph(tmp_path, cap):
    log = []
    amended = "请把橙色名牌贴在左肩，轮流向同伴做一句自我介绍。"
    opinions = [check("返工", "入场", 入场="请明确说明橙色名牌贴好以后怎样交流。"), check()]
    _, _, run = automatic(
        tmp_path,
        actors(log, again=amended, opinions=opinions),
        GOAL.replace("主持稿", "主持稿，逐段续写"),
        limit=cap,
    )
    assert FIRST in log[1][1]
    if cap == 5:
        assert run["code"] == "budget" and len(log) == 3 and not run["artifact"]
    else:
        assert run["status"] == "delivered" and len(log) == 6
        assert log[3][0] == "局部返工" and amended in log[4][1] and FIRST not in log[4][1]
        assert [e["affected"] for e in run["events"] if e["kind"] == "return"] == [[1, 2]]
        assert run["artifact"]["text"] == FINAL.replace(FIRST, amended)


def test_stalled_body_stops_before_reviewer(tmp_path):
    log = []
    _, _, run = automatic(tmp_path, actors(log, second="TODO", again="TODO"), GOAL)
    assert run["code"] == "stalled" and len(log) == 3 and not any(x[0] == "复核" for x in log)
    assert not run["artifact"]


def test_three_groups_with_counted_questions_keep_the_users_order_and_validate_types():
    goal = "写一份展品互动提纲。必须包含：开场、示范、讨论、结束。讨论提出两个问题"
    brief = plan.sections(goal)
    rules = ed.flow._shape(goal)
    assert rules == {"讨论": 2}
    assert brief["groups"][0]["labels"] == ["开场", "示范"]
    valid = {"示范": "展示拉绳如何控制灯光。", "开场": "先从舞台上的灯光谈起。"}
    data, defect = ed.screen(encode(valid), brief, brief["groups"][0], rules)
    assert not defect and list(data) == ["开场", "示范"]
    for invalid in [
        '{"讨论":"为什么这盏灯忽然暗了？"}',
        '{"讨论":"为什么它亮了？为什么它亮了？"}',
        '{"讨论":"为什么会不同？","讨论":"哪里需要改进？如何让灯泡变亮？"}',
        r'{"讨论":"\ud800为什么变暗了？如何让灯泡变亮？"}',
        '{"讨论":"为什么变暗了？如何让灯泡变亮？我来回答。"}',
    ]:
        assert ed.screen(invalid, brief, brief["groups"][1], rules)[1]
    assert not ed.screen(
        encode({"讨论": "为什么变暗了？如何让灯泡变亮？"}), brief, brief["groups"][1], rules
    )[1]
