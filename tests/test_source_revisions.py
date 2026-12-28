"""An approved historical table cannot establish the current answer after a correction."""

import json
from base64 import b64decode
from io import BytesIO
from zipfile import ZipFile

import pytest
from test_missions import workspace
from test_table_projects import CSV, GOAL, launch

from nivri import provenance, table_methods
from nivri.service import execute
from nivri.store import database, encode

REVISED = CSV.replace("南,30,3", "南,30,1")
UPDATE = dict(table=REVISED, locator="采集原本第 8 行", reason="比对设备记录后确认重复计数。")


def sample(path, **kwargs):
    run, log, board, ref = launch(path, citation={"label": "站点周报批次一"}, share=True, **kwargs)

    def cmd(op="status", **data):
        return board.command(path, dict(op="mission_" + op, **ref, **data))

    return run, log, board, ref, cmd


def revise(path, ref, source, table=REVISED):
    with database(path) as s:
        row = s.by_id("note", source)
        return execute(
            s,
            dict(
                op="revise_evidence",
                **ref,
                role=row["role"],
                replaces=source,
                message=table,
                source="单独订正记录",
                why="按值班记录校对",
            ),
        )["id"]


def test_automatic_impact_with_fresh_model_decision(tmp_path):
    path = tmp_path / "personal.sqlite3"
    old, calls, board, ref, cmd = sample(path)
    assert old["artifact"] and old["citation"]["state"] == "current"
    origin = old["citation"]["id"]
    with ZipFile(BytesIO(b64decode(old["artifact"]["archive"]))) as z:
        assert json.loads(z.read("origin.json"))["id"] == origin
    assert not any("站点周报批次一" in str(body) for _, body, _ in calls)
    n = len(calls)
    state = cmd()
    change = dict(run=old["id"], **UPDATE)
    preview = cmd("source_preview", **change)
    assert preview["affected"] == [old["id"]]
    assert len(calls) == n and cmd()["current"]["artifact"] == old["artifact"]
    row, avg, med = preview["changes"]
    assert row["changed"] and "并列" in row["before"] and "并列" not in row["after"]
    assert not avg["changed"] and not med["changed"]
    data = dict(**change, stamp=state["stamp"], proof=preview["proof"], limit=12)
    for tamper in (
        dict(locator="其他位置"),
        dict(reason="不同理由"),
        dict(table=CSV),
        dict(with_chatgpt=True),
        dict(goal="另一个问题"),
    ):
        with pytest.raises(ValueError):
            cmd("correct", **{**data, **tamper})
    assert len(calls) == n
    ticket = cmd("correct", **data)
    board.thread.join(10)
    new = cmd(**ticket)["current"]
    assert new["status"] == "delivered" and new["goal"] == GOAL
    assert new["artifact"]["stamp"] != old["artifact"]["stamp"]
    assert new["artifact"]["review"] > old["artifact"]["review"]
    assert "并列" not in new["artifact"]["findings"][0]["result"]
    assert new["citation"]["previous_run"] == old["id"] and not new["sharing"]
    history = cmd(run=old["id"])["current"]
    assert history["status"] == "superseded" and not history["artifact"] and not history["sharing"]
    assert history["citation"]["replacement"] == new["id"]
    assert not cmd()["corrections"]
    assert cmd("source_archive", run=old["id"])["archive"] == old["artifact"]["archive"]
    assert len(calls) == n * 2
    with pytest.raises(ValueError):
        cmd("correct", **data)
    with database(path) as s:
        original = s.by_id("mission", old["id"])
        assert not table_methods.available(s, original)
        assert not s.by_id("mission", new["id"])["methods"]


def test_shared_evidence_revision_reaches_only_affected_goals(tmp_path):
    path = tmp_path / "scope.sqlite"
    first, log, _, ref, cmd = sample(path)
    found = cmd("sources")["sources"][0]
    link = dict(id=found["id"], hash=found["hash"])
    high, _, _, _ = launch(path, "求时延的最大值", CSV, ref=ref, citation=link)
    plain, _, _, _ = launch(path, goal="求时延的中位数", ref=ref)
    pre = cmd("source_preview", run=first["id"], **UPDATE)
    assert set(pre["affected"]) == {first["id"], high["id"]}
    new = revise(path, ref, found["id"])
    c = cmd()
    assert c["current"]["id"] == plain["id"] and c["current"]["artifact"]
    assert {i["run"] for i in c["corrections"]} == {first["id"], high["id"]}
    assert cmd(run=first["id"])["current"]["citation"]["target"] == new
    item = cmd(run=high["id"])["current"]
    assert item["status"] == "superseded" and not item["artifact"]
    assert not item["citation"]["changes"][0]["changed"]
    assert len(log) == 6
    with pytest.raises(ValueError):
        launch(path, ref=ref, citation=link)
    with pytest.raises(ValueError):
        cmd("correct", run=first["id"], stamp=cmd()["stamp"], proof=pre["proof"], limit=12, **UPDATE)


def test_multiple_amendments_must_review_latest_and_withdrawal_stops_use(tmp_path):
    path = tmp_path / "chain.sqlite"
    run, log, board, ref, cmd = sample(path)
    first = revise(path, ref, run["citation"]["id"])
    latest = revise(path, ref, first, CSV.replace("南,30,3", "南,30,5"))
    state = cmd()
    assert state["current"]["citation"]["target"] == latest
    with pytest.raises(ValueError):
        cmd("recheck", run=run["id"], target=first, limit=12, stamp=state["stamp"])
    issued = cmd("recheck", run=run["id"], target=latest, limit=12, stamp=state["stamp"])
    board.thread.join(10)
    assert cmd(**issued)["current"]["artifact"]
    with database(path) as s:
        view = provenance.preview(
            s, dict(op="withdraw_evidence", **ref, note=latest, why="原始记录撤回")
        )
        assert issued["run"] in view["linked_goals"]
        provenance.withdraw(s, view)
    for number in (run["id"], issued["run"]):
        old = cmd(run=number)["current"]
        assert old["citation"]["state"] == "withdrawn" and not old["artifact"]
    assert not cmd("sources")["sources"]
    n = len(log)
    with pytest.raises(ValueError):
        cmd("recheck", run=run["id"], target=latest, limit=12, stamp=cmd()["stamp"])
    assert len(log) == n


def test_incompatible_and_tampered_sources_hold_without_model_calls(tmp_path):
    path = tmp_path / "tamper.sqlite"
    old, log, _, ref, cmd = sample(path)
    revise(path, ref, old["citation"]["id"], "原始设备数据有缺口，不能继续使用。")
    view = cmd()["current"]
    assert view["citation"]["state"] == "incompatible" and not view["artifact"]
    with database(path) as s:
        key = old["citation"]["id"]
        data = json.loads(
            s.conn.execute("select payload from entries where id=?", (key,)).fetchone()[0]
        )
        data["message"] = REVISED
        s.conn.execute("update entries set payload=? where id=?", (encode(data), key))
    stale = cmd()["current"]
    assert stale["status"] == "blocked" and not stale["artifact"]
    with pytest.raises(ValueError):
        cmd("source_archive", run=old["id"])
    assert len(log) == 6


def test_revision_during_a_call_cancels_outdated_delivery(tmp_path):
    path = tmp_path / "race.sqlite"
    ref = workspace(path)
    with database(path) as s:
        note = execute(s, dict(op="note", kind="evidence", message=CSV, role=1, **ref))
    from nivri.engine import Runtime
    from nivri.missions import Missions

    source = Missions(Runtime(None)).command(path, dict(op="mission_sources", **ref))["sources"][0]

    def update(stage, reply, count):
        if count == 1:
            revise(path, ref, note["id"])
        return reply

    got, log, _, _ = launch(
        path, ref=ref, citation=dict(id=source["id"], hash=source["hash"]), override=update
    )
    assert got["code"] == "stale" and len(log) == 1 and not got["artifact"]


def test_two_rechecks_do_not_reopen_an_approved_ancestor(tmp_path):
    path = tmp_path / "twice.sqlite"
    a, log, board, ref, cmd = sample(path)

    def apply(old, table):
        target = revise(path, ref, old["citation"]["id"], table)
        assert [item["run"] for item in cmd()["corrections"]] == [old["id"]]
        ticket = cmd("recheck", run=old["id"], target=target, stamp=cmd()["stamp"], limit=12)
        board.thread.join(10)
        return cmd(**ticket)["current"]

    b = apply(a, REVISED)
    c = apply(b, CSV.replace("南,30,3", "南,30,5"))
    assert c["artifact"] and not cmd()["corrections"]
    assert cmd(run=a["id"])["current"]["citation"]["replacement"] == c["id"]
    with database(path) as s:
        key = a["citation"]["id"]
        row = json.loads(s.conn.execute("select payload from entries where id=?", (key,)).fetchone()[0])
        row["message"] = REVISED
        s.conn.execute("update entries set payload=? where id=?", (encode(row), key))
    assert cmd()["current"]["status"] == "blocked"
    assert len(log) == 18


def test_raw_input_diffs_and_notice_deferral_apply_to_only_one_change(tmp_path):
    path = tmp_path / "inputs.sqlite"
    old, log, _, ref, cmd = sample(path)
    change = dict(UPDATE, run=old["id"], table=CSV.replace("南,30,3", "南,60,6"))
    pre = cmd("source_preview", **change)
    assert pre["changes"][0]["inputs_changed"] and not pre["changes"][0]["changed"]
    assert not pre["changes"][1]["inputs_changed"]
    assert pre["cells"] == [
        dict(row="南", column="发包数", before="30", after="60"),
        dict(row="南", column="丢包数", before="3", after="6"),
    ]
    first = revise(path, ref, old["citation"]["id"], change["table"])
    alert = cmd()["corrections"][0]
    assert not alert["deferred"]
    data = dict(run=old["id"], target=first, state=alert["state"])
    cmd("defer_source", **data)
    assert cmd()["corrections"][0]["deferred"]
    assert cmd()["current"]["status"] == "superseded"
    revise(path, ref, first, REVISED)
    assert not cmd()["corrections"][0]["deferred"]
    with pytest.raises(ValueError):
        cmd("defer_source", **data)
    with pytest.raises(ValueError):
        cmd("source_archive")
    assert len(log) == 6


def test_revised_method_source_stops_an_active_borrower(tmp_path):
    path = tmp_path / "borrow.sqlite"
    old, _, _, ref, _ = sample(path)

    def correction(stage, reply, count):
        if count == 1:
            revise(path, ref, old["citation"]["id"])
        return reply

    got, calls, _, _ = launch(path, table=REVISED, share=True, ref=ref, override=correction)
    with database(path) as s:
        assert s.by_id("mission", got["id"])["methods"]
    assert got["code"] == "stale" and len(calls) == 1 and not got["artifact"]
