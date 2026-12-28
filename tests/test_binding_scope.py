"""Two workbenches share one ledger. An open preview is not a lock."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_continuity import lesson
from test_dispatch import draft
from test_handoff import confirm
from test_model import fixture
from test_profiles import apply, binding, prepare, profile

from nivri.connect import agent
from nivri.engine import Runtime
from nivri.handoff import live
from nivri.owner import OwnerChanges
from nivri.service import execute
from nivri.store import database, encode


def test_existing_member_cannot_read_unselected_history_after_opt_in(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        person = dict(role=1, id=s.last("member", "1")["id"])
        lesson(s)
        assert "83 ms" in encode(agent(s, 1, dict(op="context")))
        confirm(s, binding(s, person))
        for op in ("context", "history", "recall"):
            with pytest.raises(ValueError):
                agent(s, 1, dict(op=op, key="cycle", project="demo"))
        job = confirm(s, draft(d))["id"]
        package = agent(s, 1, dict(op="handoff_claim", job=job))
        assert "83 ms" not in package["message"]
        confirm(s, binding(s, person, "off"))
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="context"))
        assert execute(s, dict(op="context", role=1))["active"]
        assert agent(s, 2, dict(op="context"))["member"]["number"] == 2


def test_picker_scope_after_switch_and_unbind(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        person = dict(role=1, id=s.last("member", "1")["id"])
        fact = lesson(s)
        other = execute(
            s, dict(op="project", role=1, key="unrelated", title="New", goal="New", version="v1")
        )
        confirm(s, binding(s, person))
    picker = dict(op="model_options", key="demo", role=1, expected=d["expected"])
    rt = Runtime(None)
    assert rt.action(db, "personal", picker)["choices"][0]["id"] == fact
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(picker, key="unrelated", expected=other["id"]))
    with database(db) as s:
        confirm(s, binding(s, person, "off"))
    with pytest.raises(ValueError):
        rt.action(db, "personal", picker)


def test_replacement_rechecks_claim_but_emergency_stop_still_works(tmp_path):
    db, d = fixture(tmp_path)
    gate = OwnerChanges()
    with database(db) as s:
        person = confirm(s, profile())
        confirm(s, binding(s, person))
        job = confirm(s, dict(draft(d), role=3, message="do not echo this"))["id"]
        target = binding(s, person, "orca", recipient="synthetic")
        off = binding(s, person, "off")
        stop = prepare(gate, s, off)
        view = prepare(gate, s, target)
        assert "do not echo this" not in encode(view)
    with database(db) as s:
        agent(s, 3, dict(op="handoff_claim", job=job))
    with database(db) as s:
        with pytest.raises(ValueError):
            apply(gate, s, target, view)
        latest = prepare(gate, s, target)
        assert latest["view"]["affected"] == [dict(id=job, status="claimed")]
        assert "do not echo this" not in encode(latest)
        apply(gate, s, off, stop)
        assert live(s, job)["status"] == "stale"
        with pytest.raises(ValueError):
            apply(gate, s, target, latest)


def test_two_confirmations_cannot_overwrite_one_another(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        p = confirm(s, profile())
        opts = [binding(s, p), binding(s, p, "orca", recipient="one")]
    race = threading.Barrier(2)

    def confirm_once(change):
        gate = OwnerChanges()
        with database(db) as s:
            view = prepare(gate, s, change)
        race.wait(8)
        with database(db) as s:
            try:
                return apply(gate, s, change, view)["id"]
            except ValueError:
                return None

    with ThreadPoolExecutor(2) as pool:
        winners = list(filter(None, pool.map(confirm_once, opts)))
    with database(db) as s:
        assert len(winners) == 1 and [x["id"] for x in s.get("binding")] == winners


@pytest.mark.parametrize("stop_first", [True, False])
def test_both_serializations_of_claim_and_unbind(tmp_path, stop_first):
    db, d = fixture(tmp_path)
    gate = OwnerChanges()
    with database(db) as s:
        person = confirm(s, profile())
        confirm(s, binding(s, person))
        job = confirm(s, dict(draft(d), role=3))["id"]
        off = binding(s, person, "off")
        stop = prepare(gate, s, off)
    acquired = threading.Event()
    contender = threading.Event()

    def run(stopping):
        if stopping != stop_first:
            assert acquired.wait(6)
            contender.set()
        with database(db) as s:
            if stopping == stop_first:
                acquired.set()
                assert contender.wait(6)
            if stopping:
                return apply(gate, s, off, stop)
            try:
                return agent(s, 3, dict(op="handoff_claim", job=job))
            except ValueError:
                return None

    with ThreadPoolExecutor(2) as pool:
        packet, stopped = pool.map(run, [False, True])
    assert stopped["id"] and bool(packet) == (not stop_first)
    with database(db) as s:
        confirm(s, binding(s, person))
        assert live(s, job)["status"] == "stale"
        assert len(list(s.get("handoff_claim"))) == int(not stop_first)
        if packet:
            with pytest.raises(ValueError):
                agent(
                    s,
                    3,
                    dict(
                        op="handoff_reply", job=job, claim=packet["claim"], text="late", result="done"
                    ),
                )
