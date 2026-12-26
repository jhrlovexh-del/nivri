"""One goal, no hidden model classification. Test the exact dispatch and its negative controls."""

import base64
import io
import subprocess
import sys
import zipfile

import pytest
from test_missions import GOAL as DOC
from test_missions import board_for, scripted, wait
from test_selection_data import GOAL as CHOOSE
from test_selection_data import TABLE as OPTIONS
from test_selection_direct import room
from test_source_revisions import revise

from nivri.store import database

MEASURE = "找出丢包数/发包数最高的站点，求时延的平均值和中位数"
RAW = "站点,发包数,丢包数,时延\n北,65,13,9\n东,90,18,10\n西,21,3,92"


def propose(call, goal, **changes):
    args = dict(goal=goal, stamp=call()["stamp"], limit=12, source_ref=None) | changes
    summary = call("route", **args)
    return summary, dict(delivery="auto", proof=summary.get("proof"), **args)


def source(path, ref, body, label="观测"):
    with database(path) as s:
        return s.put(
            "note",
            ref["key"],
            project_id=ref["expected"],
            role=1,
            note_type="evidence",
            version="v1",
            message=body,
            source=label,
        )


def test_program_selects_a_single_source_and_never_silently_picks_the_more_convenient_one(tmp_path):
    path, board, ref, call, _ = room(tmp_path)
    source(path, ref, OPTIONS)
    selected = source(path, ref, RAW, "原件")
    summary, cmd = propose(call, MEASURE)
    assert summary["kind"] == "calculation" and summary["source"]["id"] == selected["id"]
    assert summary["limit"] == 0 and not call()["history"] and not board.thread
    source(path, ref, RAW.replace("65,13", "0,13"), "零分母")
    with pytest.raises(ValueError):
        call("start", **cmd)
    blocked, other = propose(call, MEASURE)
    assert not blocked["ready"] and len(blocked["choices"]) == 2 and not call()["history"]
    with pytest.raises(ValueError):
        call("start", **other)
    bad, chosen = blocked["choices"]
    with pytest.raises(ValueError):
        propose(call, MEASURE, source_ref=bad["hash"])
    _, cmd = propose(call, MEASURE, source_ref=chosen["hash"])
    call("start", **cmd)
    result = call()["current"]
    assert result["status"] == "delivered" and result["limit"] == result["calls"] == 0
    assert result["artifact"]["evidence"]["id"] == selected["id"]
    assert "并列" in result["artifact"]["text"] and "精确值 1/5" in result["artifact"]["text"]
    revise(path, ref, selected["id"], RAW.replace("13,9", "12,9"))
    assert call()["current"]["status"] == "superseded" and not call()["current"]["artifact"]
    with pytest.raises(ValueError):
        propose(call, MEASURE, source_ref=chosen["hash"])


def test_replay_pack_offline_and_fail_on_mutation(tmp_path):
    path, board, _, call, _ = room(tmp_path, bound=True)
    summary, cmd = propose(call, MEASURE + "\n" + RAW)
    assert summary["kind"] == "calculation" and not summary["source"]
    call("start", **cmd)
    run = call()["current"]
    assert not board.thread and run["id"] and not run["calls"]
    a = run["artifact"]
    assert a["rows"] == 3 and len(a["findings"]) == 3
    assert "37" in a["findings"][1]["result"] and a["findings"][2]["result"] == "10"
    target = tmp_path / "detached"
    target.mkdir()
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(a["archive"]))) as bundle:
        assert set(bundle.namelist()) == {"report.md", "evidence.json", "input.csv", "reproduce.py"}
        for name in bundle.namelist():
            (target / name).write_bytes(bundle.read(name))

    def replay():
        return subprocess.run(
            [sys.executable, "-I", "-B", "-S", "-X", "utf8", str(target / "reproduce.py")],
            cwd=tmp_path,
            encoding="utf8",
            capture_output=True,
            timeout=20,
        )

    result = replay()
    assert result.returncode == 0 and "复算完成 3" in result.stdout
    (target / "input.csv").write_text(RAW.replace("13,9", "12,9"), encoding="utf8")
    failed = replay()
    assert failed.returncode and "表内数据发生变化" in failed.stderr
    with database(path) as s:
        s.put("mission_event", str(run["id"]), action="extra")
    assert not call()["current"]["artifact"]


def test_auto_selects_local_program_and_keeps_subscriptions_out(tmp_path):
    path, board, ref, call, _ = room(tmp_path)
    pick = source(path, ref, OPTIONS)
    source(path, ref, RAW)
    preview, start = propose(call, CHOOSE)
    assert (
        preview["source"]["id"] == pick["id"]
        and preview["kind"] == "selection"
        and not preview["limit"]
    )
    for override in [
        dict(with_chatgpt=True),
        dict(limit=7),
        dict(goal=CHOOSE + " "),
        dict(proof="x"),
        dict(share=True),
    ]:
        with pytest.raises(ValueError):
            call("start", **(start | override))
    assert not call()["current"]
    call("start", **start)
    a = call()["current"]
    assert a["artifact"]["computed"]["decision"] == "乙" and not a["calls"] and not board.thread
    with pytest.raises(ValueError):
        call("start", **start)
    with pytest.raises(ValueError):
        propose(call, CHOOSE + "\n" + OPTIONS, source_ref=preview["source"]["hash"])


def test_model_team_still_plans_executes_reviews_and_revises_its_own_document(tmp_path):
    log = []
    board, call = board_for(tmp_path, scripted(log))
    for text in [
        "写一份 BPSK 仿真实验介绍",
        "请写一份《先别做决定》的讨论提纲",
        "为班会写一份关于收入平均值的发言稿",
    ]:
        preview, _ = propose(call, text)
        assert preview["kind"] == "text" and preview["limit"] == 12
    lab, _ = propose(call, "请运行 BPSK 误码率仿真实验")
    assert lab["kind"] == "bpsk" and "Docker" in lab["message"]
    assert not log and not call()["history"]
    # This one must require genuine open planning. Named sections use the separately tested compiler.
    summary, start = propose(call, DOC.partition("。")[0])
    assert summary["kind"] == "text"
    call("start", **start)
    current = wait(board, call)
    assert (
        current["delivery"] == "text" and current["status"] == "delivered" and current["reworks"] == 1
    )
    assert current["calls"] == len(log)
    assert any(e["kind"] == "response" and e["stage"] == "拆解" for e in current["events"])


@pytest.mark.parametrize(
    "goal",
    [
        "暂时别写，给我一份开会通知",
        "只是举例，给同事写一份开会通知",
        "假设我要写一份邀请，问一下先做什么",
        "给大家写一份通知可以吗",
        "写一篇文章然后提交到平台",
        "给老师写封邮件发给同学",
        "如果明天有空，帮我写一篇文章",
        "我在想要不要写个总结",
        "等我决定再写一份报告",
        "先写提纲，再运行 BPSK 仿真实验",
        "请运行 BPSK 仿真，改用瑞利信道",
        "列出公司的征信",
        "就照这个做",
        "请执行",
        "请核对预算",
        "写一份结果报告\n" + RAW,
        "给出时延的平均值",
        "帮我比较上次的表格",
        "选出合适的方案",
        "帮我写一封邮件，先不发送",
        "写个方案，顺便发布",
        "请写一份新闻稿并发布",
        "请替我发送一份新闻稿",
        "可以写一份新闻稿吗？",
        "用 ChatGPT 订阅写一份提纲",
    ],
)
def test_do_not_dispatch_questions_unknowns_external_effects_and_joint_tasks(tmp_path, goal):
    log = []
    board, call = board_for(tmp_path, scripted(log))
    with pytest.raises(ValueError):
        propose(call, goal)
    assert not log and not board.thread and not call()["history"]


@pytest.mark.parametrize(
    "start",
    ["想法先收着", "仅帮我记下", "只给我存着", "等我发话", "有空再写", "先放进待办", "先 不 分 析"],
)
def test_named_work_is_not_permission_to_begin_it(tmp_path, start, monkeypatch):
    log = []
    board, call = board_for(tmp_path, scripted(log))
    text = start + "，给班会写一份通知"
    stamp = call()["stamp"]
    trial = call("judge", goal=text)
    assert trial["execution_hold"] and "未派工" in trial["execution_hold"]
    with pytest.raises(ValueError):
        propose(call, text)

    def unexpected(*a, **kw):
        raise AssertionError("no model or subscription check permitted")

    monkeypatch.setattr("nivri.missions.connections.check_subscription", unexpected)
    for op, flags in [("start", {}), ("preview", {"with_chatgpt": True})]:
        with pytest.raises(ValueError):
            call(op, goal=text, stamp=stamp, limit=8, **flags)
    assert not board.thread and not log and not call()["history"]
    proposed, _ = propose(call, "给班会写一份《" + start + "》的发言稿")
    assert proposed["kind"] == "text"


def test_missing_external_service_never_stands_in_for_local_review(tmp_path):
    _, board, _, call, _ = room(tmp_path)
    for target in [DOC, "运行 BPSK 误码率仿真"]:
        with pytest.raises(ValueError, match="本机成员"):
            propose(call, target)
    assert not board.thread
