"""A decision row cannot substitute for a reconstructed, independent review."""

import json
from unittest.mock import patch

import pytest
from test_missions import FINAL, board_for, scripted, start, wait

from nivri.store import database, encode


def delivered(tmp_path, *, separate=True):
    log = []
    board, cmd = board_for(tmp_path, scripted(log), separate=separate)
    start(cmd)
    run = wait(board, cmd)
    assert run["status"] == "delivered"
    return board, cmd, log, run


def modify(path, key, change):
    with database(path) as s:
        data = json.loads(
            s.conn.execute("select payload from entries where id=?", (key,)).fetchone()[0]
        )
        change(data)
        s.conn.execute("update entries set payload=? where id=?", (encode(data), key))


@pytest.mark.parametrize(
    "kind,stage,edit",
    [
        ("request", "复核", lambda d: d.update(request_hash="fake")),
        ("request", "执行", lambda d: d.update(parents=[])),
        ("request", "复核", lambda d: d.update(model="author")),
        ("response", "复核", lambda d: d.update(text="证据不足")),
        ("response", "执行", lambda d: d.update(text="原稿已经改动")),
        ("response", "整合", lambda d: d.update(model="different")),
        ("response", "复核", lambda d: d.update(request=1)),
        ("plan", None, lambda d: d["tasks"][0].update(role=3)),
        ("return", None, lambda d: d.update(affected=[1, 2])),
        ("decision", None, lambda d: d["check"].update(reason="改写判断")),
    ],
)
def test_lost_lineage_invalidates_delivery_without_external_calls(tmp_path, kind, stage, edit):
    board, cmd, log, run = delivered(tmp_path)
    row = next(e for e in reversed(run["events"]) if e["kind"] == kind and e.get("stage") == stage)
    modify(tmp_path / "personal.sqlite3", row["id"], edit)
    with (
        patch("nivri.connections.infer", side_effect=AssertionError),
        patch.object(board.runtime, "infer", side_effect=AssertionError),
    ):
        stale = cmd()["current"]
    assert stale["code"] == "document_mismatch" and not stale["artifact"] and len(log) == 7


def test_missing_or_extra_events_cannot_be_certified(tmp_path):
    _, cmd, log, run = delivered(tmp_path)
    with database(tmp_path / "personal.sqlite3") as s:
        s.put("mission_event", str(run["id"]), action="invalid", stage="拆解", source=2)
    assert not cmd()["current"]["artifact"] and len(log) == 7


def truncated(tmp_path, stop, *, before=False):
    board, cmd, log, run = delivered(tmp_path, separate=False)
    cut = next(e["id"] for e in run["events"] if stop(e))
    path = tmp_path / "prefix.sqlite"
    with database(tmp_path / "personal.sqlite3") as s, database(path) as dest:
        dest.conn.executemany(
            "insert into entries values(?,?,?,?,?)",
            s.conn.execute("select * from entries where id<=? order by id", (cut - int(before),)),
        )
        p = dest.last("project", "team")

    def command(op="status", **extra):
        return board.command(path, dict(op="mission_" + op, key=p["key"], expected=p["id"], **extra))

    return board, command, log, run, path


@pytest.mark.parametrize("stage,remaining", [("拆解", 6), ("执行", 5), ("整合", 3), ("返工", 1)])
def test_only_unsent_steps_are_resumed(tmp_path, stage, remaining):
    board, cmd, log, run, _ = truncated(
        tmp_path, lambda e: e["kind"] == "response" and e.get("stage") == stage
    )
    state = cmd()
    assert state["current"]["resumable"] and state["current"]["calls"] == 7 - remaining
    cmd("resume", stamp=state["stamp"], run=run["id"])
    after = wait(board, cmd)
    assert after["status"] == "delivered" and after["calls"] == 7 and after["artifact"]["text"] == FINAL
    assert len(log) == 7 + remaining and log[7:] == log[7 - remaining : 7]
    with pytest.raises(ValueError):
        cmd("resume", stamp=state["stamp"], run=run["id"])


def test_unanswered_request_or_modified_prefix_cannot_be_resent(tmp_path):
    _, cmd, log, run, path = truncated(
        tmp_path, lambda e: e["kind"] == "request" and e.get("stage") == "执行"
    )
    state = cmd()
    assert state["current"]["code"] == "unresolved" and not state["current"]["resumable"]
    with pytest.raises(ValueError):
        cmd("resume", stamp=state["stamp"], run=run["id"])
    assert len(log) == 7


def test_no_resume_after_tamper_or_owner_hold(tmp_path):
    _, cmd, log, run, path = truncated(
        tmp_path, lambda e: e["kind"] == "response" and e.get("stage") == "整合"
    )
    state = cmd()
    assert state["current"]["resumable"]
    issue = cmd("judge", goal=run["goal"])
    cmd("label", goal=run["goal"], label="hold", ticket=issue["ticket"], days=7)
    assert cmd()["current"]["code"] == "owner_hold"
    with pytest.raises(ValueError):
        cmd("resume", stamp=state["stamp"], run=run["id"])
    record = cmd("examples")
    cmd("disable", receipt=record["examples"][0]["id"], revision=record["revision"])
    first = next(e for e in run["events"] if e["kind"] == "request")
    modify(path, first["id"], lambda d: d.update(name="改过"))
    assert not cmd()["current"]["resumable"]
    with pytest.raises(ValueError):
        cmd("resume", stamp=state["stamp"], run=run["id"])
    assert len(log) == 7


def test_parallel_response_cannot_hide_another_unknown_request(tmp_path, monkeypatch):
    from threading import Barrier, Event

    from nivri.missions import Run

    here = Barrier(2)
    returned = Event()
    prev = Run.event

    def notify(self, kind, **fields):
        rid = prev(self, kind, **fields)
        if kind == "response" and fields.get("part") == 2:
            returned.set()
        return rid

    monkeypatch.setattr(Run, "event", notify)
    log = []
    reply = scripted(log)

    def inference(body, control):
        if "【执行】" in body["messages"][0]["content"]:
            here.wait(4)
            if (
                "开场" in body["messages"][-1]["content"]
                and "讨论" not in body["messages"][-1]["content"]
            ):
                assert returned.wait(4)
        return reply(body, control)

    board, cmd = board_for(tmp_path, inference)
    start(cmd)
    run = wait(board, cmd)
    assert run["status"] == "delivered", run["code"]
    work = [e for e in run["events"] if e.get("stage") == "执行"]
    assert [e["kind"] for e in work] == ["request", "request", "response", "response"]
    assert [e["part"] for e in work[2:]] == [2, 1]
    copy = tmp_path / "split.sqlite"
    with database(tmp_path / "personal.sqlite3") as s, database(copy) as dest:
        dest.conn.executemany(
            "insert into entries values(?,?,?,?,?)",
            s.conn.execute("select * from entries where id<=? order by id", (work[2]["id"],)),
        )
        project = dest.last("project", "team")
    ref = dict(key="team", expected=project["id"])
    state = board.command(copy, dict(op="mission_status", **ref))
    assert state["current"]["code"] == "unresolved" and not state["current"]["resumable"]
    with pytest.raises(ValueError):
        board.command(copy, dict(op="mission_resume", run=run["id"], stamp=state["stamp"], **ref))
    assert len(log) == 7


def test_competing_continuations_do_not_reissue_a_step_or_close_each_other(tmp_path, monkeypatch):
    from threading import Event

    from nivri.engine import Runtime
    from nivri.missions import Missions, Run

    a, cmd, log, run, path = truncated(
        tmp_path, lambda e: e["kind"] == "response" and e.get("stage") == "拆解"
    )
    with database(path) as s:
        p = s.last("project", "team")
    trigger = Event()
    in_flight = Event()
    finish = Event()
    original = Run.execute

    def resume(self):
        if self.board is a:
            assert trigger.wait(5)
        return original(self)

    monkeypatch.setattr(Run, "execute", resume)
    infer = scripted(log)

    def slow(body, control):
        in_flight.set()
        assert finish.wait(5)
        return infer(body, control)

    b = Missions(Runtime(None, infer=slow))
    kwargs = dict(stamp=cmd()["stamp"], run=run["id"])
    cmd("resume", **kwargs)
    b.command(path, dict(op="mission_resume", key=p["key"], expected=p["id"], **kwargs))
    try:
        assert in_flight.wait(5)
        trigger.set()
        a.thread.join(3)
        assert not a.thread.is_alive()
        with database(path) as s:
            assert not s.last("mission_end", str(run["id"]))
    finally:
        finish.set()
        trigger.set()
    assert wait(b, cmd)["status"] == "delivered"
    assert len(log) == 13


def test_historical_decision_alone_is_insufficient_even_without_new_links(tmp_path):
    from nivri import document_trace, missions

    _, _, log, run = delivered(tmp_path)
    with database(tmp_path / "personal.sqlite3") as s:
        meta = s.by_id("mission", run["id"])
        events, assigned = document_trace.history(s, meta, missions.choose)
        for item in events:
            item.pop("link")
        meta.pop("flow")
        assert document_trace.play(meta, events, assigned)["sha256"] == run["artifact"]["sha256"]
        review = next(e for e in reversed(events) if e["action"] == "response" and e["stage"] == "复核")
        review["text"] = "无效审批"
        with pytest.raises(ValueError):
            document_trace.play(meta, events, assigned)
    assert len(log) == 7
