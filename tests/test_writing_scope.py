"""A writing restriction is neither a second action nor permission to ignore a hold."""

import pytest
from test_goal_routing import propose
from test_missions import board_for, scripted, wait

from nivri import action_intent, goal_routing, writing_scope
from nivri.store import database


@pytest.mark.parametrize(
    "goal",
    [
        "给团队写一篇简介，无需发布",
        "请写一份取消周五运动会的通知",
        "请帮我起草一份关于取消下周例会的通知。",
        "请写一则取消明日讲座的公告。",
        "请撰写取消周末读书会的通知，禁止外发。",
        "无需发布，帮我写一篇展览简介。",
        "不用外发，请给社团写一份活动提纲。",
        "不必联网，给我写一份介绍。",
        "请勿上传，请写一份说明。",
        "帮我写一篇文稿；不允许对外发布；不要外发。",
        "禁止联网。请准备一份宣传稿。",
        "只在本机写一篇文章，不要发布。",
        "请写一篇标题为《取消》的文章，不要上传！",
        "请写一篇题为 `取消全部` 的简报，禁止发布。",
        "请写一份关于取消校园艺术节的通知，无需外发。",
        "写一篇团队简介",
        "请给社团写一个关于取消报名的通知，禁止联网。",
        "不用发布，写一篇《上传的方法》的介绍。",
        "起草一则取消今晚训练的通知，不必外发。",
    ],
)
def test_limited_drafts_are_local_and_keep_the_exact_goal(tmp_path, goal):
    log = []
    _, call = board_for(tmp_path, scripted(log))
    preview, cmd = propose(call, goal)
    assert preview["kind"] == "text" and cmd["goal"] == goal
    _, limits = writing_scope.classify(action_intent.visible(goal))
    if limits:
        assert "只在本机起草" in preview["message"]
        assert all(term in preview["message"] for term in limits)
    assert not log and not call()["history"]


@pytest.mark.parametrize(
    "goal",
    [
        "请写一份通知，然后发布",
        "请写一份通知，无需发布，然后上传",
        "不要发布，请写一份通知，同时发给同学",
        "请写一份取消周五运动会的通知，再上传",
        "帮我写一封邮件，先不发送",
        "不允许写一篇简介",
        "不要写一份取消会议的通知",
        "请勿写一篇文章",
        "禁止起草一份通知",
        "不用外发，不用写文章",
        "取消，请写一份会议通知",
        "请写一份通知，取消",
        "请写一份取消周五运动会的通知，这项任务取消",
        "请写一份取消本次任务的通知",
        "请写取消，下周运动会的通知",
        "请帮我取消周五运动会，写一份通知",
        "发布一篇团队简介，无需联网。",
        "请写一篇简介，不要只发布一份",
        "外发，给我写一个简介",
        "不必联网写一份通知",
        "请写一份通知，不要联网也要发布",
        "请给我写一份介绍，无需发布但要上传。",
        "请写一份通知，先不要外发。",
        "如果审核通过，请写一篇简介，无需发布",
        "不要上传，我只是想问可以写一篇简介吗？",
        "不要上传，请写一篇简介，等我确认再执行",
        "请写一份取消讲座的通知，先不执行",
        "请给我写一份简介，只举例，不要派工",
        "请写一份说明，禁止联网，再运行 BPSK 仿真",
        "请写一份简介，禁止上传，帮我付款",
        "请写一份公告，发出去",
        "请发布我写的一份简介",
        "禁止外发。请使用 ChatGPT 订阅写一份通知",
        "不必联网，请写一篇介绍，别写了",
        "请写一份通知，如果批准才发布",
        "如果要写一篇文章，无需发布",
        "请写一份通知，别动手",
        "不要外发，请问如何写一份介绍",
        "“请写一篇简介，无需发布”",
        "不允许上传，仅讨论怎么写一份通知",
        "请写一份通知，不用发布。不要执行。",
        "不允许对外发布活动通知的文章",
        "不要联网，等我同意再写一份介绍",
        "请写一份公告，无需发布。这只是举例",
        "请不要写一篇文章，无需发布。",
        "请只记录“写团队简介”，不要外发",
    ],
)
def test_no_execution_for_unrequested_or_forbidden_action(tmp_path, goal):
    log = []
    _, call = board_for(tmp_path, scripted(log))
    with pytest.raises(ValueError):
        propose(call, goal)
    assert not log and not call()["history"]


@pytest.mark.parametrize(
    "limit", ["请勿上传", "不必外发", "不允许联网", "不要对外上传", "禁止外发", "无需联网"]
)
def test_private_material_does_not_go_to_subscription(limit):
    with pytest.raises(ValueError, match="本机"):
        action_intent.external_guard("请写一篇简介，" + limit)


@pytest.mark.parametrize("goal", ["禁止起草一份通知", "请勿写一篇文章", "请不要写一则公告，无需发布"])
def test_manual_text_route_also_blocks_negated_generation(tmp_path, goal):
    log = []
    _, call = board_for(tmp_path, scripted(log))
    with pytest.raises(ValueError):
        call("start", stamp=call()["stamp"], goal=goal, limit=12)
    assert not log and not call()["history"]


def test_a_persistent_hold_cannot_be_erased_by_adding_a_scope_limit(tmp_path):
    log = []
    _, call = board_for(tmp_path, scripted(log))
    first = "请写一篇简介"
    _, pending = propose(call, first + "，禁止联网")
    ticket = call("judge", goal=first)
    call("label", goal=first, ticket=ticket["ticket"], label="hold", days=30)
    for goal in [first, first + "，禁止联网", "不必外发，" + first]:
        assert call("judge", goal=goal)["decision"] == "hold"
        with pytest.raises(ValueError):
            propose(call, goal)
    with pytest.raises(ValueError):
        call("start", **pending)
    assert not log and not call()["history"]


def test_changed_limit_invalidates_receipt_and_original_text_survives_dispatch(tmp_path):
    log = []
    board, call = board_for(tmp_path, scripted(log))
    goal = "请给新生写一份读书会提纲，禁止联网。"
    _, cmd = propose(call, goal)
    with pytest.raises(ValueError):
        call("start", **dict(cmd, goal=goal.replace("禁止联网", "不用外发")))
    assert not log
    call("start", **cmd)
    current = wait(board, call)
    assert current["goal"] == goal and current["status"] == "delivered"
    assert current["calls"] == len(log) and current["reworks"] == 1


def test_a_ban_never_masks_another_external_action_after_a_boundary(tmp_path):
    # Cross the finite vocabulary with a second, independently prohibited request.
    with database(tmp_path / "blank.sqlite3") as store:
        project = dict(key="sample", id=1)
        before = store.conn.total_changes
        for negation in ("无需", "不必", "请勿", "不允许", "禁止", "不要", "不用"):
            for verb in ("上传", "外发", "发布", "联网"):
                for punct in ("，", "；", "。", "\n"):
                    ban = negation + verb
                    core = "请写一份通知"
                    for allowed in (ban + punct + core, core + punct + ban):
                        assert goal_routing.identify(store, project, allowed, "") == "text"
                    for action in ("然后上传", "并发布", "外发", "再联网", "顺便付款"):
                        with pytest.raises(ValueError):
                            goal_routing.identify(
                                store, project, core + punct + ban + punct + action, ""
                            )
        assert store.conn.total_changes == before


def test_asking_about_a_draft_is_distinct_from_prohibiting_it():
    assert action_intent.inspect("请判断能不能写通知").kind == "consult"
    assert action_intent.inspect("不能写通知").kind == "hold"
