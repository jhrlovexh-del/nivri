"""Project handover across application instances; no model, network or container required."""

import subprocess
import sys
import threading
from contextlib import closing
from pathlib import Path

import pytest

from nivri import model_center, profiles, project_run, work_records
from nivri.store import database, digest

JOB = "a" * 32
OTHER = "b" * 32
MODEL = dict(model="demo", port=7222, tokens=256, timeout=30)
PERSON = dict(id=2, number=7, origin="import", name="Review")
MEMBER = dict(
    number=7,
    profile=2,
    key=digest(MODEL),
    seat="7",
    role="lead",
    prior=None,
    target=MODEL,
    stamp={"model_target": MODEL},
)
SCOPE = dict(project="sample", filename="sample.whl", sha256="z")
PLAN = dict(module="app", dependency="json", functions=["read"], line=1)


def seed(jobs, job=JOB, **changes):
    order = dict(
        project="p",
        version=1,
        members=[MEMBER],
        lanes=["team"],
        budget=1,
        count=1,
        scope=SCOPE,
        started=0,
    )
    order.update(changes)
    with database(jobs.db) as s:
        s.put("work_order", job, **order)
        s.put("work_state", job, state="paused")
    (jobs.root / job).mkdir(parents=True, exist_ok=True)
    return order


def instances(tmp_path, monkeypatch):
    monkeypatch.setattr(project_run.Jobs, "check", lambda *args: None)
    return [project_run.Jobs(tmp_path, tmp_path) for _ in range(2)]


def test_other_window_sees_runner_and_cannot_duplicate_work(tmp_path, monkeypatch):
    first, other = instances(tmp_path, monkeypatch)
    seed(first)
    seed(first, OTHER)
    entered = threading.Event()
    stop = threading.Event()

    def worker(job):
        entered.set()
        stop.wait(7)

    monkeypatch.setattr(first, "run", worker)
    first.action(dict(op="work_resume", job=JOB))
    assert entered.wait(3)
    try:
        rows = other.action(dict(op="work_list", key="p"))
        assert [r["order"]["key"] for r in rows if r["active"]] == [JOB]
        assert all(r["busy"] for r in rows)
        for job in (JOB, OTHER):
            with pytest.raises(ValueError, match="运行中"):
                other.action(dict(op="work_resume", job=job))
        other.action(dict(op="work_cancel", job=JOB))
        with pytest.raises(ValueError, match="已停止"):
            first.guard(JOB)
    finally:
        stop.set()


def test_durable_vote_precedes_any_replay_even_when_side_files_are_gone(tmp_path, monkeypatch):
    jobs, _ = instances(tmp_path, monkeypatch)
    order = seed(jobs)
    with database(jobs.db) as s:
        s.put("work_state", JOB, state="running")
        s.put("work_event", JOB, lane="team", order=[0], votes={"7": 0}, options=[], replies=[])
        s.put("work_event", JOB, lane="team", index=0, passed=True)

    def fail(*a, **kw):
        pytest.fail("already recorded: no dispatch")

    monkeypatch.setattr(project_run.field_team, "propose", fail)
    jobs.lane(JOB, order, b"data", [PLAN], "team")


def test_repeated_attempt_cannot_rebuild_credits():
    order = dict(lanes=["team"], budget=2)
    events = [
        dict(lane="team", order=[0, 1], votes={}, replies=[]),
        dict(lane="team", index=0, passed=False),
    ]
    assert not project_run.complete(order, events + [events[-1]])
    assert not project_run.complete(order, [events[0], dict(lane="team", index=1, passed=True)])
    assert project_run.complete(order, events + [dict(lane="team", index=1, passed=False)])


def test_completed_project_use_is_not_an_unused_import(tmp_path):
    jobs = project_run.Jobs(tmp_path, tmp_path)
    with database(jobs.db) as s:
        s.put("project", "p", owner=1)
        s.put("member", "7", number=7, origin="import", name="Review")
        assert profiles._unused(s, PERSON)
    seed(jobs)
    with database(jobs.db) as s:
        assert not profiles._unused(s, PERSON)
        assert any(x["status"] == "work_paused" for x in profiles._affected(s, PERSON))
        s.put("work_state", JOB, state="done")
        assert profiles._affected(s, PERSON) == []
        assert not profiles._unused(s, PERSON)


def test_model_pause_shows_both_temporary_and_default_dependencies(tmp_path):
    jobs = project_run.Jobs(tmp_path, tmp_path)
    other = dict(MODEL, port=7223)
    with database(jobs.db) as s:
        for t in [MODEL, other]:
            s.put("local_target", digest(t), target=t)
        binding = s.put("binding", "7", mode="model", target=other, member_id=2)
    seed(
        jobs,
        members=[
            dict(MEMBER, stamp=dict(model_target=MODEL, binding_id=binding["id"], temporary=True))
        ],
    )
    with database(jobs.db) as s:
        for t in [MODEL, other]:
            view = model_center.preview(
                s, dict(op="model_pause", model_key=digest(t), paused=True), None
            )
            assert [entry["status"] for entry in view["affected"]] == ["work_paused"]


def test_reserved_call_survives_lost_side_files_and_rejects_wrong_receipt(tmp_path, monkeypatch):
    jobs, other = instances(tmp_path, monkeypatch)
    with database(jobs.db) as s:
        revision = s.put("local_target", digest(MODEL), target=MODEL)["id"]
    member = dict(MEMBER, revision=revision)
    seed(jobs, members=[member])
    with database(jobs.db) as s:
        s.put("work_state", JOB, state="running")
    folder = jobs.root / JOB / "team"
    folder.mkdir()
    calls = []

    def infer(request, control):
        calls.append(request)
        raise RuntimeError("interrupted")

    monkeypatch.setattr(project_run.field_team.provider, "infer", infer)
    params = (JOB, "team", folder, member, [PLAN], "local-only")
    with pytest.raises(RuntimeError, match="interrupted"):
        jobs.response(*params)
    request = folder / "7-request.json"
    request.rename(folder / "moved")
    with pytest.raises(ValueError, match="禁止重发"):
        other.response(*params)
    (folder / "moved").rename(request)
    (folder / "7-reply.json").write_text('{"seat":"2","key":"other","request_hash":"wrong"}')
    with pytest.raises(ValueError, match="不一致"):
        jobs.response(*params)
    assert len(calls) == 1
    with database(jobs.db) as s:
        assert len(list(s.get("work_dispatch"))) == 1
        assert not list(s.get("work_reply"))


def test_durable_receipt_survives_restart_when_reveal_is_not_committed(tmp_path, monkeypatch):
    jobs, other = instances(tmp_path, monkeypatch)
    with database(jobs.db) as s:
        revision = s.put("local_target", digest(MODEL), target=MODEL)["id"]
    member = dict(MEMBER, revision=revision)
    seed(jobs, members=[member])
    with database(jobs.db) as s:
        s.put("work_state", JOB, state="running")
    folder = jobs.root / JOB / "team"
    folder.mkdir()
    calls = []

    def infer(request, control):
        calls.append(request)
        return dict(reported_model="demo", text="1")

    monkeypatch.setattr(project_run.field_team.provider, "infer", infer)
    params = (JOB, "team", folder, member, [PLAN], "local-only")
    receipt = jobs.response(*params)
    for f in folder.glob("*.json"):
        f.rename(f.with_suffix(".moved"))
    assert other.response(*params) == receipt
    assert len(calls) == 1
    (row,) = other.action(dict(op="work_list", key="p"))
    assert row["requests"] == {"reserved": 1, "receipts": 1, "uncertain": 0}


def test_exclusive_access_across_processes_and_release_on_exit(tmp_path):
    helper = """from pathlib import Path
import sys
sys.path.insert(0,sys.argv[1])
from nivri.work_records import reserve
handle=reserve(Path(sys.argv[2]))
print("busy" if handle is None else "claimed")
"""

    def acquire_in_child():
        return subprocess.check_output(
            [
                sys.executable,
                "-I",
                "-B",
                "-c",
                helper,
                str(Path(__file__).resolve().parents[1]),
                str(tmp_path),
            ],
            text=True,
            timeout=15,
        ).strip()

    with closing(work_records.reserve(tmp_path)):
        assert acquire_in_child() == "busy"
    assert acquire_in_child() == "claimed"
    with closing(work_records.reserve(tmp_path)) as current:
        assert current is not None
