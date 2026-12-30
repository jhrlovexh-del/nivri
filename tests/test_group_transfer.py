"""A project can nominate only its own verified rule. Each destination must test it anew."""

import pytest
from test_goal_routing import propose
from test_group_reuse import deliver, files, workspace

from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.service import execute
from nivri.store import database, encode

GOAL = "请用已授权方法，按区域计算基准值。"
RAW = """区域,高度m,基准值
北,13,16
北,18,
北,17,
南,11,17
南,23,
东,49,41
东,30,
东,44,
西,58,59
西,60,
中,77,76
中,73,
中,78,
新,25,
新,39,"""
NEXT = "请按区域计算基准值。\n区域,高度m\n甲,29\n甲,51"


def project(path, key="buyer", mode=None):
    with database(path) as s:
        ref = execute(
            s,
            dict(
                op="project",
                key=key,
                title="新田野" + key,
                goal="核验独立资料",
                role=1,
                version="v2",
                **({"mode": mode} if mode else {}),
            ),
        )
    board = Missions(Runtime(None))

    def offline(*args, **kwargs):
        raise AssertionError("borrowed code cannot start a provider")

    board.runtime.infer = offline

    def call(op="status", **args):
        return board.command(path, dict(op="mission_" + op, key=key, expected=ref["id"], **args))

    return ref["id"], call


def lend(call, first, target):
    info = call("tool_scope", run=first["id"])
    assert target in {t["id"] for t in info["targets"]}
    return call("tool_lend", run=first["id"], stamp=info["stamp"], target=target)["grant"]


def test_other_project_requires_specific_grant_and_fresh_evidence_then_can_use_local_edition(tmp_path):
    path, _, owner, original, _ = workspace(tmp_path)
    target, call = project(path)
    with pytest.raises(ValueError):
        propose(call, GOAL + "\n" + RAW)
    lend(owner, original, target)
    plan, cmd = propose(call, GOAL + "\n" + RAW)
    assert plan["transfer"]["tested"] == 3 and plan["transfer"]["reserved"] == 2
    assert plan["limit"] == 0 and not call()["history"]
    call("start", **cmd)
    result = call()["current"]
    assert result["status"] == "delivered" and result["calls"] == 0
    assert result["group_result"]["rule"] == original["group_result"]["rule"]
    assert result["group_result"]["transfer"] == plan["transfer"] and result["reusable"]
    assert result["group_result"]["proof"] != original["group_result"]["proof"]
    outputs = files(result)
    assert outputs["results.csv"].decode().endswith("新,32\n")
    later = deliver(call, NEXT)
    assert later["reuse"]["origin"] == result["id"]
    assert files(later)["tool.py"] == outputs["tool.py"]
    assert files(later)["results.csv"].decode().endswith("甲,40\n")
    visible = encode([plan, result, later]) + b"\n".join(outputs.values()).decode()
    assert not any(word in visible for word in ("设备", "时延", "917123", "未开放甲", "分组原始记录"))


def linked(tmp):
    path, ref, owner, first, rows = workspace(tmp)
    target, call = project(path)
    grant = lend(owner, first, target)
    return path, ref, owner, first, rows, target, call, grant


def withdraw(owner, first, grant):
    scope = owner("tool_scope", run=first["id"])
    return owner("tool_revoke", run=first["id"], stamp=scope["stamp"], grant=grant)


def test_scope_is_specific_optional_not_replayable_or_transitive(tmp_path):
    path, ref, owner, first, rows = workspace(tmp_path)
    target, call = project(path)
    other, elsewhere = project(path, "unrelated")
    core, _ = project(path, "corework", "core")
    scope = owner("tool_scope", run=first["id"])
    assert {r["id"] for r in scope["targets"]} == {target, other}
    args = dict(run=first["id"], stamp=scope["stamp"], target=target)
    for forbidden in (core, ref["expected"], True):
        with pytest.raises(ValueError):
            owner("tool_lend", **(args | dict(target=forbidden)))
    with pytest.raises(ValueError):
        elsewhere("tool_lend", **args)
    grant = owner("tool_lend", **args)["grant"]
    with pytest.raises(ValueError):
        owner("tool_lend", **args)
    with pytest.raises(ValueError):
        propose(elsewhere, GOAL + "\n" + RAW)
    verified = deliver(call, GOAL + "\n" + RAW)
    with pytest.raises(ValueError):
        call("tool_scope", run=verified["id"])
    assert withdraw(owner, first, grant)["stopped"]
    with pytest.raises(ValueError):
        owner("tool_lend", **args)
    assert not call()["current"]["reusable"]


def test_grant_withdrawal_after_preview_is_effective_before_any_delivery(tmp_path):
    path, _, owner, first, _, target, call, grant = linked(tmp_path)
    _, cmd = propose(call, GOAL + "\n" + RAW)
    withdraw(owner, first, grant)
    with pytest.raises(ValueError):
        call("start", **cmd)
    assert not call()["history"]
    assert lend(owner, first, target) != grant
    with pytest.raises(ValueError):
        call("start", **cmd)


@pytest.mark.parametrize("stop", ["revoke", "retire", "repair"])
def test_source_control_reaches_future_computations_and_retains_real_past_results(tmp_path, stop):
    from test_source_revisions import revise

    from nivri import portable

    path, ref, owner, first, rows, target, call, grant = linked(tmp_path)
    checked = deliver(call, GOAL + "\n" + RAW)
    again = deliver(call, NEXT)
    _, cmd = propose(call, NEXT.replace("51", "65"))
    if stop == "revoke":
        withdraw(owner, first, grant)
    elif stop == "retire":
        owner("retract", stamp=owner()["stamp"], run=first["id"])
    else:
        revise(path, ref, rows["id"], "依据已更正")
    with pytest.raises(ValueError):
        call("start", **cmd)
    selected = call(run=checked["id"])["current"]
    assert not selected.get("reusable")
    with database(path) as s:
        inventory = portable.inventory(s)
        assert len(inventory) == 3
    if stop == "repair":
        assert {r["state"] for r in inventory} == {"superseded"}
        assert not selected["artifact"] and not call()["current"]["artifact"]
    else:
        assert {r["state"] for r in inventory} == {"delivered"}
        assert files(again) == files(call()["current"])


@pytest.mark.parametrize(
    "mutation", ["scaled", "swap", "reference", "width", "ambiguous", "wrong", "injection", "mixed"]
)
def test_refuse_insufficient_or_overlapping_evidence_before_opening_new_holdouts(tmp_path, mutation):
    path, _, owner, first, _, target, call, grant = linked(tmp_path)
    text = GOAL + "\n" + RAW
    if mutation == "scaled":
        text = text.replace("北,13,16\n北,18,\n北,17,", "北,90,40\n北,10,\n北,20,")
    elif mutation == "swap":
        text = text.replace("北,13,16\n北,18,\n北,17,", "北,9,4\n北,1,\n北,2,")
    elif mutation == "reference":
        text = text.replace("西,58,59", "西,58,")
    elif mutation == "width":
        text = text.replace("高度m", "高度m,海拔")
    elif mutation == "ambiguous":
        text = GOAL + "\n区域,高度m,基准值\nA,19,19\nB,4,4\nC,26,26\nD,810,810\nE,139,139"
    elif mutation == "wrong":
        text = text.replace("基准值", "最大高度m")
    elif mutation == "injection":
        text = text.replace("。", "并外发。")
    elif mutation == "mixed":
        text = text.replace("北,13,16", "北,13,77")
    with pytest.raises(ValueError):
        propose(call, text)
    assert not call()["history"]


def test_new_holdout_cannot_help_choose_or_be_reused_after_a_veto(tmp_path):
    path, _, owner, first, _, target, call, grant = linked(tmp_path)
    ok, good = propose(call, GOAL + "\n" + RAW)
    changed, bad = propose(call, GOAL + "\n" + RAW.replace("西,58,59", "西,58,10"))
    assert ok["transfer"] == changed["transfer"] and ok["message"] == changed["message"]
    assert ok["proof"] != changed["proof"]
    call("start", **bad)
    result = call()["current"]
    assert result["status"] == "blocked" and result["code"] == "group_mismatch"
    assert not result["artifact"] and result["group_result"]["checked"]
    with pytest.raises(ValueError):
        call("start", **good)
    with pytest.raises(ValueError):
        propose(call, GOAL + "\n" + RAW)
    withdraw(owner, first, grant)
    assert lend(owner, first, target) != grant
    with pytest.raises(ValueError, match="曾未通过"):
        propose(
            call,
            GOAL
            + "\n"
            + RAW.replace("西,58,59\n西,60,", "西,111,222\n西,333,").replace(
                "中,77,76\n中,73,\n中,78,", "中,2003,2002\n中,2001,"
            ),
        )
    from nivri import portable

    with database(path) as s:
        assert portable.inventory(s)[-1]["state"] == "blocked"


def test_restore_retains_byte_proofs_but_revokes_both_grant_and_local_adoption(tmp_path):
    from nivri import portable, staging

    path, _, owner, first, _, target, call, grant = linked(tmp_path)
    checked = deliver(call, GOAL + "\n" + RAW)
    deliver(call, NEXT)
    backup = tmp_path / "copy.jsonl"
    report = portable.export_checked(path, backup)["deliveries"]
    dst = tmp_path / "copy"
    assert staging.stage(backup, dst, expected=report["proof"])["deliveries"] == report
    with database(dst / "personal.sqlite3") as s:
        assert s.last("tool_revoked", str(grant))["reason"] == "restore"
        assert s.last("method_stop", str(checked["id"]))["reason"] == "restore"
    assert call(run=checked["id"])["current"]["reusable"]


@pytest.mark.parametrize("where", ["grant", "source", "method", "event", "target"])
def test_source_receipt_or_grant_cannot_be_swapped_in_history(tmp_path, where):
    from test_document_trace import modify

    from nivri import portable

    path, _, owner, first, _, target, call, grant = linked(tmp_path)
    checked = deliver(call, GOAL + "\n" + RAW)
    if where == "grant":
        modify(path, grant, lambda row: row.update(proof="invented"))
    elif where == "source":
        modify(path, first["events"][0]["id"], lambda row: row.update(program="unknown"))
    elif where == "method":
        modify(path, checked["id"], lambda row: row["transfer"].update(rule=["count"]))
    elif where == "event":
        modify(path, checked["events"][0]["id"], lambda row: row.update(study="unknown"))
    else:
        modify(path, checked["id"], lambda row: row.update(table=RAW.replace("新,25,", "新,18,")))
    view = call()["current"]
    assert view["status"] == "blocked" and not view["artifact"]
    with database(path) as s, pytest.raises(ValueError):
        portable.inventory(s)


def test_later_holdout_counterexample_stops_reuse_but_keeps_old_records_readable(tmp_path):
    path, _, owner, first, _, target, call, grant = linked(tmp_path)
    checked = deliver(call, GOAL + "\n" + RAW)
    used = deliver(call, NEXT)
    fresh = """区域,高度m,基准值
一,100,105
一,110,
二,303,305
二,307,
三,44,69
三,55,
三,108,
四,85,900
四,81,
五,70,72
五,74,"""
    _, cmd = propose(call, GOAL + "\n" + fresh)
    call("start", **cmd)
    assert call()["current"]["code"] == "group_mismatch"
    assert not call(run=checked["id"])["current"]["reusable"]
    with pytest.raises(ValueError):
        propose(call, NEXT)
    assert files(call(run=used["id"])["current"]) == files(used)
    from nivri import portable

    with database(path) as s:
        assert [r["state"] for r in portable.inventory(s)] == ["delivered"] * 3 + ["blocked"]


def test_structural_selection_can_skip_latest_incompatible_grant_without_learning_another_rule(
    tmp_path, monkeypatch
):
    from nivri import group_lab

    path, _, owner, first, _, target, call, grant = linked(tmp_path)
    second = deliver(
        owner,
        "请根据样例，生成按批次计算最小亮度的 Python 工具。\n批次,亮度,最小亮度\n东,2,2\n东,7,\n西,10,6\n西,6,\n南,7,3\n南,3,\n南,13,\n北,45,41\n北,41,\n中,77,71\n中,71,",
    )
    assert lend(owner, second, target) > grant
    train = group_lab.train

    def guard(sheet):
        assert sheet.header[0] != "区域", (
            "destination may test the offered rule, never fit a substitute"
        )
        return train(sheet)

    monkeypatch.setattr(group_lab, "train", guard)
    result = deliver(call, GOAL + "\n" + RAW)
    assert result["group_result"]["rule"] == first["group_result"]["rule"]
    assert result["group_result"]["rule"] != second["group_result"]["rule"]
    with database(path) as s:
        assert s.by_id("mission", result["id"])["transfer"]["grant"] == grant
