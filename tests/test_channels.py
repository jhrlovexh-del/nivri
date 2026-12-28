"""Only local drafts and synthetic events. No handler, account, app or inbox is opened."""

from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture
from test_profiles import binding, profile

from nivri.connect import agent
from nivri.handoff import live, rows
from nivri.owner import OwnerChanges
from nivri.store import database, export_file, restore_file
from scripts.orca_handoff import relay

TARGET = {"muse": "sample" + "@muse.ai", "grok": "demo-bot"}


def start(s, d, mode, **kw):
    p = confirm(s, profile())
    confirm(s, binding(s, p, mode, recipient=TARGET[mode]))
    change = dict(draft(d), role=p["role"], message="Check a+b & x=#5? 中文", **kw)
    gate = OwnerChanges()
    view = gate.action(s, "personal", dict(op="owner_preview", change=change))
    job = gate.action(s, "personal", dict(op="owner_confirm", permit=view["permit"], change=change))[
        "id"
    ]
    return p, job, view["view"]["message"]


def run(s, cmd):
    return OwnerChanges().action(s, "personal", cmd)


def event(packet, phase, **kw):
    return dict(
        op="channel_record",
        job=packet["job"],
        reference=packet["reference"],
        recipient=packet["recipient"],
        checked=True,
        phase=phase,
        proof="synthetic-" + phase,
        **kw,
    )


@pytest.mark.parametrize("mode", ["muse", "grok"])
def test_owner_draft_is_not_execution_and_manual_receipt_needs_review(tmp_path, mode):
    db, d = fixture(tmp_path)
    with database(db) as s:
        p, job, preview = start(s, d, mode)
        req = dict(op="channel_draft", job=job)
        assert not agent(s, 3, dict(op="handoff_list"))
        for cmd in [req, dict(op="handoff_claim", job=job)]:
            with pytest.raises(ValueError):
                agent(s, 3, cmd)
        with pytest.raises(ValueError):
            OwnerChanges().action(s, "demo", req)
        packet = run(s, req)
        assert "uri" not in packet and packet["message"] == preview
        packet = run(s, dict(op="channel_open", job=job, reference=packet["reference"], checked=True))
        link = urlsplit(packet["uri"])
        query = parse_qs(link.query)
        if mode == "muse":
            assert link.scheme == "mailto" and link.path == TARGET[mode]
            assert set(query) == {"body", "subject"}
        else:
            assert link.scheme == "grokbot" and link.netloc == "app" and link.path == "/v1/prompt"
            assert query["id"] == [TARGET[mode]] and set(query) == {"text", "id"}
        assert query.get("text", query.get("body")) == [preview]
        assert packet["reference"] in preview and "a+b & x=#5?" in preview
        assert packet["recipient"] == TARGET[mode]
        assert live(s, job)["status"] == "ready" and live(s, job)["channel"]["phase"] == "draft"
        assert live(s, job)["channel"]["message"] == preview
        assert not list(s.get("handoff_claim")) and not list(s.get("handoff_sent"))
        with pytest.raises(ValueError):
            run(s, req)
        done = event(packet, "done", text="  Original\ntext.  ")
        ack = event(packet, "ack")
        for invalid in (
            done,
            event(packet, "running"),
            dict(ack, checked=False),
            dict(ack, recipient="other"),
            dict(ack, reference="other"),
            dict(ack, proof="200"),
            dict(ack, text="extra"),
        ):
            with pytest.raises(ValueError):
                run(s, invalid)
        receipt = run(s, ack)
        assert run(s, ack) == dict(id=receipt["id"], duplicate=True)
        assert live(s, job)["status"] == "claimed" and not live(s, job)["reply"]
        with pytest.raises(ValueError):
            run(s, done)
        with pytest.raises(ValueError):
            run(s, dict(ack, proof="conflict"))
    with database(db) as s:
        run(s, event(packet, "running"))
        assert not live(s, job)["reply"]
        run(s, done)
        row = live(s, job)
        assert row["reply"]["text"] == done["text"] and row["status"] == "submitted"
        assert row["channel"]["phase"] == "done" and not row["matched"]
        assert run(s, done)["duplicate"]
        with pytest.raises(ValueError):
            run(s, dict(done, text="changed"))
        with pytest.raises(ValueError):
            run(s, dict(op="handoff_accept", job=job))
        with pytest.raises(ValueError):
            confirm(s, dict(op="handoff_review", job=job, reviewer=3))
        review = confirm(s, dict(op="handoff_review", job=job, reviewer=2))["id"]
        complete(s, review, n=2, result="pass", counterexample="different input")
        run(s, dict(op="handoff_accept", job=review))
        assert live(s, review)["status"] == "accepted"
        assert not next(row for row in rows(s) if row["id"] == job)["matched"]
        with pytest.raises(ValueError):
            live(s, job)


@pytest.mark.parametrize("cut", ["stop", "rebind", "timeout", "restore"])
def test_late_events_do_not_resume_or_refetch(tmp_path, cut):
    db, d = fixture(tmp_path)
    with database(db) as s:
        p, job, _ = start(s, d, "grok")
        req = dict(op="channel_draft", job=job)
        packet = run(s, req)
        run(s, event(packet, "ack"))
        run(s, event(packet, "running"))
        if cut == "stop":
            run(s, dict(op="handoff_stop", job=job))
        if cut == "rebind":
            confirm(s, binding(s, p, "off"))
        if cut == "restore":
            export_file(s, tmp_path / "archive")
        now = s.now + timedelta(minutes=31 if cut == "timeout" else 1)
    with database(None if cut == "restore" else db, now=now) as s:
        if cut == "restore":
            restore_file(s, tmp_path / "archive")
        for cmd in (event(packet, "done", text="late"), req):
            with pytest.raises(ValueError):
                run(s, cmd)
        assert not live(s, job)["reply"]
        assert "message" not in live(s, job)["channel"]


def test_other_relay_cannot_even_lookup_same_target(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, "grok")
    with pytest.raises(ValueError):
        relay(db, 3, job, TARGET["grok"], call=lambda *a: pytest.fail("no contact"))


def test_event_identity_is_single_use_even_across_jobs(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, "muse")
        one = run(s, dict(op="channel_draft", job=job))
        run(s, event(one, "ack"))
        run(s, event(one, "failed", text="Could not open artifact"))
        assert live(s, job)["status"] == "failed"
        other = confirm(s, dict(draft(d), role=3))["id"]
        two = run(s, dict(op="channel_draft", job=other))
        assert one["reference"] != two["reference"]
        with pytest.raises(ValueError):
            run(s, event(two, "ack"))
        assert live(s, other)["status"] == "ready"


def test_no_recipient_override_or_silent_truncation(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        p = confirm(s, profile())
        for mode, bad in [
            ("muse", "user@example.invalid"),
            ("muse", TARGET["muse"] + "?bcc=x"),
            ("grok", "target&text=bad"),
            ("grok", ""),
        ]:
            with pytest.raises(ValueError):
                confirm(s, binding(s, p, mode, recipient=bad))
        confirm(s, binding(s, p, "grok", recipient=TARGET["grok"]))
        with pytest.raises(ValueError):
            confirm(s, dict(draft(d), role=3, message="x" * 1000))
        assert not list(s.get("handoff"))


@pytest.mark.parametrize("stop", [False, True])
def test_launch_revalidates_original_before_single_access(tmp_path, stop):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, "grok")
        packet = run(s, dict(op="channel_draft", job=job))
        op = dict(op="channel_open", job=job, reference=packet["reference"], checked=True)
        with pytest.raises(ValueError):
            run(s, dict(op, reference="different"))
        if stop:
            run(s, dict(op="handoff_stop", job=job))
        else:
            link = run(s, op)
            assert "uri" not in packet and link["uri"].startswith("grokbot://")
            assert live(s, job)["status"] == "ready"
        with pytest.raises(ValueError):
            run(s, op)
        assert not list(s.get("handoff_reply"))


@pytest.mark.parametrize(
    "invalid",
    ["HTTP/1.1 200 OK", "https://example.invalid/draft", "grokbot://app/v1/prompt?id=demo-bot"],
)
def test_status_or_draft_is_not_a_receipt(tmp_path, invalid):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, "grok")
        packet = run(s, dict(op="channel_draft", job=job))
        with pytest.raises(ValueError):
            run(s, dict(event(packet, "ack"), proof=invalid))
        assert live(s, job)["status"] == "ready"


@pytest.mark.parametrize("mode", ["muse", "grok"])
def test_delayed_duplicate_never_changes_progress_or_unblocks_a_stopped_job(tmp_path, mode):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, mode)
        packet = run(s, dict(op="channel_draft", job=job))
        ack = event(packet, "ack")
        first = run(s, ack)
        running = run(s, event(packet, "running"))
    with database(db) as s:
        assert run(s, ack) == dict(id=first["id"], duplicate=True)
        assert live(s, job)["channel"]["phase"] == "running"
        with pytest.raises(ValueError):
            run(s, dict(ack, proof="different-id"))
        run(s, event(packet, "done", text="exact\nreply"))
        assert run(s, event(packet, "running")) == dict(id=running["id"], duplicate=True)
        assert len(live(s, job)["channel"]["events"]) == 4
        assert live(s, job)["reply"]["text"] == "exact\nreply"
        run(s, dict(op="handoff_stop", job=job))
        with pytest.raises(ValueError):
            run(s, ack)


@pytest.mark.parametrize(
    "proof",
    [
        "ＨＴＴＰ ２００",
        "ＨＴＴＰ／２ ４０４ Not Found",
        "２００ ＡＣＣＥＰＴＥＤ",
        "https：／／example.org",
        "ｍａｉｌｔｏ：a",
    ],
)
def test_status_or_link_is_not_a_locator_even_in_compatibility_forms(tmp_path, proof):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, "muse")
        packet = run(s, dict(op="channel_draft", job=job))
        with pytest.raises(ValueError):
            run(s, dict(event(packet, "ack"), proof=proof))
        assert live(s, job)["channel"]["phase"] == "draft"
        run(s, dict(event(packet, "ack"), proof="case-２００-Log"))
        assert live(s, job)["channel"]["events"][-1]["proof"] == "case-２００-Log"
        with pytest.raises(ValueError):
            run(s, dict(event(packet, "running"), proof="case-200-Log"))
        run(s, dict(event(packet, "running"), proof="case-200-log"))


@pytest.mark.parametrize(
    "proof",
    [
        "302 Found",
        "HTTP200",
        "HTTP204 No Content",
        "418 I'm a teapot",
        " 400 ",
        "Status=409 Conflict",
        "//example.org/item",
        "www.example.invalid/p",
        "sample.invalid/report",
    ],
)
def test_common_response_phrases_and_links_are_not_receipt_numbers(tmp_path, proof):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, job, _ = start(s, d, "grok")
        packet = run(s, dict(op="channel_draft", job=job))
        ack = event(packet, "ack")
        with pytest.raises(ValueError):
            run(s, dict(ack, proof=proof))
        run(s, dict(ack, proof="http347-batch"))
        run(s, dict(event(packet, "running"), proof="302 February export"))
