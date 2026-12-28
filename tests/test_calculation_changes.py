"""Corrections must reach only projects that actually cited the revised material."""

import json
from unittest.mock import patch

import pytest
from test_goal_routing import MEASURE, RAW, propose, source
from test_selection_data import GOAL, TABLE
from test_selection_direct import room
from test_source_revisions import revise

from nivri import calculation_record, provenance, selection_impact
from nivri.store import database, export_file, restore_file


def cited(tmp_path, goal=GOAL, text=TABLE):
    path, board, ref, call, _ = room(tmp_path)
    note = source(path, ref, text)
    _, cmd = propose(call, goal)
    ticket = call("start", **cmd)
    old = call(**ticket)["current"]
    assert old["citation"]["id"] == note["id"] and old["citation"]["local"]
    return path, board, ref, call, old


def preview(call, old, table):
    options = dict(run=old["id"], table=table, locator="独立复测记录", reason="取消重复计数")
    plan = call("calculation_preview", **options)
    return plan, dict(**options, stamp=call()["stamp"], limit=0, proof=plan["proof"])


def update(call, old):
    info = call(run=old["id"])
    source = info["current"]["citation"]
    return dict(
        run=old["id"], target=source["target"], proof=source["proof"], stamp=info["stamp"], limit=0
    )


def choose(call, old):
    call(
        "selection_decide",
        run=old["id"],
        prior=None,
        seal=old["artifact"]["seal"],
        choice="采纳",
        reason="通过限制",
        reopen="测量记录变化",
    )


def test_recommendation_changes_without_transferring_a_personal_choice(tmp_path):
    path, board, ref, call, old = cited(tmp_path)
    assert old["artifact"]["computed"]["decision"] == "乙"
    table = TABLE.replace("301", "300")
    plan, cmd = preview(call, old, table)
    assert plan["affected"] == [old["id"]]
    assert plan["changes"][0] == dict(
        formula="选型结论", before="乙", after="甲", changed=True, inputs_changed=True
    )
    assert plan["cells"] == [dict(row="甲 · 账单A", column="费用", before="301元", after="300元")]
    assert any("未满足" in x["before"] and "费用" in x["before"] for x in plan["changes"])
    choose(call, old)
    with pytest.raises(ValueError):
        call("calculation_correct", **cmd)
    _, cmd = preview(call, old, table)
    ticket = call("calculation_correct", **cmd)
    fresh = call(**ticket)["current"]
    assert fresh["citation"]["previous_run"] == old["id"]
    assert fresh["artifact"]["computed"]["decision"] == "甲" and fresh["decisions"] == []
    assert fresh["calls"] == fresh["limit"] == 0 and fresh["reviewer"] is None and not board.thread
    history = call(run=old["id"])["current"]
    assert history["status"] == "superseded" and not history["artifact"]
    assert history["citation"]["replacement"] == fresh["id"] and not call()["corrections"]
    with pytest.raises(ValueError):
        call("calculation_correct", **dict(cmd, stamp=call()["stamp"]))
    with pytest.raises(ValueError):
        choose(call, old)
    with database(path) as s:
        assert len(list(s.get("selection_owner"))) == 1
        assert not list(s.get("selection_owner", str(fresh["id"])))
        assert len(list(s.get("note", ref["key"]))) == 2


def test_two_different_goals_one_source_an_unrelated_source_and_a_late_revision(tmp_path):
    path, board, ref, call, first = cited(tmp_path, MEASURE, RAW)
    _, cmd = propose(call, "求时延的最大值")
    second = call(**call("start", **cmd))["current"]
    new = RAW.replace("13,9", "12,9")
    previewed, cmd = preview(call, first, new)
    assert previewed["affected"] == [first["id"], second["id"]]
    assert [x["changed"] for x in previewed["changes"]] == [True, False, False]
    assert previewed["changes"][0]["before"] != previewed["changes"][0]["after"]
    source(path, ref, new, "同文不同原件")
    revised = call(**call("calculation_correct", **cmd))["current"]
    assert revised["status"] == "delivered" and not revised["calls"]
    assert (
        revised["citation"]["previous_run"] == first["id"] and "并列" not in revised["artifact"]["text"]
    )
    notices = call()["corrections"]
    assert len(notices) == 1 and notices[0]["run"] == second["id"] and notices[0]["changed"] == 0
    args = update(call, second)
    call("defer_source", run=second["id"], target=args["target"], state="superseded")
    assert call()["corrections"][0]["deferred"]
    newer = revise(path, ref, args["target"], new.replace("92", "8"))
    with pytest.raises(ValueError):
        call("calculation_recheck", **args)
    items = call()["corrections"]
    assert {i["run"] for i in items} == {second["id"], revised["id"]}
    assert all(not i["deferred"] and i["target"] == newer and i["changed"] for i in items)
    updated = call(**call("calculation_recheck", **update(call, second)))["current"]
    assert updated["artifact"]["findings"][0]["result"] == "10，东" and not board.thread
    assert [n["run"] for n in call()["corrections"]] == [revised["id"]]
    with pytest.raises(ValueError):
        call("calculation_recheck", **dict(args, stamp=call()["stamp"]))


@pytest.mark.parametrize(
    "data,expected",
    [
        (TABLE.replace("301", "300").replace("98", "95"), "并列"),
        (TABLE.replace("301", "?"), "待补证"),
        (TABLE + "\n乙,不同记录,6,300,95", "待补证"),
        (TABLE.replace("301", "300").replace("98", "91"), "乙"),
        (TABLE.replace("5,300", "6,300").replace("4,260", "6,260"), "均不满足"),
    ],
)
def test_recheck_never_treats_missing_or_tied_choices_as_an_approval(tmp_path, data, expected):
    _, _, _, call, old = cited(tmp_path)
    view, cmd = preview(call, old, data)
    assert view["changes"][0]["after"].startswith(expected)
    fresh = call(**call("calculation_correct", **cmd))["current"]
    assert fresh["artifact"]["computed"]["decision"] == expected
    assert not fresh["artifact"]["team"]["approved"] and not fresh["decisions"]


def test_different_sources_are_not_coalesced_unit_conversion_and_order_do_not_flip_decision():
    run = dict(table=TABLE, goal=GOAL)
    head, *body = TABLE.splitlines()
    rows, cells = selection_impact.compare(run, "\n".join([head, *reversed(body)]))
    assert not cells and len(rows) == 1 and not rows[0]["changed"] and not rows[0]["inputs_changed"]
    hours = TABLE.replace("天", "小时").replace(",5,", ",120,").replace(",4,", ",96,")
    rows, cells = selection_impact.compare(run, hours)
    assert len(cells) == 3 and all(not r["changed"] for r in rows) and rows[0]["inputs_changed"]
    duplicate = TABLE + "\n甲,账单A,5,299,98"
    rows, cells = selection_impact.compare(run, duplicate)
    assert len(cells) == 3 and "待补证" in rows[0]["after"]
    assert "299元" in cells[1]["after"] and "301元" in cells[1]["after"]
    with pytest.raises(ValueError):
        selection_impact.compare(run, TABLE.replace("覆盖率(%)", "覆盖率(秒)"))


@pytest.mark.parametrize(
    "bad",
    [
        dict(limit=True),
        dict(limit=1),
        dict(proof="stale"),
        dict(with_chatgpt=True),
        dict(delivery="table"),
        dict(expected=123456),
        dict(stamp="old"),
        dict(locator=""),
        dict(table=TABLE.replace("301", "299")),
    ],
)
def test_only_a_sealed_same_scope_zero_call_revision_is_accepted(tmp_path, bad):
    path, board, ref, call, old = cited(tmp_path)
    _, cmd = preview(call, old, TABLE.replace("301", "300"))
    with pytest.raises(ValueError):
        board.command(path, dict(op="mission_calculation_correct", **ref, **cmd) | bad)
    assert call()["current"] == old and not board.thread
    with database(path) as s:
        assert len(list(s.get("note", ref["key"]))) == 1


def test_an_interrupted_calculation_never_partially_corrects_an_owner_source(tmp_path):
    path, board, ref, call, old = cited(tmp_path)
    _, cmd = preview(call, old, TABLE.replace("301", "300"))
    with patch.object(calculation_record, "append", side_effect=ValueError("storage")):
        with pytest.raises(ValueError, match="storage"):
            call("calculation_correct", **cmd)
    assert call()["current"] == old
    with database(path) as s:
        assert len(list(s.get("note", ref["key"]))) == 1
        assert len(list(s.get("mission", ref["key"]))) == 1


def test_cannot_dispatch_temporary_or_withdrawn_data(tmp_path):
    path, _, ref, call, run = room(tmp_path)
    ephemeral = call(**run())["current"]
    assert not ephemeral["citation"]
    with pytest.raises(ValueError):
        preview(call, ephemeral, TABLE.replace("301", "300"))
    original = source(path, ref, TABLE)["id"]
    old = call(**run(table=""))["current"]
    _, cmd = preview(call, old, TABLE.replace("301", "300"))
    with database(path) as s:
        receipt = provenance.preview(
            s, dict(op="withdraw_evidence", **ref, note=original, why="对照样本错误")
        )
        assert receipt["linked_goals"] == [old["id"]]
        provenance.withdraw(s, receipt)
    assert call()["current"]["citation"]["state"] == "withdrawn"
    with pytest.raises(ValueError):
        call("calculation_correct", **cmd)
    assert not call()["current"]["artifact"] and len(call()["history"]) == 2


@pytest.mark.parametrize("target", ["intermediate", "earlier_event", "old_table", "parent_link"])
def test_recovery_rechecks_original_events_and_unpublished_intermediate_sources(tmp_path, target):
    path, board, ref, call, old = cited(tmp_path)
    middle = revise(path, ref, old["citation"]["id"], TABLE.replace("301", "299"))
    revise(path, ref, middle, TABLE.replace("301", "300"))
    key = call("calculation_recheck", **update(call, old))
    first = call(**key)["current"]
    _, args = preview(call, first, TABLE.replace("301", "298"))
    ticket = call("calculation_correct", **args)
    final = call(**ticket)["current"]
    assert final["status"] == "delivered" and not call()["corrections"]
    backup = tmp_path / "portable.jsonl"
    restored = tmp_path / "copy.db"
    with database(path) as s:
        export_file(s, backup)
    with database(restored) as s:
        restore_file(s, backup)

    def current():
        return board.command(restored, dict(op="mission_status", **ref, **ticket))["current"]

    assert current()["artifact"]["proof"] == final["artifact"]["proof"]
    with database(restored) as s:
        row, field, value = {
            "intermediate": (middle, "why", "different"),
            "earlier_event": (old["artifact"]["receipt"], "seal", "changed"),
            "old_table": (old["id"], "table", TABLE.replace("301", "302")),
            "parent_link": (first["id"], "prior_calculation", dict(id=first["id"])),
        }[target]
        raw = json.loads(s.conn.execute("select payload from entries where id=?", (row,)).fetchone()[0])
        raw[field] = value
        s.conn.execute("update entries set payload=? where id=?", (json.dumps(raw), row))
    assert current()["status"] == "blocked" and not current()["artifact"]
    assert call()["current"]["artifact"]["proof"] == final["artifact"]["proof"]


def test_latest_only_notices_do_not_rebuild_ancestors_for_every_descendant(tmp_path):
    path, _, ref, call, run = cited(tmp_path)
    count = 8
    for index in range(count):
        _, args = preview(call, run, TABLE.replace("301", str(300 - index)))
        run = call(**call("calculation_correct", **args))["current"]
    with patch.object(
        calculation_record, "verify_entry", wraps=calculation_record.verify_entry
    ) as audit:
        status = call()
    assert not status["corrections"] and status["current"]["status"] == "delivered"
    assert audit.call_count <= 2 * (count + 1)
    revise(path, ref, run["citation"]["id"], TABLE.replace("覆盖率(%)", "覆盖率(秒)"))
    current = call()
    assert len(current["corrections"]) == 1
    assert current["current"]["citation"]["state"] == "incompatible"
    assert "proof" not in current["current"]["citation"]
    assert current["current"]["status"] == "superseded" and not current["current"]["artifact"]
