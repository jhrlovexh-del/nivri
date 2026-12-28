"""A private conversation has a different identity from an app deep link."""

from hashlib import sha256

import pytest
from test_channels import event, run
from test_dispatch import draft
from test_handoff import confirm
from test_model import fixture
from test_profiles import binding, profile

from nivri.channels import draft_uri, target
from nivri.connect import agent
from nivri.handoff import live
from nivri.store import database, export_file, restore_file

CHAT = sha256(b"00000000-1111-4222-8333-444444444444").hexdigest()


def test_chat_fingerprint_never_turns_into_an_app_link(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        p = confirm(s, profile())
        confirm(s, binding(s, p, "grok_chat", recipient=CHAT))
        msg = "Trial-123456 review public document"
        j = confirm(
            s, dict(draft(d), role=p["role"], message=msg, wire_sha256=sha256(msg.encode()).hexdigest())
        )["id"]
        assert not agent(s, p["role"], dict(op="handoff_list"))
        start = dict(op="channel_draft", job=j)
        before = s.conn.total_changes
        for bad in (
            start,
            dict(start, conversation="a" * 64),
            dict(start, conversation=CHAT, unexpected=True),
        ):
            with pytest.raises(ValueError):
                run(s, bad)
        assert s.conn.total_changes == before
        req = dict(start, conversation=CHAT)
        packet = run(s, req)
        assert packet["message"] == msg and "uri" not in packet
        with pytest.raises(ValueError):
            run(s, req)
        with pytest.raises(ValueError):
            run(s, dict(op="channel_open", job=j, reference=packet["reference"], checked=True))
        assert not list(s.get("channel_open"))
        assert not list(s.get("handoff_sent"))
        with pytest.raises(ValueError):
            run(s, dict(event(packet, "ack"), recipient="0" * 64))
        for step in ("ack", "running", "done"):
            run(
                s,
                event(
                    packet, step, **({"text": "manually recorded response"} if step == "done" else {})
                ),
            )
        assert not live(s, j)["matched"]
        export_file(s, tmp_path / "backup")
    assert "00000000-1111-4222-8333-444444444444" not in (tmp_path / "backup").read_text("utf8")
    with database() as s:
        restore_file(s, tmp_path / "backup")
        with pytest.raises(ValueError):
            run(s, req)


def test_display_name_or_conversation_must_not_be_opened_as_a_bot():
    for value in ["x", "demo-bot", "00000000-1111-4222-8333-444444444444", "g" * 64]:
        with pytest.raises(ValueError):
            target("grok_chat", value)
    with pytest.raises(ValueError):
        draft_uri("grok_chat", CHAT, "Trial-123456", "unpublished")


def test_copied_conversation_cannot_later_be_opened_as_a_bot(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        p = confirm(s, profile())
        confirm(s, binding(s, p, "grok_chat", recipient=CHAT))
        for unsafe in ["00000000-1111-4222-8333-444444444444", CHAT]:
            with pytest.raises(ValueError, match="对话"):
                confirm(s, binding(s, p, "grok", recipient=unsafe))
        confirm(s, binding(s, p, "grok", recipient="demo-bot"))
