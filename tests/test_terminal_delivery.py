"""Hard exits on both sides of a real SQLite COMMIT. All model replies are fixed local fixtures."""

import subprocess
import sys
from pathlib import Path

import pytest
from test_briefing import REVIEW, TEAM, A, B, propose, sources, team
from test_document_trace import delivered
from test_lab_delivery import models
from test_lab_delivery import simulated_container as simulated_container
from test_lab_delivery import start as experiment
from test_selection_team import room, suggestion
from test_table_projects import launch

from nivri import portable, terminal_delivery
from nivri.missions import Run
from nivri.store import database, encode

CHILD = """
import json,os,sys
sys.path.insert(0,sys.argv[1])
from nivri.engine import Runtime
from nivri.missions import Missions,Run
from nivri.store import Store, encode
path,when=sys.argv[2:4]
data=json.loads(sys.stdin.buffer.read())
answers=iter(data["answers"])
def fixture(body,control):
    return dict(finish="stop",reported_model=body["model"],text=encode(next(answers)))
board=Missions(Runtime(None,infer=fixture))
put=Store.put
def before(s,kind,key,*args,**kw):
    r=put(s,kind,key,*args,**kw)
    if kind=="mission_end" and kw.get("committed_review") and when=="before":
        os._exit(73)
    return r
Store.put=before
event=Run.event
def after(job,kind,**kw):
    r=event(job,kind,**kw)
    if kind=="response" and kw.get("stage")=="交接复核" and when=="after":
        os._exit(74)
    return r
Run.event=after
board.command(path,data["message"])
board.thread.join(15)
raise RuntimeError("fixture missed the selected boundary")
"""


def confirmed(path, run, stage):
    assert run["status"] == "delivered", run.get("reason")
    with database(path) as s:
        key = str(run["id"])
        rows = list(s.get("mission_event", key))
        replies = [r for r in rows if r["action"] == "response"]
        responses = {e["request"] for e in replies}
        assert len(replies) == len(responses) == run["calls"]
        assert responses == {e["id"] for e in rows if e["action"] == "request"}
        ends = list(s.get("mission_end", key))
        assert len(ends) == 1
        assert replies[-1]["stage"] == stage
        assert replies[-1]["id"] == ends[0]["committed_review"] < rows[-1]["id"] < ends[0]["id"]
        assert all(
            e["action"] in terminal_delivery.ALLOWED[run["delivery"]]
            for e in rows
            if e["id"] > replies[-1]["id"]
        )
        return len(rows), len(ends)


@pytest.mark.parametrize("when,exitcode", [("before", 73), ("after", 74)])
def test_process_terminates_at_last_review_transaction(tmp_path, when, exitcode):
    path, ref, board, calls, call, _, _ = team(tmp_path)
    sources(path, ref)
    _, cmd = propose(call, TEAM)
    message = dict(op="mission_start", **ref, **cmd)
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            CHILD,
            str(Path(__file__).resolve().parents[1]),
            str(path),
            when,
        ],
        input=encode(dict(message=message, answers=[A, B, REVIEW])).encode(),
        cwd=tmp_path,
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == exitcode, result.stderr.decode("utf8", "replace")[-600:]
    state = call()
    view = state["current"]
    assert view["closed"] is (when != "before")
    assert view["calls"] == 3 and not view["resumable"] and not calls
    if when == "before":
        assert view["status"] == "interrupted" and view["code"] == "unresolved"
        assert not view["artifact"]
        with database(path) as s:
            assert not list(s.get("mission_end"))
            assert s.last("mission_event", str(view["id"]))["action"] == "request"
    else:
        count = confirmed(path, view, "交接复核")
        assert view["artifact"]["team"]["dispute"]
        assert call()["current"]["artifact"] == view["artifact"]
        path2 = tmp_path / "portable.jsonl"
        proof = portable.export_checked(path, path2)["deliveries"]
        restored = portable.inspect(path2, proof["proof"])["deliveries"]
        assert restored == proof and restored["states"] == {"delivered": 1}
        assert count == confirmed(path, call()["current"], "交接复核")
    with pytest.raises(ValueError):
        call("resume", stamp=state["stamp"], run=view["id"])
    assert not calls and board.active is None


def test_return_is_not_a_final_approval_and_old_checks_do_not_survive(tmp_path):
    rejected = dict(REVIEW, verdict="退回")
    revised = dict(A, action="确认生效时间")
    answers = [A, B, rejected, revised, REVIEW]
    path, ref, board, seen, call, _, finish = team(tmp_path, lambda stage, n: answers[n - 1])
    sources(path, ref)
    _, cmd = propose(call, TEAM)
    call("start", **cmd)
    result = finish()
    assert len(seen) == 5
    confirmed(path, result, "交接复核")
    with database(path) as s:
        rows = list(s.get("mission_event"))
        assert len([r for r in rows if r["action"] == "brief_delivery"]) == 1
        assert len([r for r in rows if r["action"] == "response" and r["stage"] == "交接复核"]) == 2
    assert board.active is None


def test_return_cannot_replace_a_real_disagreement_with_a_missing_field(tmp_path):
    answers = [A, B, dict(REVIEW, verdict="退回"), dict(A, action="补录缺项")]
    path, ref, board, seen, call, _, finish = team(tmp_path, lambda stage, n: answers[n - 1])
    sources(path, ref)
    _, cmd = propose(call, TEAM)
    call("start", **cmd)
    run = finish()
    assert len(seen) == 4 and not board.active
    assert run["status"] == "blocked" and not run["artifact"]
    with database(path) as s:
        assert not any(r["action"] == "brief_delivery" for r in s.get("mission_event"))
        assert not s.last("mission_end", str(run["id"])).get("committed_review")


def test_commit_verification_failure_cannot_fall_back_to_an_unverified_end(tmp_path, monkeypatch):
    def reject(*args):
        raise ValueError("mismatch")

    monkeypatch.setattr(terminal_delivery.table_flow, "verified", reject)
    path = tmp_path / "mismatch.sqlite"
    result, seen, _, _ = launch(path)
    assert result["status"] == "blocked" and not result["artifact"]
    assert result["code"] == "table_mismatch" and len(seen) == 6
    with database(path) as s:
        end = s.last("mission_end", str(result["id"]))
        assert end["status"] == "blocked" and not end["artifact"] and "committed_review" not in end
        assert len(list(s.get("mission_end"))) == 1
        assert not any(r["action"] == "inspection" for r in s.get("mission_event"))


def test_text_after_rework_has_one_decision_per_review(tmp_path):
    board, cmd, seen, view = delivered(tmp_path, separate=False)
    path = tmp_path / "personal.sqlite3"
    confirmed(path, view, "复核")
    with database(path) as s:
        notes = list(s.get("mission_event"))
        assert len([r for r in notes if r["action"] == "decision"]) == 2
    assert board.active is None and len(seen) == view["calls"]
    assert cmd()["current"]["artifact"] == view["artifact"]


def test_selection_persists_dissent_without_granting_approval(tmp_path):
    def reject(stage, n):
        return dict(suggestion(), verdict="暂缓") if stage == "选型复核" else suggestion()

    path, _, board, seen, _, start, finish = room(tmp_path, reject)
    start()
    run = finish()
    confirmed(path, run, "选型复核")
    assert not run["artifact"]["team"]["approved"] and board.active is None
    assert len(seen) == run["calls"]


def test_table_inspection_and_packaging_are_included(tmp_path):
    path = tmp_path / "table.sqlite"
    view, seen, board, _ = launch(path)
    confirmed(path, view, "核对数据")
    assert len(seen) == view["calls"] == 6 and view["artifact"]["archive"]
    assert not board.runtime.mission_busy


@pytest.mark.usefixtures("simulated_container")
def test_lab_verification_has_no_second_model_or_workshop_invocation(tmp_path, request):
    measurements = request.getfixturevalue("simulated_container")
    path = tmp_path / "experiment.sqlite"
    log = []
    board, _, view = experiment(path, models(log))
    confirmed(path, view, "实验复核")
    assert len(log) == view["calls"] and len(measurements) == 1
    assert not board.runtime.mission_busy


def test_stop_during_certification_cannot_publish_or_duplicate_events(tmp_path, monkeypatch):
    old = Run.checked_elapsed
    checks = []

    def interrupt(job):
        checks.append(job.number)
        if len(checks) == 2:
            job.cancel.set()
        return old(job)

    monkeypatch.setattr(Run, "checked_elapsed", interrupt)
    path, ref, board, seen, call, _, finish = team(tmp_path, lambda stage, n: [A, B, REVIEW][n - 1])
    sources(path, ref)
    _, cmd = propose(call, TEAM)
    call("start", **cmd)
    result = finish()
    assert result["status"] == "blocked" and result["code"] == "cancelled"
    assert not result["artifact"] and len(seen) == 3 and board.active is None
    with database(path) as s:
        rows = list(s.get("mission_event"))
        assert sum(e["action"] == "response" for e in rows) == 3
        assert not any(e["action"] == "brief_delivery" for e in rows)
        ends = list(s.get("mission_end"))
        assert len(ends) == 1 and not ends[0].get("committed_review")


def test_insufficient_evidence_never_counts_as_delivered(tmp_path):
    path = tmp_path / "declined.sqlite"

    def decline(stage, value, n):
        return dict(value, verdict="证据不足") if stage == "核对数据" else value

    result, seen, _, _ = launch(path, override=decline)
    assert result["status"] == "blocked" and not result["artifact"]
    assert result["code"] == "uncertain" and len(seen) == 6
    with database(path) as s:
        assert len(list(s.get("mission_end"))) == 1
        assert not any(r["action"] == "inspection" for r in s.get("mission_event"))
