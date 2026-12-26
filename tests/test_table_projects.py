"""New goal types go through the same owner operation as a local experiment."""

import json
import re

import pytest
from test_missions import workspace

from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.store import database, encode

CSV = "站点,发包数,丢包数,时延\n北,100,5,20\n东,40,4,32\n南,30,3,17"
GOAL = "找出丢包数/发包数最高的站点，求时延的平均值和中位数"


def launch(
    path, goal=GOAL, table=CSV, *, limit=12, share=False, override=None, ref=None, citation=None
):
    ref = workspace(path) if ref is None else ref
    history = []
    runtime = Runtime(None)

    def infer(body, control):
        stage = body["messages"][0]["content"].split("】")[0][1:]
        history.append((stage, body, control.config.port))
        if stage == "指标规划":
            value = dict(first="q1", method="逐项")
        elif stage == "选择算法":
            message = body["messages"][-1]["content"]
            op = next(
                (
                    word
                    for word in ("最大值", "最小值", "合计", "平均值", "中位数", "极差", "趋势")
                    if f"目标运算为{word}" in message
                ),
                None,
            )
            value = dict(operation=op, method="逐项")
        elif stage == "盲核分子":
            material = body["messages"][-1]["content"]
            assert goal not in material and "分析报告" not in material and "核查" not in material
            pair = re.search(r"A = (-?\d+)，B = (-?\d+)。", material)
            a, b = map(int, pair.groups())
            value = dict(larger="相等" if a == b else str(max(a, b)))
        elif stage == "核对数据":
            value = dict(verdict="通过", target="q1")
        else:
            raise AssertionError(stage)
        if override:
            value = override(stage, value, len(history))
        return dict(text=encode(value), finish="stop", reported_model=body["model"])

    runtime.infer = infer
    board = Missions(runtime)
    status = board.command(path, dict(op="mission_status", **ref))
    cmd = dict(
        op="mission_start",
        goal=goal,
        delivery="table",
        table=table,
        share=share,
        limit=limit,
        stamp=status["stamp"],
        **ref,
    )
    if citation is not None:
        cmd["citation"] = citation
    resp = board.command(path, cmd)
    board.thread.join(15)
    assert not board.thread.is_alive()
    current = board.command(path, dict(op="mission_status", **resp, **ref))["current"]
    return current, history, board, ref


def test_unknown_measurements_deliver_ties_and_share_only_common_work(tmp_path):
    run, history, board, ref = launch(tmp_path / "new.sqlite")
    assert run["status"] == "delivered", run
    assert run["delivery"] == "table" and not run["subscription"]
    assert run["calls"] == 6 and not run["reworks"]
    assert history[-1][2] == history[-2][2] and history[-1][2] not in {h[2] for h in history[:-2]}
    art = run["artifact"]
    assert "东" in art["text"] and "南" in art["text"] and "0.1" in art["text"]
    assert "23" in art["text"] and "20" in art["text"]
    plan = next(e for e in run["events"] if e["kind"] == "plan")
    assert len([t for t in plan["tasks"] if t["key"].startswith("q")]) == 3
    assert len([t for t in plan["tasks"] if "取列 时延" == t["task"]]) == 1
    assert len({t["role"] for t in plan["tasks"] if t["role"]}) == 2
    assert plan["tasks"][-1]["after"] and len(plan["tasks"][-1]["after"]) == 3


def test_safe_execution_never_weakens_conditions(tmp_path):
    path = tmp_path / "refuse.sqlite"
    ref = workspace(path)
    for goal, csv in [
        ("先别跑，找出时延的最高值", CSV),
        ("求时延的平均值并发邮件", CSV),
        ("找出错误率的最大值", CSV),
        ("求丢包数/发包数最高值", CSV.replace("100,", "0,")),
        ("求时延的平均值", CSV.replace("32", "")),
        ("求时延的平均值", CSV.replace("32", "NaN")),
        ("求时延的平均值", CSV.replace("北", "=1+1")),
    ]:
        with pytest.raises(ValueError):
            launch(path, goal, csv, ref=ref)
    with database(path) as s:
        assert not list(s.get("mission")) and not list(s.get("mission_event"))


def test_mutation_of_a_single_input_invalidates_delivery(tmp_path):
    path = tmp_path / "project.sqlite"
    r, h, board, ref = launch(path)
    assert r["artifact"] and r["status"] == "delivered"
    with database(path) as s:
        record = s.conn.execute("SELECT payload FROM entries WHERE id=?", (r["id"],)).fetchone()[0]
        data = json.loads(record)
        data["table"] = data["table"].replace("32", "34")
        s.conn.execute("UPDATE entries SET payload=? WHERE id=?", (encode(data), r["id"]))
    view = board.command(path, dict(op="mission_status", **ref))["current"]
    assert not view["artifact"] and view["status"] == "blocked"
    assert len(h) == 6
