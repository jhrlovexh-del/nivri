"""A check cannot create a receipt. A lost response must be verifiable without another write."""

import json
from datetime import timedelta

import pytest
from test_channels import event, fixture, run, start

from nivri import channels
from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.store import database


def check(s, cmd):
    writes = s.conn.total_changes
    try:
        return run(s, dict(cmd, op="channel_check"))
    finally:
        assert s.conn.total_changes == writes


@pytest.mark.parametrize("mode", ["grok", "muse"])
def test_same_guard_different_phase_and_actual_commit(tmp_path, mode):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, mode)
        packet = run(s, dict(op="channel_draft", job=job))
        ack = event(packet, "ack")
        assert check(s, ack) == {"state": "available"}
        with pytest.raises(ValueError, match="按原任务顺序"):
            check(s, dict(ack, phase="running"))
        assert not list(s.get("channel_open")) and not list(s.get("handoff_sent"))
    with pytest.raises(RuntimeError, match="rollback"):
        with database(db) as s:
            run(s, ack)
            raise RuntimeError("rollback")
    with database(db) as s:
        assert check(s, ack) == {"state": "available"}
        key = run(s, ack)["id"]
    with database(db) as s:
        assert check(s, ack) == {"state": "recorded", "id": key}
        later = event(packet, "running")
        assert check(s, later) == {"state": "available"}
        run(s, later)
        assert check(s, ack)["id"] == key
        for altered in [
            dict(ack, checked=False),
            dict(ack, recipient="wrong"),
            dict(ack, reference="wrong"),
            dict(ack, proof="another"),
            dict(ack, text="not part of ack"),
        ]:
            with pytest.raises(ValueError):
                check(s, altered)
        with pytest.raises(ValueError):
            agent(s, 3, dict(ack, op="channel_check"))
        with pytest.raises(ValueError):
            OwnerChanges().action(s, "demo", dict(ack, op="channel_check"))
        run(s, dict(op="handoff_stop", job=job))
        with pytest.raises(ValueError):
            check(s, ack)


def test_available_never_reserves_or_extends_a_window(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, "grok")
        packet = run(s, dict(op="channel_draft", job=job))
        ack = event(packet, "ack")
        assert check(s, ack)["state"] == "available"
        s.now += timedelta(days=1)
        for f in (run, check):
            with pytest.raises(ValueError):
                f(s, ack)


@pytest.mark.parametrize("bad", ["text", "proof", "copy", "missing"])
def test_stored_digest_alone_cannot_prove_the_payload(tmp_path, bad):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, "muse")
        packet = run(s, dict(op="channel_draft", job=job))
        run(s, event(packet, "ack"))
        run(s, event(packet, "running"))
        item = event(packet, "done", text="synthetic result")
        rid = run(s, item)["id"]
    with database(db) as s:
        if bad == "copy":
            s.put(
                "channel_event",
                str(job),
                mode="muse",
                phase="done",
                proof=item["proof"],
                fingerprint=channels.digest(item),
            )
        else:
            key = rid if bad == "proof" else s.last("handoff_reply", str(job))["id"]
            if bad == "missing":
                s.conn.execute("delete from entries where id=?", (key,))
            else:
                payload = json.loads(
                    s.conn.execute("select payload from entries where id=?", (key,)).fetchone()[0]
                )
                payload[bad] = "changed"
                s.conn.execute("update entries set payload=? where id=?", (json.dumps(payload), key))
        for f in (run, check):
            with pytest.raises(ValueError, match="原件"):
                f(s, item)


def test_counterexample_search_handles_reordered_states_and_rejects_unstable_inputs():
    from scripts.check_recording import contrast, shortest_origins

    edges = {"later": ("done",), "draft": ("later", "early"), "early": ("later", "draft")}
    assert shortest_origins(edges) == [(), ("early",), ("later",)]
    with pytest.raises(ValueError, match="不可达"):
        shortest_origins(dict(edges, disconnected=("later",)))
    a = dict(
        prefix=[],
        passed=True,
        aborted=False,
        guard_trace=[1, 2],
        input={"a": 1, "b": 2},
        committed=True,
    )
    b = dict(a, input={"a": 2, "b": 3}, committed=False)
    c = dict(b, input={"a": 2, "b": 2})
    assert contrast([a, b, c]) == dict(first=0, second=2, fields=["a"])
    assert (
        contrast([a, dict(c, aborted=True), dict(c, guard_trace=[1]), dict(c, prefix=["later"])])
        is None
    )
    with pytest.raises(ValueError, match="不稳定"):
        contrast([a, dict(a, committed=False)])


def test_actual_recording_control_matrix_uses_independent_readback(tmp_path):
    from scripts.check_recording import investigate

    report = investigate(tmp_path)
    rows = report["cases"]
    assert len(rows) == 24
    assert sum(r["committed"] for r in rows) == 6
    assert sum(r["aborted"] for r in rows) == 6
    assert all("input" not in r for r in rows)
    assert all(
        r["readback"] == "available" and r["entered_write"] and not r["committed"]
        for r in rows
        if r["aborted"]
    )
    assert all(r["readback"] == "refused" and not r["passed"] for r in rows if not r["valid_label"])
    a, b = (rows[report["witness"][k]] for k in ("first", "second"))
    assert a["guard_trace"] == b["guard_trace"] and a["committed"] != b["committed"]
    assert report["witness"]["fields"] == ["phase"]
    assert all(r["committed"] == (r["readback"] == "recorded") for r in rows)


def test_old_collision_on_a_different_job_disables_positive_confirmation(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, "grok")
        packet = run(s, dict(op="channel_draft", job=job))
        ack = event(packet, "ack")
        saved = run(s, ack)
        # Another provider may legitimately have issued the same identifier.
        s.put("channel_event", "900", mode="muse", phase="ack", proof=ack["proof"])
        assert check(s, ack) == dict(state="recorded", id=saved["id"])
        s.put("channel_event", "901", mode="grok", phase="ack", proof=ack["proof"].replace("a", "ａ"))
        with pytest.raises(ValueError, match="原件"):
            check(s, ack)
        with pytest.raises(ValueError, match="原件"):
            run(s, ack)
