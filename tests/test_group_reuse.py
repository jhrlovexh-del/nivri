"""A delivered source can calculate fresh input. It cannot testify to its own generalization."""

import base64
import io
import subprocess
import sys
import zipfile

import pytest
from test_document_trace import modify
from test_goal_routing import propose, source
from test_group_trials import RAW, run
from test_selection_direct import room
from test_source_revisions import revise

from nivri import delivery_library, group_reuse, portable, staging
from nivri.store import database

PLAIN = "请按设备计算平均时延。"
USE = "请用项目工具，按设备计算平均时延。"
CSV = "设备,时延\n北,9/2\n北,5\n南,8\n南,10.6"


def files(result):
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(result["artifact"]["archive"]))) as z:
        return {name: z.read(name) for name in z.namelist()}


def test_new_input_runs_same_tool_including_both_member_tests_without_calling_anyone(tmp_path):
    path, seen, original, call = run(tmp_path)
    assert original["status"] == "delivered" and len(seen) == 3
    preview, cmd = propose(call, PLAIN + "\n" + CSV)
    assert preview["reuse"]["origin"] == original["id"] and preview["limit"] == 0
    assert len(call()["history"]) == 1
    call("start", **cmd)
    result = call()["current"]
    assert result["status"] == "delivered" and result["calls"] == result["limit"] == 0
    assert result["reuse"] == preview["reuse"] and len(seen) == 3
    study = result["group_result"]
    assert not study["checked"] and not study["reserved"] and study["pending"] == 2
    assert [r["value"] for r in study["observations"]] == ["19/4", "93/10"]
    assert "没有独立参考值" in result["artifact"]["text"]
    old, new = files(original), files(result)
    for name in ("tool.py", "example.csv", "expected.csv"):
        assert old[name] == new[name]
    assert new["results.csv"] != old["results.csv"] and b"917123" not in new["report.md"]
    py = tmp_path / "same.py"
    py.write_bytes(new["tool.py"])
    assert (
        subprocess.check_output([sys.executable, "-I", "-B", str(py)], input=CSV.encode(), timeout=6)
        == new["results.csv"]
    )


GOAL = "请根据项目样例，生成按设备计算平均时延的 Python 工具。"


def deliver(call, text):
    _, cmd = propose(call, text)
    call("start", **cmd)
    result = call()["current"]
    assert result["status"] == "delivered", result["reason"]
    return result


def workspace(tmp_path):
    path, board, ref, call, _ = room(tmp_path)
    rows = source(path, ref, RAW, "分组原始记录")
    first = deliver(call, GOAL)
    assert first["reusable"] and first["calls"] == first["limit"] == 0
    return path, ref, call, first, rows


def test_new_project_data_ambiguity_and_later_correction_do_not_change_the_historical_edition(tmp_path):
    path, ref, call, first, _ = workspace(tmp_path)
    fresh = source(path, ref, CSV, "本周")
    other = source(path, ref, CSV.replace("9/2", "15"), "上周")
    preview, cmd = propose(call, USE)
    assert not preview["ready"] and {r["id"] for r in preview["choices"]} == {fresh["id"], other["id"]}
    with pytest.raises(ValueError):
        call("start", **cmd)
    selected = next(row for row in preview["choices"] if row["id"] == fresh["id"])
    plan, cmd = propose(call, USE, source_ref=selected["hash"])
    assert plan["origin"] == "本周" and plan["reuse"]["origin"] == first["id"]
    call("start", **cmd)
    view = call()["current"]
    assert view["status"] == "delivered"
    listing = delivery_library.action(tmp_path, dict(op="delivery_list"))["rows"]
    assert "未提供新参考值" in listing[0]["outcome"] and "通过留出" in listing[1]["outcome"]
    revise(path, ref, fresh["id"], CSV.replace("9/2", "12"))
    assert call()["current"]["status"] == "superseded" and not call()["current"]["artifact"]
    assert call(run=first["id"])["current"]["reusable"]
    with database(path) as s:
        assert [e["state"] for e in portable.inventory(s)] == ["delivered", "superseded"]
    req = {k: listing[0][k] for k in ("slot", "number", "check")}
    with pytest.raises(ValueError):
        delivery_library.action(tmp_path, dict(op="delivery_download", **req))


def test_retire_original_preserves_deliveries_invalidates_an_open_preview_and_never_reuses_a_copy(
    tmp_path,
):
    path, ref, call, first, _ = workspace(tmp_path)
    one = deliver(call, PLAIN + "\n" + CSV)
    two = deliver(call, USE + "\n" + CSV.replace("9/2", "10"))
    assert one["reuse"] == two["reuse"] and one["reuse"]["origin"] == first["id"]
    _, cmd = propose(call, USE + "\n" + CSV)
    with pytest.raises(ValueError):
        call("retract", run=two["id"], stamp=cmd["stamp"])
    assert call("retract", run=first["id"], stamp=cmd["stamp"]) == {"stopped": True}
    with pytest.raises(ValueError):
        call("start", **cmd)
    for goal in (PLAIN, USE):
        with pytest.raises(ValueError, match="没有仍可使用"):
            propose(call, goal + "\n" + CSV)
    assert not call(run=first["id"])["current"]["reusable"]
    assert files(call()["current"]) == files(two)
    with database(path) as s:
        assert [r["state"] for r in portable.inventory(s)] == ["delivered"] * 3


def test_correction_to_original_disables_its_derived_deliveries_and_rejects_stale_preview(tmp_path):
    path, ref, call, first, rows = workspace(tmp_path)
    deliver(call, PLAIN + "\n" + CSV)
    _, cmd = propose(call, USE + "\n" + CSV)
    revise(path, ref, rows["id"], RAW.replace("917123", "117"))
    with pytest.raises(ValueError):
        call("start", **cmd)
    for opts in ({}, {"run": first["id"]}):
        current = call(**opts)["current"]
        assert current["code"] == "group_changed" and not current["artifact"]
    with database(path) as s:
        assert [r["state"] for r in portable.inventory(s)] == ["superseded"] * 2


def test_external_copy_retains_exact_tool_and_result_but_cannot_use_previous_authority(tmp_path):
    path, ref, call, first, _ = workspace(tmp_path)
    deliver(call, USE + "\n" + CSV)
    dest = tmp_path / "tools.jsonl"
    report = portable.export_checked(path, dest)["deliveries"]
    assert report["files"] == 10
    assert staging.stage(dest, tmp_path / "copy", expected=report["proof"])["deliveries"] == report
    with database(tmp_path / "copy" / "personal.sqlite3") as s:
        assert s.last("method_stop", str(first["id"]))["reason"] == "restore"
        project = s.last("project", ref["key"])
        with pytest.raises(ValueError, match="没有仍可使用"):
            group_reuse.route(s, project, USE, CSV, None, "local")
    assert call(run=first["id"])["current"]["reusable"]


@pytest.mark.parametrize("fault", ["origin", "run", "program", "trace", "original-event", "receipt"])
def test_cannot_mix_program_and_receipts(tmp_path, fault):
    path, ref, call, first, _ = workspace(tmp_path)
    result = deliver(call, USE + "\n" + CSV)
    rid = result["id"]
    if fault == "origin":
        modify(path, rid, lambda row: row["reuse"].update(origin=rid))
    elif fault == "run":
        modify(path, rid, lambda row: row.update(table=CSV.replace("9/2", "10")))
    elif fault == "program":
        modify(path, rid, lambda row: row["reuse"].update(proof="0" * 64))
    elif fault == "trace":
        modify(path, result["events"][0]["id"], lambda row: row.update(origin=123))
    elif fault == "original-event":
        modify(path, first["events"][0]["id"], lambda row: row.update(seal="0" * 64))
    else:
        with database(path) as s:
            last = s.last("mission_end", str(rid))
        modify(path, last["id"], lambda row: row["artifact"].update(calls=7))
    view = call()["current"]
    assert view["status"] == "blocked" and not view["artifact"]
    with database(path) as s, pytest.raises(ValueError):
        portable.inventory(s)


@pytest.mark.parametrize(
    "text",
    [
        PLAIN + "\n" + CSV.replace("时延", "时延ms"),
        USE + "\n" + CSV.replace("设备", "测点"),
        USE + "\n" + CSV + "\nC,",
        USE + "\n" + RAW,
        USE + "\n" + CSV + "\n=2+7,8",
        "先别" + PLAIN + "\n" + CSV,
        "如果明天需要，就" + PLAIN + "\n" + CSV,
        "请用项目工具，按设备计算平均时延并发送给老师。\n" + CSV,
        "能用项目工具，按设备计算平均时延吗？\n" + CSV,
        "请用项目工具，按设备计算中位时延。\n" + CSV,
    ],
)
def test_unapproved_or_malformed_request_cannot_fall_through_to_another_executor(tmp_path, text):
    _, _, call, first, _ = workspace(tmp_path)
    with pytest.raises(ValueError):
        propose(call, text)
    assert len(call()["history"]) == 1


def test_row_identity_outlives_renaming_and_swap_of_group_input_order(tmp_path):
    path, ref, call, first, _ = workspace(tmp_path)
    deliver(call, USE + "\n" + CSV)
    recoloured = RAW.split("未开放甲")[0] + "改名,5,19/4\n改名,4.5,\n新,5601,5602\n新,5603,"
    with pytest.raises(ValueError, match="已经作为|已经计算过"):
        propose(call, GOAL + "\n" + recoloured)


def test_ambiguous_tools_require_retirement_then_choose_remaining_approved_program(tmp_path):
    path, board, ref, call, _ = room(tmp_path)
    from test_group_team import TABLE

    title = GOAL.replace("平均时延", "耗时")
    use = USE.replace("平均时延", "耗时") + "\n" + CSV
    first = deliver(call, title + "\n" + TABLE)
    other = "设备,时延,耗时\n东,13,17\n东,4,\n南,31,32\n南,1,\n西,9,34\n西,10,\n西,15,\n北,3,14\n北,11,\n中,4,27\n中,23,"
    second = deliver(call, title + "\n" + other)
    assert first["group_result"]["rule"] != second["group_result"]["rule"]
    with pytest.raises(ValueError, match="不同的已核验算法"):
        propose(call, use)
    call("retract", run=second["id"], stamp=call()["stamp"])
    recovered = deliver(call, use)
    assert recovered["reuse"]["origin"] == first["id"]
    assert files(recovered)["tool.py"] == files(first)["tool.py"]


def test_multicolumn_ratio_handles_different_group_sizes_and_fails_closed_for_zero_divisor(tmp_path):
    from test_group_rules import GOAL as BUILD
    from test_group_rules import UNIQUE

    path, board, ref, call, _ = room(tmp_path)
    origin = deliver(call, BUILD + "\n" + UNIQUE)
    text = "请按测点计算有效速率。\n测点,流量,时长\n主机,8,3\n主机,15,4\n支路,8,4"
    result = deliver(call, text)
    assert files(result)["results.csv"].decode() == "测点,有效速率\n主机,23/7\n支路,2\n"
    assert files(origin)["tool.py"] == files(result)["tool.py"]
    with pytest.raises(ValueError):
        propose(call, text.replace("流量,时长", "时长,流量"))
    _, cmd = propose(call, text.replace("支路,8,4", "支路,8,0"))
    with pytest.raises(ValueError, match="分母为零"):
        call("start", **cmd)
    assert len(call()["history"]) == 2 and not board.thread


def test_second_implementation_must_agree_with_expression_on_each_new_input(tmp_path, monkeypatch):
    from nivri import group_rules

    path, _, call, _, _ = workspace(tmp_path)
    _, cmd = propose(call, USE + "\n" + CSV)
    original = group_rules.calculate

    def altered(rule, rows, percent):
        if rows[0][0] == 4.5:
            return 0
        return original(rule, rows, percent)

    monkeypatch.setattr(group_rules, "calculate", altered)
    with pytest.raises(ValueError):
        call("start", **cmd)
    assert len(call()["history"]) == 1


def test_output_from_pending_rows_of_first_tool_cannot_later_be_a_blind_answer(tmp_path):
    _, _, call, _, _ = workspace(tmp_path)
    raw = RAW.split("未开放甲")[0] + "另名,917123,917123\n新,42,43\n新,44,"
    with pytest.raises(ValueError, match="已经作为|已经计算过"):
        propose(call, GOAL + "\n" + raw)


@pytest.mark.parametrize(
    ("value", "reading"),
    [
        ("1/2", "0.5（1/2）"),
        ("1/3", "1/3"),
        ("-1/400", "-0.0025（-1/400）"),
        ("11", "11"),
        ("1/100000000000", "1/100000000000"),
        ("0", "0"),
    ],
)
def test_display_never_rounds_to_another_value(value, reading):
    from fractions import Fraction

    assert group_reuse.reading(Fraction(value)) == reading
