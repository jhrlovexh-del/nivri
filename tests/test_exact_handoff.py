"""A known message must reach the draft unchanged. All targets are synthetic."""

from hashlib import sha256
from urllib.parse import parse_qs, urlsplit

import pytest
from test_channels import TARGET, run
from test_dispatch import draft
from test_handoff import confirm
from test_model import fixture
from test_profiles import binding, profile

from nivri.handoff import _message, live
from nivri.owner import OwnerChanges
from nivri.store import database, export_file, restore_file

TEXT = "Task-59184 核对 C++ 的 x + y & z #1 = 3%？"


def request(s, d, mode, message=TEXT):
    p = confirm(s, profile())
    confirm(s, binding(s, p, mode, recipient=TARGET.get(mode, "example-id")))
    return dict(
        draft(d), role=p["role"], message=message, wire_sha256=sha256(message.encode()).hexdigest()
    )


@pytest.mark.parametrize("mode", ["orca", "grok", "muse"])
def test_one_pinned_body_survives_preview_and_reopen(tmp_path, mode):
    db, d = fixture(tmp_path)
    text = TEXT + ("\n第二行  保留空格。" if mode != "grok" else "")
    with database(db) as s:
        change = request(s, d, mode, text)
        gate = OwnerChanges()
        packet = gate.action(s, "personal", dict(op="owner_preview", change=change))
        assert packet["view"]["message"] == text
        assert not list(s.get("handoff"))
        gate.action(s, "personal", dict(op="owner_cancel", permit=packet["permit"]))
        job = confirm(s, change)["id"]
    with database(db) as s:
        row = live(s, job)
        assert row["wire_sha256"] == change["wire_sha256"]
        assert _message(s, s.by_id("note", row["note"]), row) == text
        if mode != "orca":
            original = run(s, dict(op="channel_draft", job=job))
            assert original["reference"] == "Task-59184" and original["message"] == text
            link = run(
                s, dict(op="channel_open", job=job, checked=True, reference=original["reference"])
            )
            query = parse_qs(urlsplit(link["uri"]).query, strict_parsing=True)
            assert query["body" if mode == "muse" else "text"] == [text]
            with pytest.raises(ValueError):
                run(s, dict(op="channel_open", job=job, checked=True, reference=original["reference"]))
        assert not list(s.get("handoff_sent")) and not list(s.get("handoff_reply"))


@pytest.mark.parametrize(
    "edit",
    [
        {"message": TEXT + " "},
        {"message": TEXT.replace("+ ", "+  ", 1)},
        {"memory_ids": [3]},
        {"lesson": 1},
        {"json_object": True},
        {"wire_sha256": True},
        {"wire_sha256": "0" * 64},
    ],
)
def test_wrong_digest_or_hidden_context_is_rejected_even_before_save(tmp_path, edit):
    db, d = fixture(tmp_path)
    with database(db) as s:
        req = request(s, d, "muse")
        writes = s.conn.total_changes
        with pytest.raises(ValueError):
            confirm(s, req | edit)
        assert s.conn.total_changes == writes


@pytest.mark.parametrize(
    "bad",
    [
        "No label",
        "prefix words text",
        "ABCDEF123\ttext",
        "Quick-123 hi\r\nsecond",
        "\u200bTask-59184 body",
        "ABC12345  ",
        "Task-59184 \x00body",
    ],
)
def test_no_implicit_cleaning_or_reference_guessing(tmp_path, bad):
    db, d = fixture(tmp_path)
    with database(db) as s, pytest.raises(ValueError):
        confirm(s, request(s, d, "grok", bad))


def test_stop_and_restore_do_not_reset_message_identity(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        req = request(s, d, "grok")
        job = confirm(s, req)["id"]
        note = live(s, job)["note"]
        run(s, dict(op="handoff_stop", job=job))
        with pytest.raises(ValueError):
            confirm(
                s, dict(op="handoff", key=d["key"], expected=d["expected"], note=note, memory_ids=[])
            )
        export_file(s, tmp_path / "log")
    with database() as s:
        restore_file(s, tmp_path / "log")
        with pytest.raises(ValueError, match="尚未绑定"):
            confirm(s, dict(req, message=TEXT + " more"))
        role = req["role"]
        person = dict(role=role, id=s.last("member", str(role))["id"])
        confirm(s, binding(s, person, "grok", recipient="different-actor"))
        changed = TEXT.split(" ")[0] + " different content"
        with pytest.raises(ValueError, match="编号"):
            confirm(s, dict(req, message=changed, wire_sha256=sha256(changed.encode()).hexdigest()))
        alternate = changed.replace("Task", "TASK")
        with pytest.raises(ValueError, match="编号"):
            confirm(s, dict(req, message=alternate, wire_sha256=sha256(alternate.encode()).hexdigest()))
        with pytest.raises(ValueError):
            confirm(s, dict(draft(d), role=req["role"], message=changed))


def test_racing_previews_must_not_claim_the_same_reference_elsewhere(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        change = request(s, d, "muse")
        gate = OwnerChanges()
        permit = gate.action(s, "personal", dict(op="owner_preview", change=change))["permit"]
        text = TEXT.replace("Task", "TASK") + " B"
        confirm(s, dict(change, message=text, wire_sha256=sha256(text.encode()).hexdigest()))
        before = s.conn.total_changes
        with pytest.raises(ValueError, match="编号"):
            gate.action(s, "personal", dict(op="owner_confirm", change=change, permit=permit))
        assert s.conn.total_changes == before


def test_longest_single_line_and_no_extra_prefix(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        prefix = "Task-1234 "
        text = prefix + "x" * (998 - len(prefix)) + "🛠"
        good = request(s, d, "grok", text)
        longer = text + "x"
        with pytest.raises(ValueError):
            confirm(s, dict(good, message=longer, wire_sha256=sha256(longer.encode()).hexdigest()))
        assert confirm(s, good)["id"]


def test_pin_cannot_claim_a_previous_ordinary_message(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        req = request(s, d, "orca")
        ordinary = dict(req, message=TEXT.replace("Task", "Ｔａｓｋ") + " earlier")
        del ordinary["wire_sha256"]
        job = confirm(s, ordinary)["id"]
        run(s, dict(op="handoff_stop", job=job))
        before = s.conn.total_changes
        with pytest.raises(ValueError, match="编号"):
            confirm(s, req)
        assert before == s.conn.total_changes


def test_no_full_history_scan_for_unrelated_ordinary_request(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        req = request(s, d, "grok")
        del req["wire_sha256"]
        from nivri import wire

        class NoHistory:
            def get(self, kind):
                raise AssertionError(kind)

        wire.prepare(NoHistory(), req, {"message": "怎样检查这段代码？"}, {})
