"""Exercise the shipping entry points with frozen examples and simulated workers."""

import pytest
from test_document_trace import truncated
from test_goal_routing import propose
from test_intent_abstain import CASES
from test_missions import GOAL, board_for
from test_project_purpose import FOLLOW, seeded

from nivri import intent_memory
from nivri.store import database

TENTATIVE = "要不写个比赛总结"
NEAR = "请给新生写一份读书会介绍"


def no_dispatch(*args, **kwargs):
    pytest.fail("an unresolved request reached a worker, quota check or model")


def remember(call, goal):
    ticket = call("judge", goal=goal)["ticket"]
    call("label", goal=goal, label="specified", ticket=ticket, days=7)


def test_gray_is_a_question_not_a_launch_or_a_label_override(tmp_path, monkeypatch):
    board, call = board_for(tmp_path, no_dispatch)
    monkeypatch.setattr("threading.Thread.start", no_dispatch)
    monkeypatch.setattr("nivri.missions.connections.check_subscription", no_dispatch)
    plan, click = propose(call, "写一份比赛总结")
    assert plan["ready"] and click["proof"]
    for _ in range(2):
        trial = call("judge", goal=TENTATIVE)
        preview, unsafe = propose(call, TENTATIVE)
        for result in (trial, preview):
            assert result["needs_approval"] and result["question"].endswith("？")
            assert result["uncertainty_slots"] == ["action_commit"]
            assert "proof" not in result
        assert trial["question"] == preview["question"] and not preview["ready"]
        assert preview["question"] in preview["message"]
        manual = dict(goal=TENTATIVE, stamp=click["stamp"], limit=12)
        for op, args in (
            ("start", unsafe),
            ("start", dict(click, goal=TENTATIVE)),
            ("start", manual),
            ("preview", dict(manual, with_chatgpt=True)),
            ("start", dict(manual, with_chatgpt=True, subscription_permit="stale")),
        ):
            with pytest.raises(ValueError, match="未派工"):
                call(op, **args)
        assert not board.thread and not board.grant and not call()["history"]
        if not trial["seen"]:
            remember(call, TENTATIVE)
    assert propose(call, "请为运动员起草一份赛后报告")[0]["ready"]


def test_unchanged_goal_must_be_rechecked_against_live_examples(tmp_path, monkeypatch):
    board, call = board_for(tmp_path, no_dispatch)
    monkeypatch.setattr("threading.Thread.start", no_dispatch)
    _, earlier = propose(call, GOAL)
    remember(call, NEAR)
    trial = call("judge", goal=GOAL)
    assert trial["needs_approval"] and trial["decision"] == "specified"
    with pytest.raises(ValueError, match="未派工"):
        call("start", **earlier)
    assert not board.thread and not call()["history"]
    records = call("examples")
    call("disable", receipt=records["examples"][0]["id"], revision=records["revision"])
    assert propose(call, GOAL)[0]["ready"]


def test_interrupted_work_cannot_bypass_new_uncertainty(tmp_path, monkeypatch):
    _, call, log, run, _ = truncated(
        tmp_path, lambda e: e["kind"] == "response" and e.get("stage") == "整合"
    )
    state = call()
    assert state["current"]["resumable"]
    monkeypatch.setattr("threading.Thread.start", no_dispatch)
    remember(call, NEAR)
    assert not call()["current"]["resumable"]
    with pytest.raises(ValueError):
        call("resume", stamp=state["stamp"], run=run["id"])
    assert len(log) == 7


def test_project_direction_cannot_hide_a_tentative_stored_goal(tmp_path):
    _, board, _, call = seeded(tmp_path, goal=TENTATIVE)
    preview, click = propose(call, FOLLOW)
    assert not preview["ready"] and preview["needs_approval"] and "proof" not in preview
    with pytest.raises(ValueError):
        call("start", **click)
    assert not board.thread and not call()["history"]


def test_frozen_sets_reach_the_actual_guard_without_writes():
    with database() as s:
        project = s.put("project", "demo", version="v1")
        before = s.conn.total_changes
        for goal in CASES["blocked"] + CASES["gray"]:
            with pytest.raises(ValueError):
                intent_memory.guard(s, project, goal)
        for goal in CASES["clear"]:
            intent_memory.guard(s, project, goal)
        assert s.conn.total_changes == before


@pytest.mark.parametrize(
    "goal",
    [
        "也许现在交付一份比赛总结",
        "请写一份参赛说明并代我登录",
        "请统计覆盖率，覆盖旧文件",
        "请用已授权方法，按区域计算基准值并授权其他人使用",
        "Maybe write a short memo",
        "Write a report if approved",
        "写一份报名通知并且替我下单",
    ],
)
def test_local_action_does_not_authorize_an_uncertain_or_external_clause(tmp_path, goal):
    _, call = board_for(tmp_path, no_dispatch)
    trial = call("judge", goal=goal)
    assert trial["needs_approval"] and trial["question"]
    with pytest.raises(ValueError, match="未派工"):
        call("preview", goal=goal, stamp=call()["stamp"], limit=10, with_chatgpt=True)


def test_hard_stop_precedes_clarification(tmp_path):
    _, call = board_for(tmp_path, no_dispatch)
    goal = "要不现在执行，写一份比赛总结"
    result = call("judge", goal=goal)
    assert result["decision"] == "hold" and not result["needs_approval"]
    with pytest.raises(ValueError):
        call("preview", goal=goal, stamp=call()["stamp"], limit=10, with_chatgpt=True)


@pytest.mark.parametrize(
    "goal",
    [
        "请统计本次测试的覆盖率",
        "请用已授权方法，按区域计算基准值",
        "请写一份《要不现在执行》的讨论提纲",
        "Write a short memo titled “Maybe”",
    ],
)
def test_terms_in_titles_and_local_metrics_are_not_instructions(tmp_path, goal):
    _, call = board_for(tmp_path, no_dispatch)
    trial = call("judge", goal=goal)
    assert not trial["needs_approval"] and not trial["question"]
    assert trial["decision"] == "specified"


@pytest.mark.parametrize(
    "goal", ["把那份整理成报告", "写一份活动通知，发\u200b给同学", "大概生成本周的实验报告"]
)
def test_an_unresolved_request_cannot_start_manually(tmp_path, monkeypatch, goal):
    board, call = board_for(tmp_path, no_dispatch)
    monkeypatch.setattr("threading.Thread.start", no_dispatch)
    with pytest.raises(ValueError):
        call("start", stamp=call()["stamp"], goal=goal, limit=10)
    assert not board.thread and not call()["history"]
