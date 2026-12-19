"""Owner-directed local inference. All fixtures are synthetic and offline."""

import threading
import time

import pytest

from nivri.connect import agent
from nivri.engine import LocalModel, Runtime, runs
from nivri.service import execute
from nivri.store import database, encode
from nivri.team import setup


def fixture(tmp_path):
    db = tmp_path / "personal.sqlite3"
    with database(db) as s:
        setup(s, ["Ada", "Bo"], "never automatically send the owner's route")
        p = execute(
            s,
            dict(
                op="project",
                role=1,
                key="demo",
                title="private title",
                goal="confidential",
                version="v1",
            ),
        )
        for kind, msg in (("note", "no unrelated drafts"), ("evidence", "sample 45 of 50")):
            r = execute(
                s, dict(op="note", role=1, key="demo", expected=p["id"], kind=kind, message=msg)
            )
    return db, dict(
        op="model_preview",
        role=2,
        key="demo",
        expected=p["id"],
        message="What is missing?",
        evidence=[r["id"]],
    )


def wait(db):
    for _ in range(180):
        with database(db) as s:
            rows = runs(s)
            if rows and rows[-1]["status"] != "running":
                return rows[-1]
        time.sleep(0.02)
    pytest.fail("no receipt")


def answer(body, control):
    return dict(text="unverified", finish="stop", prompt_tokens=42, completion_tokens=3)


def test_preview_bound_to_exact_request(tmp_path):
    db, d = fixture(tmp_path)
    calls = []
    rt = Runtime(LocalModel("unit", 8001), infer=lambda b, c: calls.append(b) or answer(b, c))
    view = rt.action(db, "personal", d)
    assert not calls and "sample 45 of 50" in encode(view["messages"])
    for phrase in ("confidential", "route", "unrelated drafts", "private title"):
        assert phrase not in encode(view["messages"])
    start = dict(d, op="model_run", permit=view["permit"])
    for bad in [
        dict(start, role=1),
        dict(start, message="new"),
        dict(start, evidence=[]),
        dict(start, expected=34),
    ]:
        with pytest.raises(ValueError):
            rt.action(db, "personal", bad)
    with pytest.raises(ValueError):
        rt.action(db, "demo", start)
    with database(db) as s:
        with pytest.raises(ValueError):
            agent(s, 2, start)
    assert not calls
    assert rt.action(db, "personal", start)["id"] == rt.action(db, "personal", start)["id"]
    result = wait(db)
    assert result["text"] == "unverified" and result["status"] == "succeeded"
    assert result["completion_tokens"] == 3 and len(calls) == 1
    assert calls[0]["messages"] == view["messages"]
    with database(db) as s:
        assert not list(s.get("review")) and not list(s.get("remember"))
        assert len(list(s.get("note"))) == 2


def test_invalid_evidence_and_settings(tmp_path):
    db, d = fixture(tmp_path)
    rt = Runtime(LocalModel("unit", 8001))
    for bad in (
        dict(d, evidence=[d["evidence"][0] - 1]),
        dict(d, evidence=[9876]),
        dict(d, role=999),
        dict(d, message=""),
        dict(d, endpoint="https://example.org"),
        dict(d, evidence=d["evidence"] * 2),
    ):
        with pytest.raises(ValueError):
            rt.action(db, "personal", bad)
    for port in (80, True, "11434", 650000):
        with pytest.raises(ValueError):
            LocalModel("unit", port)
    with pytest.raises(ValueError):
        Runtime(None).action(db, "personal", d)


@pytest.mark.parametrize("cancel", [True, False])
def test_cancel_and_changed_project(tmp_path, cancel):
    db, d = fixture(tmp_path)
    started = threading.Event()
    resume = threading.Event()

    def slow(b, c):
        started.set()
        resume.wait(3)
        return answer(b, c)

    rt = Runtime(LocalModel("unit", 8001), infer=slow)
    try:
        item = rt.action(
            db, "personal", dict(d, op="model_run", permit=rt.action(db, "personal", d)["permit"])
        )
        assert started.wait(1)
        second = rt.action(db, "personal", dict(d, message="different"))
        with pytest.raises(ValueError):
            rt.action(
                db, "personal", dict(d, message="different", op="model_run", permit=second["permit"])
            )
        with database(db) as s:
            p = s.last("project", "demo")
            s.put("project", "demo", version="v2", owner=1, stage=0, title="new", goal="new")
            assert p["version"] == "v1"
        if cancel:
            rt.action(db, "personal", dict(op="model_cancel", run=item["id"]))
    finally:
        resume.set()
    row = wait(db)
    assert row["status"] == ("cancelled" if cancel else "stale")
    assert "text" not in row
    with database(db) as s:
        assert len(list(s.get("run_end"))) == 1


@pytest.mark.parametrize(
    "mode,status", [("exception", "failed"), ("truncated", "incomplete"), ("timeout", "failed")]
)
def test_record_failed_and_incomplete_without_leaking(tmp_path, mode, status):
    db, d = fixture(tmp_path)

    def ask(b, c):
        if mode == "exception":
            raise RuntimeError("provider detail stays private")
        if mode == "timeout":
            c.stop()
        return dict(answer(b, c), finish="length")

    rt = Runtime(LocalModel("unit", 8001), infer=ask)
    rt.action(db, "personal", dict(d, op="model_run", permit=rt.action(db, "personal", d)["permit"]))
    receipt = wait(db)
    assert receipt["status"] == status and "provider detail" not in encode(receipt)
    assert ("text" in receipt) == (mode == "truncated")


def test_expired_confirmation_and_changed_role(tmp_path, monkeypatch):
    from nivri import engine

    db, d = fixture(tmp_path)
    rt = Runtime(LocalModel("unit", 8001), infer=answer)
    preview = rt.action(db, "personal", d)
    now = engine.time.monotonic()
    with monkeypatch.context() as mp:
        mp.setattr(engine.time, "monotonic", lambda: now + 302)
        with pytest.raises(ValueError):
            rt.action(db, "personal", dict(d, op="model_run", permit=preview["permit"]))
    with database(db) as s:
        m = s.last("member", "2")
        execute(
            s,
            dict(
                op="member",
                role=2,
                name="Other",
                lens=2,
                expected=m["id"],
                authority="owner",
                why="changed",
            ),
        )
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(d, op="model_run", permit=preview["permit"]))
    with database(db) as s:
        assert not runs(s)


def test_finished_receipt_cannot_leave_an_unlocked_busy_slot(tmp_path, monkeypatch):
    from contextlib import contextmanager

    from nivri import engine

    db, request = fixture(tmp_path)
    rt = Runtime(LocalModel("unit", 8001), infer=answer)
    committed = threading.Event()
    observations = []

    @contextmanager
    def observe(path):
        with database(path) as s:
            yield s
            finished = bool(list(s.get("run_end")))
        # A separate reader can now see the receipt. Observe the exact
        # scheduling boundary without sleeping or relying on thread speed.
        if finished and not committed.is_set():
            observations.append(rt.active is None or rt.slot.locked())
            committed.set()

    monkeypatch.setattr(engine, "database", observe)
    preview = rt.action(db, "personal", request)
    rt.action(db, "personal", dict(request, op="model_run", permit=preview["permit"]))
    assert committed.wait(5)
    assert observations == [True]
    second = rt.action(db, "personal", request)
    rt.action(db, "personal", dict(request, op="model_run", permit=second["permit"]))
    assert wait(db)["status"] == "succeeded"
    with database(db) as s:
        assert len(list(s.get("run_end"))) == 2
