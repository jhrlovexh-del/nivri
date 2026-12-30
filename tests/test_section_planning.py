"""Compiled sections are program decisions. Member replies and final review must exist independently."""

from unittest.mock import patch

import pytest
from test_document_trace import modify
from test_goal_routing import propose
from test_missions import FINAL, GOAL, PLAN, board_for, result, scripted, wait

from nivri import mission_flow as flow
from nivri import section_planning as planning
from nivri.store import database, encode


def automatic(tmp_path, infer, goal=GOAL, *, limit=7, **workspace):
    board, call = board_for(tmp_path, infer, **workspace)
    preview, args = propose(call, goal, limit=limit)
    assert preview["kind"] == "text"
    call("start", **args)
    return board, call, wait(board, call)


def deliver(log):
    def infer(body, control):
        prompt = body["messages"]
        stage = prompt[0]["content"].split("】")[0][1:]
        message = prompt[1]["content"]
        log.append((stage, message, control.config.port))
        if stage == "执行":
            assert "新生" in message and "读书会" in message
            if "「开场」" in message:
                assert "「讨论」" not in message
                return result(body, encode({"开场": FINAL.splitlines()[0].split("：")[1]}))
            assert "「讨论」" in message and "「开场」" not in message
            return result(body, encode({"讨论": FINAL.splitlines()[1].split("：")[1]}))
        assert stage == "复核" and "共同目标" not in message and "前置成果" not in message
        return result(
            body,
            encode(
                dict(
                    重点栏目="讨论",
                    结论="通过",
                    逐栏意见={
                        "开场": "从最近的一本书入手降低参与门槛。",
                        "讨论": "引用原文能让新同学有依据地交流阅读感受。",
                    },
                )
            ),
        )

    return infer


@pytest.mark.parametrize("serial", [False, True])
def test_goal_names_and_order_are_not_grounds_for_a_second_model_request(tmp_path, serial):
    log = []
    goal = GOAL.replace("提纲", "提纲，逐段续写") if serial else GOAL
    board, call, run = automatic(tmp_path, deliver(log), goal)
    assert run["status"] == "delivered", run.get("reason")
    assert run["calls"] == 3 and [stage for stage, *_ in log] == ["执行", "执行", "复核"]
    first = next(row for row in log if "「开场」" in row[1])
    other = next(row for row in log if "「讨论」" in row[1])
    assert len({first[2], other[2], log[2][2]}) == 3
    assert (FINAL.splitlines()[0] in other[1]) is serial
    assert run["artifact"]["text"] == FINAL
    ev = run["events"]
    brief, plan = ev[:2]
    assert brief["kind"] == "brief" and plan["source"] == brief["id"]
    assert plan["tasks"][1]["after"] == int(serial)
    assert ev[-1]["kind"] == "contributions" and all(x["quote"] in FINAL for x in ev[-1]["rows"])
    assert any(row["kind"] == "assembly" and row["automatic"] for row in ev)
    with patch.object(board.runtime, "infer", side_effect=AssertionError):
        assert call()["current"]["artifact"] == run["artifact"]


@pytest.mark.parametrize("fault", ["brief", "plan", "assembly", "contributions", "version"])
def test_alterations_to_origin_or_contributions_cannot_survive_replay(tmp_path, fault):
    log = []
    board, call, run = automatic(tmp_path, deliver(log))
    path = tmp_path / "personal.sqlite3"
    if fault == "version":
        modify(path, run["id"], lambda obj: obj.update(planning="unknown"))
    else:
        event = next(x for x in run["events"] if x["kind"] == fault)
        modify(path, event["id"], lambda obj: obj.update(extra="posthoc"))
    with patch.object(board.runtime, "infer", side_effect=AssertionError):
        assert call()["current"]["status"] == "blocked"
        assert not call()["current"]["artifact"]


@pytest.mark.parametrize(
    "labels",
    [
        "开场、开场",
        "开场、讨论、讨论",
        "开场、  、回顾",
        "引言、引言 、讨论",
        "一节",
        "回顾、结尾、",
        "AA、aa",
        "讲课、讲课。必须包含：举例、练习",
    ],
)
def test_incomplete_or_duplicate_sections_are_not_silently_dropped(tmp_path, labels):
    log = []
    board, call = board_for(tmp_path, scripted(log))
    with pytest.raises(ValueError):
        propose(call, "给社团写一份讲座提纲。必须包含：" + labels)
    assert not log and not board.thread and not call()["history"]


@pytest.mark.parametrize("n", range(2, 11))
def test_grouping_keeps_the_original_order_and_content(n):
    labels = ["破题", "典故", "实践", "梳理", "提问", "演示", "观众反馈", "原理", "寄语", "合影"][:n]
    goal = "请写一篇展览发言稿。必须包含：" + "、".join(labels)
    b = planning.sections(goal)
    assert 2 <= len(b["groups"]) <= 3 and [k for g in b["groups"] for k in g["labels"]] == labels
    tasks = planning.descriptors(b)
    assert flow.parse_plan(encode(dict(tasks=tasks))) == tasks


def test_joining_does_not_invent_content_or_take_credit_for_shared_phrases():
    b = planning.sections(GOAL)
    a, z = FINAL.splitlines()
    assert planning.assemble(b, [dict(text=a), dict(text=z)]) == FINAL
    for x, y in [
        (z, a),
        (a, z + "\n" + a),
        (a, "讨论：待补充，请自行填写。"),
        (a, "讨论："),
        (a, "讨论：" + a.split("：", 1)[1]),
    ]:
        assert not planning.assemble(b, [dict(text=x), dict(text=y)])
    parts = [dict(id=i, text=a) for i in range(2)]
    tasks = [dict(index=i, role=i) for i in range(2)]
    assert all(not r["quote"] for r in planning.kept(GOAL, parts, tasks, FINAL))
    assert all(not r["quote"] for r in planning.kept(FINAL, [dict(id=0, text=z)], tasks[:1], FINAL))


@pytest.mark.parametrize(
    ("fault", "hint"),
    [
        ({"tasks": [dict(task="简介", after=0), dict(task="提问", after=0)]}, "4 至 180"),
        ({"tasks": [dict(task="写出开场白", after=1), dict(task="整理具体问题", after=0)]}, "引用自己"),
        ({"tasks": [dict(task="写开头段落", after=0)] * 2}, "重复"),
        ({"tasks": []}, "数组"),
    ],
)
@pytest.mark.parametrize("cap", [7, 8])
def test_retry_explains_the_actual_error_and_rechecks_the_result(tmp_path, fault, hint, cap):
    log = []
    model = scripted(log)
    seen = []

    def infer(body, control):
        if body["messages"][0]["content"].startswith("【拆解】"):
            seen.append(body)
            return result(body, encode(fault if len(seen) == 1 else PLAN))
        return model(body, control)

    board, call, run = automatic(tmp_path, infer, "请给新生写一份读书会提纲", limit=cap)
    assert len(seen) == 2 and hint in seen[1]["messages"][0]["content"]
    if cap == 7:
        assert run["status"] == "blocked" and run["code"] == "budget" and run["calls"] == 6
        assert not run["artifact"] and not any(stage == "返工" for stage, *_ in log)
    else:
        assert run["status"] == "delivered" and run["calls"] == 8 and run["reworks"] == 1
    defect = next(e for e in run["events"] if e["kind"] == "invalid")
    assert hint in defect["issue"] and not any(e["kind"] == "brief" for e in run["events"])


def test_prefix_can_resume_before_the_review_without_replaying_completed_work(tmp_path):
    log = []
    _, _, run = automatic(tmp_path, deliver(log), separate=False)
    key = next(e["id"] for e in run["events"] if e["kind"] == "assembly")
    path = tmp_path / "prefix.sqlite3"
    with database(tmp_path / "personal.sqlite3") as original, database(path) as other:
        other.conn.executemany(
            "insert into entries values(?,?,?,?,?)",
            original.conn.execute("select * from entries where id<=? order by id", (key,)),
        )
        project = other.last("project", "team")
    from nivri.engine import Runtime
    from nivri.missions import Missions

    board = Missions(Runtime(None, infer=deliver(log)))

    def call(kind="status", **changes):
        return board.command(
            path, dict(op="mission_" + kind, key="team", expected=project["id"], **changes)
        )

    preview = call()
    assert preview["current"]["resumable"]
    call("resume", stamp=preview["stamp"], run=run["id"])
    resumed = wait(board, call)
    assert resumed["status"] == "delivered" and resumed["artifact"]["text"] == FINAL
    assert len(log) == 4 and log[-1][0] == "复核"
