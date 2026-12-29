"""New labelled project evidence can challenge one live program. Inspection has no authority."""

import csv

import pytest
from test_document_scope import advance
from test_document_trace import modify
from test_goal_routing import propose, source
from test_group_reuse import deliver, files
from test_group_scope import progress
from test_group_team import TABLE
from test_selection_direct import room
from test_source_revisions import revise

from nivri import group_checker, group_rules
from nivri.store import database, encode

GOAL = "请根据项目样例，生成按设备计算耗时的 Python 工具。"
INSPECT = "检查当前项目的进度"
SUM = """设备,时延,耗时
一,17,21
一,4,
二,6,29
二,23,
三,11,43
三,3,
三,29,
四,32,39
四,7,
五,33,42
五,9,"""
AGREE = TABLE.replace("甲,1,4", "甲,1,12").replace("乙,2,4", "乙,2,8").replace("丙,5,8", "丙,5,24")


def setup_gap(tmp_path, fresh=TABLE):
    path, board, ref, call, _ = room(tmp_path)
    origin = source(path, ref, SUM, "初次依据")
    old = deliver(call, GOAL)
    note = source(path, ref, fresh, "新一批") if fresh else None
    return path, board, ref, call, old, origin, note


def inspect_project(call):
    preview, args = propose(call, INSPECT)
    assert preview["kind"] == "project_direction" and not preview["ready"]
    assert "proof" not in preview
    with pytest.raises(ValueError):
        call("start", **args)
    return preview["context"].get("tool_gap")


def test_project_check_discovers_differences_without_a_tool_name_or_request(tmp_path):
    path, board, ref, call, old, _, note = setup_gap(tmp_path)
    prior = path.read_bytes()
    gap = inspect_project(call)
    assert gap and gap["origin"] == old["id"] and gap["source"] == note["id"]
    assert gap["header"] == ["设备", "时延", "耗时"]
    assert "合计" in gap["formula"]
    assert gap["development"] == 3 and gap["reserved"] == 2
    assert gap["differences"] == [
        dict(lines=[2, 3, 4], original="12", reference="4"),
        dict(lines=[5, 6], original="8", reference="4"),
        dict(lines=[7, 8, 9], original="24", reference="8"),
    ]
    assert not gap["field_evidence"] and gap["calls"] == 0
    preview = propose(call, INSPECT)[0]
    assert "第 2、3、4 行" in preview["message"]
    assert inspect_project(call) == gap
    assert not any(x in encode(preview) for x in ("7041", "7043", "917123", "未开放甲", "待处理"))
    assert not board.thread and call()["current"]["id"] == old["id"]
    assert call()["current"]["reusable"] and path.read_bytes() == prior


@pytest.mark.parametrize(
    "table",
    [
        None,
        AGREE,
        AGREE.replace("甲,1,12", "甲,1,4"),
        TABLE.replace("时延", "时延ms"),
        TABLE.replace("设备", "点位"),
        TABLE.replace("耗时", "口径"),
        TABLE.replace("未开放乙,100,250", "未开放乙,100,"),
        TABLE.replace("乙,2,4\n乙,6,", "改名,4,4\n改名,17,"),
        TABLE.replace("未开放甲,7041,7043\n未开放甲,7045,", "改名,7,7043\n改名,32,"),
        TABLE.replace("乙,2,4\n乙,6,", "乙,9,4\n乙,1,\n乙,2,"),
        TABLE.replace("乙,2,4", "乙,2,4.5").replace("乙,6,", "乙,6,6"),
        TABLE.replace("待处理,917123,", "待处理,7045,\n待处理,7041,"),
    ],
)
def test_two_fresh_counterexamples_are_required(tmp_path, table):
    _, board, _, call, old, _, _ = setup_gap(tmp_path, table)
    assert inspect_project(call) is None
    assert call()["current"]["id"] == old["id"] and not board.thread


def test_never_evaluates_a_reserved_or_unlabelled_input(tmp_path, monkeypatch):
    _, _, _, call, _, _, _ = setup_gap(tmp_path, TABLE.replace("7043", "111111"))
    original_predict, original_calc = group_checker.predict, group_rules.calculate

    def safe(fn):
        def check(rule, rows, *args):
            assert not any(cell in (7041, 7045, 917123) for row in rows for cell in row)
            return fn(rule, rows, *args)

        return check

    monkeypatch.setattr(group_checker, "predict", safe(original_predict))
    monkeypatch.setattr(group_rules, "calculate", safe(original_calc))
    gap = inspect_project(call)
    assert len(gap["differences"]) == 3 and "111111" not in encode(gap)


@pytest.mark.parametrize("other", [AGREE, TABLE, TABLE.replace("甲,1,4", "甲,1,坏值")])
def test_does_not_select_one_convenient_source(tmp_path, other):
    path, _, ref, call, *_ = setup_gap(tmp_path)
    source(path, ref, other)
    assert inspect_project(call) is None


@pytest.mark.parametrize("field", ["时延ms", "流量", "丢包率"])
def test_an_unrelated_measurement_with_the_same_outer_labels_does_not_veto(tmp_path, field):
    path, _, ref, call, _, _, note = setup_gap(tmp_path)
    source(path, ref, TABLE.replace("时延", field))
    assert inspect_project(call)["source"] == note["id"]


def test_distinguishes_current_tools_before_comparing_values(tmp_path):
    path, _, ref, call, first, _, _ = setup_gap(tmp_path, None)
    second = deliver(call, GOAL + "\n" + SUM.replace("32,39", "62,69").replace("33,42", "63,72"))
    source(path, ref, TABLE)
    assert inspect_project(call) is None
    call("retract", run=first["id"], stamp=call()["stamp"])
    assert inspect_project(call)["origin"] == second["id"]


def test_exact_values_and_independent_implementations_must_agree(tmp_path, monkeypatch):
    _, _, _, call, *_ = setup_gap(tmp_path, TABLE.replace("甲,1,4", "甲,1/3,4/3"))
    first = inspect_project(call)["differences"][0]
    assert first == dict(lines=[2, 3, 4], original="34/3", reference="4/3")
    calculate = group_rules.calculate

    def divergent(rule, rows, percent):
        value = calculate(rule, rows, percent)
        return value + 1 if str(rows[0][0]) == "1/3" else value

    monkeypatch.setattr(group_rules, "calculate", divergent)
    assert inspect_project(call) is None


def test_other_project_evidence_does_not_cross_the_boundary(tmp_path):
    from nivri.service import execute

    path, _, _, call, *_ = setup_gap(tmp_path, None)
    with database(path) as s:
        p = execute(
            s, dict(op="project", key="elsewhere", role=1, version="v1", goal="核算资料", title="别处")
        )
    source(path, dict(key="elsewhere", expected=p["id"]), TABLE)
    assert inspect_project(call) is None


@pytest.mark.parametrize("position", [0, 4])
@pytest.mark.parametrize("example", ["g1", "g4", "g5"])
def test_cannot_relabel_packaged_self_checks_as_new_observations(tmp_path, position, example):
    from test_group_discovery import launch

    if example == "g1":
        path, _, ref, call, old, *_ = setup_gap(tmp_path, None)
    else:
        path, call, _, old = launch(tmp_path)
        with database(path) as s:
            project = s.last("project", s.by_id("mission", old["id"])["key"])
            ref = dict(key=project["key"], expected=project["id"])
    samples = files(old)["example.csv"].decode("utf8").splitlines()
    repeat = [row[1] for row in csv.reader(samples) if row[0] == example]
    assert repeat
    entries = [f"站{i},{i + 100},{i + 120}" for i in range(5)]
    entries[position] = "\n".join(
        f"改名,{value},{'88' if n == 0 else ''}" for n, value in enumerate(reversed(repeat))
    )
    record = source(path, ref, "设备,时延,耗时\n" + "\n".join(entries))
    assert inspect_project(call) is None
    entries[position] = f"新站,{position + 200},{position + 220}"
    revise(path, ref, record["id"], "设备,时延,耗时\n" + "\n".join(entries))
    assert len(inspect_project(call)["differences"]) == 3


@pytest.mark.parametrize("change", ["stage", "reset", "stop", "origin", "new", "tamper", "prior"])
def test_revocation_lineage_and_chronology(tmp_path, change):
    path, _, ref, call, old, origin, note = setup_gap(tmp_path, None if change == "stage" else TABLE)
    if change == "stage":
        progress(path, ref, 1)
        source(path, ref, TABLE)
        assert inspect_project(call)["origin"] == old["id"]
        return
    if change == "reset":
        with database(path) as s:
            ref["expected"] = advance(s, 0, "v2")["id"]
        source(path, ref, TABLE)
    elif change == "stop":
        call("retract", run=old["id"], stamp=call()["stamp"])
    elif change == "origin":
        revise(path, ref, origin["id"], "旧来源已修订。")
    elif change == "new":
        revise(path, ref, note["id"], AGREE)
    elif change == "tamper":
        modify(path, old["id"], lambda row: row.update(table=SUM + "\n六,88,"))
    else:
        # A later program must not be retroactively challenged by an older note.
        call("retract", run=old["id"], stamp=call()["stamp"])
        deliver(call, GOAL + "\n" + SUM.replace("32,39", "62,69").replace("33,42", "63,72"))
    assert inspect_project(call) is None
