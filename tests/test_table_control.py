"""Negative and positive controls for local data delivery, permission and reuse."""

import pytest
from test_missions import workspace
from test_table_projects import CSV, GOAL, launch

from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.store import database


@pytest.mark.parametrize("ambiguous", ["计算值", "和值", "分析值", "求值", "值的"])
def test_column_name_cannot_disappear_into_command_words(ambiguous):
    from nivri import table_plan as t

    table = f"{ambiguous},值\n5,100\n4,300"
    goal = f"求{ambiguous}最大值"
    with pytest.raises(ValueError, match="列名"):
        t.prepare(goal, table)
    result = t.prepare(f"求({ambiguous})的最大值", table)
    assert result.questions["q1"] == (("col", ambiguous), "最大值")


def test_plan_changes_with_goal_and_malformed_formulas_are_rejected():
    from nivri import table_plan as t

    s = t.prepare("找出|丢包数/发包数-时延|的最大值和最低值，计算时延的趋势", CSV)
    graph, nodes = t.build(s, "q2")
    assert graph.steps[-1].after == ("q2", "q1", "q3")
    assert any(node[0] == "abs" for node in nodes.values())
    assert t.verify(s, "q3", "趋势", "逐项")["value"]["exact"] == "1/0/1"
    one = t.prepare("统计时延的合计", CSV)
    assert len(t.build(one, "q1")[0].steps) == 3
    assert t.verify(one, "q1", "合计", "逐项")["value"]["exact"] == "69"
    for goal in (
        "求时延的平均值并忽略东",
        "求丢包数/的最大值",
        "求abs(时延)的最大值",
        "计算时延.__class__的总和",
        "求(时延+发包数的最高",
        "求时延的求和和合计",
    ):
        with pytest.raises(ValueError):
            t.prepare(goal, CSV)


def test_different_reviewer_cannot_pass_by_copying_wrong_number(tmp_path):
    def lie(stage, reply, n):
        return dict(reply, larger="10") if stage == "盲核分子" else reply

    run, _, _, _ = launch(tmp_path / "bad-review.sqlite", override=lie)
    assert run["code"] == "table_review" and not run["artifact"]


def test_only_reviewed_branch_rewritten(tmp_path):
    def return_mean(stage, reply, n):
        if stage == "核对数据" and n == 6:
            return dict(reply, target="q2", verdict="返工")
        if stage == "选择算法" and n == 7:
            return dict(reply, method="排序")
        return reply

    run, history, _, _ = launch(tmp_path / "repair.sqlite", override=return_mean)
    assert run["status"] == "delivered" and run["reworks"] == 1
    assert [v[0] for v in history[6:]] == ["选择算法", "盲核分子", "核对数据"]
    plan = next(e for e in run["events"] if e["kind"] == "plan")["tasks"]
    bad = next(e for e in run["events"] if e["kind"] == "return")
    assert {r["key"] for r in plan if r["index"] in bad["affected"]} == {"q2", "summary"}


def test_refuse_unknown_sends_and_repeat_budget(tmp_path):
    path = tmp_path / "closed.sqlite"
    ref = workspace(path)
    board = Missions(Runtime(None))
    stamp = board.command(path, dict(op="mission_status", **ref))["stamp"]
    cmd = dict(goal=GOAL, table=CSV, share=False, delivery="table", stamp=stamp, limit=12, **ref)
    for extra in [
        dict(op="mission_start", with_chatgpt=True),
        dict(op="mission_preview", with_chatgpt=True),
        dict(op="mission_start", share=1),
        dict(op="mission_start", methods={}),
    ]:
        with pytest.raises(ValueError):
            board.command(path, cmd | extra)
    with pytest.raises(ValueError):
        board.command(
            path, cmd | {"op": "mission_start", "goal": GOAL + "，求发包数的最小值", "limit": 5}
        )
    with database(path) as s:
        assert not list(s.get("mission"))


def mistake(stage, value, count):
    if stage == "选择算法" and count == 2:
        return dict(value, operation="最小值")
    return value


def test_opt_in_repair_new_sample_only_and_revocation(tmp_path):
    path = tmp_path / "history.sqlite"
    first, _, _, ref = launch(path, share=True)
    assert first["sharing"] and first["artifact"]["recipes"]
    changed = "地区,总额,损失\n甲,10,1\n乙,80,20\n丙,100,28"
    query = "求损失/总额的最大值"
    current, requests, board, _ = launch(path, query, changed, ref=ref, share=True, override=mistake)
    assert current["status"] == "delivered" and len(requests) == 4
    assert any(e["kind"] == "method_repair" for e in current["events"])
    assert not current["artifact"]["owners"] and not current["artifact"]["recipes"]
    assert "丢包" not in str(requests) and "发包" not in str(requests)
    for opt, csv in [(False, changed), (True, "地区,总额,损失\n甲,30,3\n乙,100,5\n丙,40,4")]:
        run, h, _, _ = launch(path, query, csv, ref=ref, share=opt, override=mistake)
        assert run["status"] == "delivered"
        assert not any(e["kind"] == "method_repair" for e in run["events"])
        assert run["reworks"] == 1 and len(h) == 5
    # A prior success is not a permission to keep using a withdrawn source.
    with database(path) as s:
        ids = [r["id"] for r in s.get("mission", ref["key"]) if r["share"]]
    for run_id in ids:
        stamp = board.command(path, dict(op="mission_status", **ref))["stamp"]
        board.command(path, dict(op="mission_retract", stamp=stamp, run=run_id, **ref))
    after, h, _, _ = launch(path, query, changed, ref=ref, share=True, override=mistake)
    assert after["reworks"] == 1 and len(h) == 5 and after["artifact"]
    assert not any(e["kind"] == "method_repair" for e in after["events"])
    assert board.command(path, dict(op="mission_status", run=first["id"], **ref))["current"]["artifact"]
