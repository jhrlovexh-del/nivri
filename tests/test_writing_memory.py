"""Writing memory is chronological, local to the project, and controlled by its owner."""

import pytest
from test_document_trace import modify
from test_goal_routing import MEASURE, RAW, propose
from test_missions import bind, wait
from test_writer_transfer import BAD1, BAD2, NEXT, previous, send, shifts, writers

from nivri import document_trace, missions, writing_memory
from nivri.store import database, digest, encode, export_file, restore_file


def intervening(call):
    route, cmd = propose(call, MEASURE + "\n" + RAW)
    assert route["kind"] == "calculation" and route["limit"] == 0
    row = call("start", **cmd)
    current = call(**row)["current"]
    assert current["status"] == "delivered" and not current["calls"]
    return row["run"]


def pref(call, *, enabled, goal=NEXT):
    summary, cmd = propose(call, goal)
    memory = summary["writers"]["memory"]
    assert memory and memory["enabled"] is not enabled
    cmd.pop("delivery")
    return dict(cmd, previous=memory["previous"], enabled=enabled)


def in_copy(board, path):
    with database(path) as s:
        p = s.last("project", "team")

    def call(op="status", **kwargs):
        return board.command(path, dict(op="mission_" + op, key=p["key"], expected=p["id"], **kwargs))

    return call


@pytest.mark.parametrize("separate", [True, False])
def test_different_work_in_between_binds_the_new_decision_to_both_records(tmp_path, separate):
    board, call, old = previous(tmp_path, separate=separate)
    calls, board.runtime.infer = writers()
    between = intervening(call)
    route, cmd = propose(call, NEXT)
    item = route["writers"]
    assert item["hint"]["previous"] == old["id"] and item["memory"]["skipped"] == 1
    assert item["memory"]["enabled"] and not calls
    assert not propose(call, NEXT, keep_writers=True)[0]["writers"]["memory"]
    assert not propose(call, NEXT.replace("入场", "示范"))[0]["writers"]["hint"]
    assert not propose(call, NEXT.replace("主持稿", "说明书"))[0].get("writers", {}).get("hint")
    call("start", **cmd)
    run = wait(board, call)
    assert run["status"] == "delivered" and run["calls"] == 3
    (change,) = shifts(run)
    assert change["previous"] == old["id"] and change["context"] == item["hint"]["context"]
    assert change["id"] < min(x["id"] for x in run["events"] if x["kind"] == "request")
    for private in (BAD1, BAD2, MEASURE, RAW, item["hint"]["proof"], item["hint"]["context"]):
        assert private not in encode(calls)
    assert not propose(call, NEXT)[0]["writers"]["hint"]
    assert call(run=run["id"])["current"]["artifact"] == run["artifact"]
    modify(tmp_path / "personal.sqlite3", between, lambda x: x.update(goal="被更改的中间记录"))
    assert call(run=run["id"])["current"]["status"] == "blocked"
    assert len(calls) == 3


def test_persist_pause_and_resume_without_reusing_any_old_preview(tmp_path):
    board, call, old = previous(tmp_path)
    log, board.runtime.infer = writers()
    intervening(call)
    _, before = propose(call, NEXT)
    pause = pref(call, enabled=False)
    assert call("writer_memory", **pause) == dict(previous=old["id"], enabled=False)
    with pytest.raises(ValueError):
        call("writer_memory", **pause)
    with pytest.raises(ValueError):
        call("start", **before)
    again = in_copy(board, tmp_path / "personal.sqlite3")
    disabled, skipped = propose(again, NEXT)
    assert not disabled["writers"]["hint"] and not disabled["writers"]["memory"]["enabled"]
    assert not propose(again, NEXT.replace("纸艺小组", "手工班"))[0]["writers"]["hint"]
    again("writer_memory", **pref(again, enabled=True))
    for cmd in (before, skipped):
        with pytest.raises(ValueError):
            again("start", **cmd)
    enabled, now = propose(again, NEXT)
    assert enabled["writers"]["memory"]["revision"] > 0
    assert enabled["writers"]["hint"]["previous"] == old["id"] and not log
    again("start", **now)
    assert wait(board, again)["status"] == "delivered" and len(log) == 3


@pytest.mark.parametrize(
    "change",
    [
        {"proof": "f" * 64},
        {"previous": True},
        {"previous": 999999},
        {"enabled": 0},
        {"enabled": True},
        {"limit": 6},
        {"with_chatgpt": True},
        {"source_ref": "0" * 64},
        {"keep_writers": True},
        {"goal": NEXT.replace("入场", "彩排")},
        {"extra": True},
    ],
)
def test_no_setting_change_for_wrong_source_scope_or_preview(tmp_path, change):
    board, call, _ = previous(tmp_path)
    log, board.runtime.infer = writers()
    pause = pref(call, enabled=False)
    with pytest.raises(ValueError):
        call("writer_memory", **(pause | change))
    assert propose(call, NEXT)[0]["writers"]["memory"]["enabled"] and not log
    with database(tmp_path / "personal.sqlite3") as s:
        assert not list(s.get("writing_preference"))


def test_more_recent_unassisted_success_supersedes_old_failure_across_unrelated_work(tmp_path):
    board, call, _ = previous(tmp_path)
    log, board.runtime.infer = writers()
    intervening(call)
    _, performed = send(board, call, NEXT, keep_writers=True)
    assert performed["status"] == "delivered" and not shifts(performed)
    intervening(call)
    assert not propose(call, NEXT)[0]["writers"]["memory"] and len(log) == 3


def test_another_model_in_the_same_seat_is_not_the_original_writer(tmp_path):
    board, call, _ = previous(tmp_path)
    intervening(call)
    log, board.runtime.infer = writers()
    _, formerly_valid = propose(call, NEXT)
    with database(tmp_path / "personal.sqlite3") as s:
        cfg = dict(model="new-writer", port=18124, tokens=640, timeout=20)
        bind(s, dict(op="model_add", **cfg))
        bind(
            s,
            dict(
                op="binding",
                role=1,
                expected=s.last("member", "1")["id"],
                mode="model",
                model_key=digest(cfg),
                key="team",
                project_id=s.last("project", "team")["id"],
            ),
        )
    with pytest.raises(ValueError):
        call("start", **formerly_valid)
    assert not propose(call, NEXT)[0]["writers"]["hint"] and not log


def test_pause_does_not_age_out_when_multiple_unrelated_tasks_arrive(tmp_path):
    board, call, old = previous(tmp_path)
    log, board.runtime.infer = writers()
    call("writer_memory", **pref(call, enabled=False))
    for metric in ("求时延的中位数", "求时延的合计"):
        plan, cmd = propose(call, metric + "\n" + RAW)
        assert plan["limit"] == 0
        call("start", **cmd)
    item = propose(call, NEXT)[0]["writers"]
    assert not item["hint"] and not item["memory"]["enabled"]
    assert item["memory"]["skipped"] == 2 and item["memory"]["previous"] == old["id"]
    assert not log


@pytest.mark.parametrize("cut", ["unanswered", "paused", "complete", "before"])
def test_recovery_does_not_renew_an_obsolete_preference_or_destroy_the_old_delivery(tmp_path, cut):
    board, call, old = previous(tmp_path)
    log, board.runtime.infer = writers()
    between = intervening(call)
    _, delivered = send(board, call, NEXT)
    request = next(e for e in delivered["events"] if e["kind"] == "request")["id"]
    stop = {"unanswered": request, "paused": request - 1, "before": between, "complete": 10**8}[cut]
    db = tmp_path / "personal.sqlite3"
    fragment, restored = tmp_path / "prefix.sqlite", tmp_path / "restored.sqlite"
    archive = tmp_path / "copy.ndjson"
    with database(db) as source, database(fragment) as dest:
        dest.conn.executemany(
            "insert into entries values(?,?,?,?,?)",
            source.conn.execute("select * from entries where id<=? order by id", (stop,)),
        )
        export_file(dest, archive)
    original = in_copy(board, fragment)
    recent = original()["current"]
    if cut == "paused":
        assert recent["resumable"]
    if cut == "before":
        assert propose(original, NEXT)[0]["writers"]["hint"]["previous"] == old["id"]
    if cut == "unanswered":
        assert recent["code"] == "unresolved" and not recent["resumable"]
        assert not propose(original, NEXT)[0]["writers"]["hint"]
    with database(restored) as s:
        restore_file(s, archive)
        past, seats = document_trace.archived_seats(s, s.by_id("mission", old["id"]))
        assert writing_memory.choose(s, past, NEXT, missions.choose(past, seats)) == (None, None)
    replay = in_copy(board, restored)
    assert not replay()["enabled"]
    with pytest.raises(ValueError, match="未切换到外部服务"):
        propose(replay, NEXT)
    view = replay()["current"]
    if cut == "complete":
        assert view["status"] == "delivered" and view["artifact"] == delivered["artifact"]
    if cut in ("paused", "unanswered"):
        assert not view["resumable"]
        assert view["code"] == ("writing_paused" if cut == "paused" else "unresolved")
        with pytest.raises(ValueError):
            replay("resume", run=view["id"], stamp=replay()["stamp"])
    assert len(log) == 3
