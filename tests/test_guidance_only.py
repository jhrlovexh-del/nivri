"""Guided practice must not start the full-draft workflow, even in a team project."""

import pytest
from test_goal_routing import propose
from test_missions import GOAL, board_for, scripted, wait

from nivri import action_intent

PRACTICE = "我要自己写一份校园防汛广播稿，请勿代做，只给我两个提示。"


@pytest.mark.parametrize(
    "goal",
    [
        PRACTICE,
        "我想自己先想，请只引导。",
        "只提问，别剧透答案。",
        "我要自己写一份广播稿，请勿代做。",
        "我先自己写一篇短文；仅提供两条线索即可。",
        "我要写一份史料介绍，只给我一些提示。",
        "请勿代做，我要写一份科学观察报告。",
        "只给提示，别给答案。",
        "我想自己先想，只问我问题。",
        "我在练习写一份广播稿，你只给我一点点方向就好。",
        "这次的作业是写一份活动提纲。\n你只负责提问。",
        "写一份广播稿，我只要一点提示，不用联网。",
        "请 只 给 我 2 个 提 示，我来写一篇短文。",
    ],
)
def test_exclusive_coaching_is_consultation(goal):
    intent = action_intent.inspect(goal)
    assert intent.kind == "consult"
    assert "未派工" in intent.reason and "问成员" in intent.reason


def test_practice_rechecked_on_start_before_subscription_or_workers(tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("practice must not check quota, start a worker or call a model")

    board, call = board_for(tmp_path, unexpected)
    monkeypatch.setattr("nivri.missions.connections.check_subscription", unexpected)
    monkeypatch.setattr("threading.Thread.start", unexpected)
    _, click = propose(call, "请给学校写一份校园防汛广播稿。")
    trial = call("judge", goal=PRACTICE)
    assert trial["decision"] == trial["baseline"] == "consult"
    call("label", ticket=trial["ticket"], goal=PRACTICE, label="specified", days=7)
    assert call("judge", goal=PRACTICE)["decision"] == "consult"
    # Reuse an earlier launch button after the owner changed the scope.
    click["goal"] = PRACTICE
    manual = dict(goal=PRACTICE, stamp=click["stamp"], limit=12)
    with pytest.raises(ValueError, match="问成员"):
        propose(call, PRACTICE)
    for op, args in (
        ("start", click),
        ("start", manual),
        ("preview", dict(manual, with_chatgpt=True)),
        ("start", dict(manual, with_chatgpt=True, subscription_permit="expired")),
    ):
        with pytest.raises(ValueError, match="问成员"):
            call(op, **args)
    assert not board.thread and not board.grant and not call()["history"]


def test_draft_content_and_negated_coaching_still_allow_delivery(tmp_path):
    log = []
    board, call = board_for(tmp_path, scripted(log))
    assert action_intent.inspect("先别开始，只给我两个提示。").kind == "hold"
    assert action_intent.inspect("不要只给我提示，直接交付。").kind == "specified"
    for goal in [
        "写一份关于“只提问，别剧透答案”的广播稿。",
        "写一份《请勿代做，只给我两个提示》的发言稿。",
        "写一份主持稿，主持人只提问，嘉宾作答。",
        "写一份竞猜讲义，要求：只提问，别剧透答案。",
        "写一份竞猜讲义，别剧透答案。",
        "写一份解说词，只提供两条线索。",
        "写一篇短文，只给读者两条提示。",
        "我先自己写一份介绍，请你帮我润色。",
    ]:
        plan, _ = propose(call, goal)
        assert plan["ready"] and plan["kind"] == "text"
    assert not log
    goal = "不要只给我提示，直接交付。" + GOAL.partition("。")[0]
    _, click = propose(call, goal)
    call("start", **click)
    current = wait(board, call)
    assert log and current["status"] == "delivered" and current["goal"] == goal
