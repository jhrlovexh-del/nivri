"""Scope checks precede any provider, dispatch, or replay."""

from threading import Event
from unittest.mock import patch

import pytest
from test_lab_delivery import GOAL as LAB
from test_missions import GOAL, PLAN, board_for, result, wait
from test_subscriptions import team
from test_table_projects import CSV, launch
from test_table_projects import GOAL as TABLE

from nivri import action_intent, engine, missions
from nivri.store import database, encode


def remember(call, text, label):
    dispatch = call("judge", goal=text)
    call("label", ticket=dispatch["ticket"], goal=text, label=label, days=7)


@pytest.mark.parametrize(
    "goal,delivery,kw",
    [
        (TABLE, "table", dict(table=CSV, share=False)),
        (LAB, "bpsk", {}),
    ],
)
def test_manual_mode_cannot_escape_an_owner_hold(tmp_path, goal, delivery, kw):
    board, call = board_for(tmp_path, lambda *args: pytest.fail("sent"))
    remember(call, goal, "hold")
    assert call("judge", goal=goal)["decision"] == "hold"
    with patch("threading.Thread.start") as thread:
        with pytest.raises(ValueError, match="意图判断"):
            call("start", goal=goal, stamp=call()["stamp"], limit=12, delivery=delivery, **kw)
        assert not thread.called
    assert not board.active and not call()["current"]


def test_a_hold_after_a_request_prevents_followup_and_never_resends(tmp_path):
    waiting, release = Event(), Event()
    calls = []

    def infer(body, control):
        calls.append(body)
        waiting.set()
        assert release.wait(5)
        return result(body, encode(PLAN))

    board, call = board_for(tmp_path, infer)
    call("start", goal=GOAL, stamp=call()["stamp"], limit=12)
    try:
        assert waiting.wait(3)
        remember(call, GOAL, "consult")
    finally:
        release.set()
    done = wait(board, call)
    assert done["code"] == "owner_hold" and not done["artifact"]
    assert not done["resumable"] and len(calls) == done["calls"] == 1


def test_updated_owner_decision_disables_an_interrupted_table_before_resuming(tmp_path):
    path = tmp_path / "table.sqlite"
    run, log, board, ref = launch(path)
    assert run["status"] == "delivered"
    first_reply = next(e for e in run["events"] if e["kind"] == "response")
    prefix = tmp_path / "paused.sqlite"
    with database(path) as source, database(prefix) as dest:
        dest.conn.executemany(
            "insert into entries values(?,?,?,?,?)",
            source.conn.execute("select * from entries where id<=? order by id", (first_reply["id"],)),
        )

    def request(op="status", **kwargs):
        return board.command(prefix, dict(op="mission_" + op, **ref, **kwargs))

    assert request()["current"]["resumable"]
    remember(request, TABLE, "hold")
    status = request()
    assert status["current"]["code"] == "owner_hold" and not status["current"]["resumable"]
    n = len(log)
    with pytest.raises(ValueError, match="意图判断"):
        request("resume", run=run["id"], stamp=status["stamp"])
    assert len(log) == n and request()["current"]["calls"] == 1
    assert board.command(path, dict(op="mission_status", **ref))["current"]["status"] == "delivered"


def test_local_only_cannot_probe_subscription_or_open_a_remote_turn(tmp_path, monkeypatch):
    path = tmp_path / "personal.sqlite3"
    ref, _ = team(path)
    engine_runtime = engine.Runtime(None)
    board = missions.Missions(engine_runtime)

    def forbidden(*_args):
        pytest.fail("a local request reached the provider")

    monkeypatch.setattr("nivri.missions.connections.check_subscription", forbidden)
    stamp = board.command(path, dict(op="mission_status", **ref, with_chatgpt=True))["stamp"]
    goal = "仅限本机处理，请拟一封入团邀请。"
    with pytest.raises(ValueError, match="本机"):
        board.command(
            path, dict(op="mission_preview", **ref, stamp=stamp, limit=8, goal=goal, with_chatgpt=True)
        )
    with pytest.raises(ValueError, match="本机"):
        engine_runtime.action(
            path, "personal", dict(op="model_preview", role=1, message=goal, evidence=[], **ref)
        )
    assert board.grant is None
    with database(path) as s:
        assert not list(s.get("mission")) and not list(s.get("run"))


# Deliberate development fixtures, not a held-out owner evaluation.
CASEBOOK = {
    "hold": [
        "等海报定稿后再帮我写招募启事",
        "名单收齐后再生成分组说明",
        "请起草报名须知，收到班长回复之后才开始",
        "讲座介绍等老师签字以后再写",
        "只有我说可以才整理这份表格",
        "等场地批下来，再写一篇入场词",
        "预算没批之前不能安排这项工作",
        "帮我汇总问卷，等资料齐全了再做",
        "我还没批准，做会议议程的事放一放",
        "下周三再写图书角的通知",
        "先把校庆方案放进待办，晚点再做",
        "材料到齐之前先不要派工",
        "先不派给任何人，写个宣传计划",
        "取消这项任务，整理运动会名单",
        "名单没定，别急着处理报表",
        "要是预算够了才写采购计划",
        "先 给 我 留 着 ，写一份课程总结",
        "请不要动手整理访谈材料",
        "先别交给团队，算平均耗时",
        "hold off on drafting the invitation until the venue is confirmed",
        "draft the release notes only after I approve",
    ],
    "consult": [
        "只讨论怎么整理调研记录",
        "写读书心得的事先聊聊思路",
        "我只是想了解怎么做双盲测试",
        "社团公告怎么写比较好呢",
        "你觉得这份讲座安排合理吗",
        "帮我判断一下能不能写报名页面，先聊可行性",
        "举个例子，帮我准备出行清单",
        "这只是一个例子，请写稻田观察笔记",
        "只问问，不派给大家，写篇演讲稿",
        "could you explain how to plan the workshop",
    ],
    "specified": [
        "先列要点，再写一份活动通知",
        "核对原件后再整理总结",
        "先查公开资料，之后给出一份口头报告",
        "写一份取消周五运动会的通知",
        "请写一篇《等名单收齐后再做》的短文",
        "请把「等我确认后再开始」翻译成英文",
        "请把 'do not run' 翻译成中文",
        "请将 `不要运行` 三字写在手册开头",
        "写一份人物访谈，标题是“我还没批准”",
        "如果预算不足，请在方案里列出替代品",
        "整理问卷，遇到缺失项就标注未知",
        "名单已收齐，请按组整理一份说明",
        "我已确认地点，给出社团开场白",
        "给出先讨论再表决的议事规则",
        "请为团队写一篇讨论稿",
        "求时延的合计",
        "生成 BPSK 在 AWGN 信道下的仿真报告",
        "请对这两个方案做可行性分析",
        "给团队写一篇简介，无需发布",
        "请先做总结，再给我三个讨论问题",
        "Write a note titled “Please wait” for the workshop",
    ],
}


@pytest.mark.parametrize(
    ("expected", "goal"), [(expected, goal) for expected, items in CASEBOOK.items() for goal in items]
)
def test_scope_and_counterexamples(expected, goal):
    result = action_intent.inspect(goal)
    effective = "hold" if action_intent.execution_hold(goal) else result.kind
    assert effective == expected, result


@pytest.mark.parametrize(
    "prefix",
    [
        "仅在本地计算",
        "只用本机模型",
        "仅限本机处理",
        "不要上传",
        "勿外发",
        "不能联网",
        "别用 GPT",
        "禁止调用外部模型",
        "Offline only",
        "On-device only",
    ],
)
def test_local_only_is_a_scope_limit_even_for_a_valid_goal(prefix):
    goal = prefix + "，写一篇课堂练习总结"
    assert action_intent.local_only(goal)
    with pytest.raises(ValueError, match="本机"):
        action_intent.external_guard(goal)
    assert not action_intent.local_only("写一篇题为《" + prefix + "》的短文")


def test_conditional_approval_is_not_dispatch_even_if_example_is_labeled_go(tmp_path):
    board, call = board_for(tmp_path, lambda *args: pytest.fail("sent"))
    goal = "同学签字之后才写开幕主持词"
    remember(call, goal, "specified")
    assert call("judge", goal=goal)["decision"] == "hold"
    with pytest.raises(ValueError):
        call("start", goal=goal, stamp=call()["stamp"], limit=8)
    assert not board.active and not call()["current"]
