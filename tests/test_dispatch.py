"""A draft is not a task until the owner confirms the exact envelope."""

import pytest
from test_continuity import setting
from test_handoff import confirm
from test_model import fixture

from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.service import execute
from nivri.store import database


def draft(d, **kwargs):
    return dict(
        op="handoff_draft",
        key="demo",
        expected=d["expected"],
        role=1,
        message="Verify each sample.",
        memory_ids=[],
        **kwargs,
    )


def test_draft_atomic_cancel_and_replay(tmp_path):
    db, d = fixture(tmp_path)
    gate = OwnerChanges()
    with database(db) as s:
        req = draft(d)

        def action(op, **kw):
            return gate.action(s, "personal", dict(op=op, **kw))

        before = s.conn.total_changes
        first = action("owner_preview", change=req)
        assert first["view"]["message"] == req["message"]
        assert action("owner_cancel", permit=first["permit"])["cancelled"]
        with pytest.raises(ValueError):
            action("owner_confirm", change=req, permit=first["permit"])
        a = action("owner_preview", change=req)
        b = action("owner_preview", change=req)
        assert s.conn.total_changes == before
        assert not agent(s, 1, dict(op="handoff_list"))
        signed = dict(permit=a["permit"], change=req)
        job = action("owner_confirm", **signed)["id"]
        for permit in [a["permit"], b["permit"]]:
            with pytest.raises(ValueError):
                action("owner_confirm", permit=permit, change=req)
        assert len(list(s.get("handoff"))) == 1
        assert len([n for n in s.get("note") if n["note_type"] == "request"]) == 1
        assert agent(s, 1, dict(op="handoff_claim", job=job))["message"] == req["message"]


def test_draft_rejects_edits_and_invalid_authority(tmp_path):
    db, d = fixture(tmp_path)
    budget = setting(db, d, 41)
    gate = OwnerChanges()
    req = dict(draft(d), memory_ids=[budget])
    with database(db) as s:
        a = gate.action(s, "demo", dict(op="owner_preview", change=req))
        assert "41 分钟" in a["view"]["message"]
        with pytest.raises(ValueError):
            gate.action(
                s, "demo", dict(op="owner_confirm", change=dict(req, role=2), permit=a["permit"])
            )
        for extra in [
            dict(role=True),
            dict(expected=1),
            dict(lesson=-1),
            dict(message=" "),
            dict(send=True),
            dict(memory_ids=[budget, budget]),
        ]:
            with pytest.raises(ValueError):
                confirm(s, dict(req, **extra))
        with pytest.raises(ValueError):
            execute(s, req)
        assert not list(s.get("handoff"))
        assert not any(n["note_type"] == "request" for n in s.get("note"))
    setting(db, d, 32, budget)
    with database(db) as s:
        with pytest.raises(ValueError):
            confirm(s, req)
        assert not list(s.get("handoff"))
