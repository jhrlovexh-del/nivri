"""A command without an object cannot open a new local or subscription run."""

from unittest.mock import patch

import pytest
from test_missions import workspace

from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.store import database


@pytest.mark.parametrize(
    "goal",
    [
        "按刚刚的来吧",
        "现在就做",
        "请开始",
        "继续上一次",
        "就按这个办。",
        "再来一遍",
        "先别开始写周报，只列出你还缺什么。",
        "比如请团队写一份开幕词",
        "等我确认后再写通知",
        "请问团队会怎么分工？",
    ],
)
def test_ambiguous_or_paused_text_does_not_dispatch(tmp_path, goal):
    path = tmp_path / "scope.sqlite"
    ref = workspace(path)
    board = Missions(Runtime(None))
    state = board.command(path, dict(op="mission_status", **ref))
    with patch("threading.Thread.start") as worker:
        with pytest.raises(ValueError):
            board.command(
                path, dict(op="mission_start", goal=goal, stamp=state["stamp"], limit=8, **ref)
            )
        assert not worker.called
    with database(path) as s:
        assert not list(s.get("mission"))


def test_quoted_content_is_not_an_instruction_to_stop():
    from nivri.action_intent import inspect

    for goal in [
        "请写一篇短文，题目是《先别开始》",
        "帮我写活动须知，原样保留「请勿大声喧哗」。",
        "请给社团写出开幕式主持词",
        "列出调研需要的资料，给一份可用清单",
    ]:
        assert inspect(goal).kind == "specified"
    assert inspect("先暂停，稍后再写").kind == "hold"
    assert inspect("按之前的方案继续").kind == "reference"
    assert inspect("能否先介绍一下工作流程？").kind == "consult"
