"""Exercise the shipping entry points with frozen examples and simulated workers."""

import pytest
from test_document_trace import truncated
from test_goal_routing import propose
from test_intent_abstain import CASES
from test_missions import GOAL, board_for
from test_project_purpose import FOLLOW, seeded
from test_subscriptions import team

from nivri import engine, intent_memory, missions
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


@pytest.mark.parametrize(
    "goal",
    [
        "请不要生成比赛总结",
        "别生成比赛总结",
        "别整理一份年度报告",
        "别帮我把周报整理成一份年度报告",
        "请不要对这批数据计算平均值",
        "请勿把上周的记录改写成一份摘要",
        "请勿整\u200b理一份活动报告",
        "Please do not write a summary",
        "请不要分析本周的实验数据",
        "请勿计算报名费用",
        "请勿整理一份年度报告",
        "老师确认后写一份比赛总结",
        "暂时没决定是否写一份比赛总结",
        "请写一份活动通知并传给同学",
        "写一份报名通知并替我交费",
        "能否写一份比赛总结",
        "先别制作社团简介",
        "写一份展览说明并走特殊渠道",
        "校方同意后，帮我整理一份活动总结",
        "请起草一份宣传稿，同时替我报名",
        "能不能帮我整理一份工作总结",
    ],
)
def test_refusal_across_local_and_configured_subscription(tmp_path, monkeypatch, goal):
    board, call = board_for(tmp_path, no_dispatch)
    path = tmp_path / "subscription.sqlite"
    ref, _ = team(path)
    paid = missions.Missions(engine.Runtime(None))
    monkeypatch.setattr("threading.Thread.start", no_dispatch)
    monkeypatch.setattr("nivri.missions.connections.check_subscription", no_dispatch)
    verdict = call("judge", goal=goal)
    assert verdict["decision"] in ("hold", "consult") or verdict["needs_approval"]
    try:
        plan, _ = propose(call, goal)
    except ValueError:
        pass  # Existing hard refusals have no preview.
    else:
        assert not plan["ready"] and "proof" not in plan
    with pytest.raises(ValueError):
        call("start", stamp=call()["stamp"], goal=goal, limit=12)
    stamp = paid.command(path, dict(op="mission_status", **ref, with_chatgpt=True))["stamp"]
    with pytest.raises(ValueError):
        paid.command(
            path, dict(op="mission_preview", **ref, goal=goal, stamp=stamp, limit=12, with_chatgpt=True)
        )
    assert not board.thread and not call()["history"] and not paid.grant


def test_a_topic_is_not_a_grant_or_a_hold(tmp_path):
    _, call = board_for(tmp_path, no_dispatch)
    for goal in (
        "请写一份有关授权管理的简介",
        "请写一份同时包含开场和讨论的读书会提纲",
        "请起草一份比赛通知并注明地点",
        "请写一份《老师确认后再做》的活动提纲",
        "请写一份《请勿整理》的内容简介",
    ):
        assert propose(call, goal)[0]["ready"]
    assert call("judge", goal="请写一份有关授权管理的简介并授权同学")["needs_approval"]


def test_manual_screen_never_mints_a_ticket_or_binding(tmp_path, monkeypatch):
    board, call = board_for(tmp_path, no_dispatch)
    monkeypatch.setattr("nivri.missions.connections.check_subscription", no_dispatch)
    assert call("screen", goal=GOAL) == {"ready": True}
    screen = call("screen", goal=TENTATIVE)
    assert screen["needs_approval"] and not screen["ready"] and screen["question"]
    assert not {"ticket", "permit", "proof"} & screen.keys()
    assert not call("screen", goal="不要写比赛总结")["ready"]
    with pytest.raises(ValueError):
        call("screen", goal=GOAL, with_chatgpt=True)
    assert not board.intents.pending and not board.grant and not call()["history"]


def test_correction_during_quota_check_prevents_a_late_permit(tmp_path, monkeypatch):
    path = tmp_path / "subscription.sqlite"
    ref, _ = team(path)
    board = missions.Missions(engine.Runtime(None))

    def call(op="status", **changes):
        return board.command(path, dict(op="mission_" + op, **ref, **changes))

    def change_intent(*args):
        remember(call, NEAR)
        return {}

    monkeypatch.setattr("nivri.missions.connections.check_subscription", change_intent)
    stamp = call(with_chatgpt=True)["stamp"]
    with pytest.raises(ValueError, match="最新范围"):
        call("preview", goal=GOAL, stamp=stamp, limit=12, with_chatgpt=True)
    assert not board.grant and not call()["history"]


def test_direct_negation_covers_the_supported_actions_without_matching_word_endings():
    verbs = (
        "撰写 起草 草拟 生成 制作 整理 改写 总结 润色 翻译 核对 检查 复核 校验 计算 统计 "
        "估算 分析 对比 筛选 选出 找出 汇总 分类 设计 提取 编制 排序 解释 讲解 列出 推荐 "
        "运行 模拟 开发 测试 归纳 校对 复算 比较 评估 归类 提炼 改成 核算 挑选"
    ).split()
    with database() as s:
        p = s.put("project", "demo", version="v1")
        for prefix in (
            "别",
            "不要",
            "请勿",
            "不用",
            "不要再",
            "禁止",
            "先别",
            "请你别",
            "暂不",
            "请先不要替我",
        ):
            for verb in verbs:
                with pytest.raises(ValueError):
                    intent_memory.guard(s, p, prefix + verb + "本周的实验报告")
        for clear in (
            "请分别统计每周的活动次数",
            "请识别生成的图片是否清晰",
            "请按类别统计本月支出",
            "请写一篇《别生成比赛总结》的介绍",
            "按设备分类，分别计算平均值",
            "不必联网，写一份读书会通知",
            "请把‘不要生成比赛总结’翻译成英文",
        ):
            intent_memory.guard(s, p, clear)
