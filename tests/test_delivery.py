"""The mailbox bytes, JSON syntax, requested types and review are separate checks."""

import pytest
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture
from test_orca_handoff import TERMINAL, LateMail, Mail

from nivri import handoff, output
from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.store import database, digest
from scripts import orca_handoff
from scripts.orca_handoff import relay, resume

SPEC = "ok:bool, count:int?, why:text"
ANSWER = '{"ok":false,"count":null,"why":"缺项"}'


@pytest.mark.parametrize("raw", ['\n{"a":1}', '{"a":1}\r\n', '\u00a0{"a":1}'])
def test_original_envelope_is_not_trimmed_into_a_pass(tmp_path, raw):
    db, d = fixture(tmp_path)
    with database(db) as s:
        job = confirm(s, draft(d, json_object=True))["id"]
        complete(s, job, text=raw)
        row = handoff.live(s, job)
        assert row["status"] == "format_error"
        assert row["reply"]["text"] == raw


def test_approved_delivery_is_exact_and_legacy_prompts_keep_their_hash(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        gate = OwnerChanges()
        req = draft(d, json_object=True, json_fields=SPEC)
        view = gate.action(s, "personal", dict(op="owner_preview", change=req))
        assert SPEC in view["view"]["message"] and "--body-file -" in view["view"]["message"]
        with pytest.raises(ValueError):
            gate.action(
                s,
                "personal",
                dict(
                    op="owner_confirm", permit=view["permit"], change=dict(req, json_fields="ok:bool")
                ),
            )
        key = confirm(s, req)["id"]
        packet = agent(s, 1, dict(op="handoff_claim", job=key))
        assert packet["message"] == view["view"]["message"]
        old = handoff._message(s, req, dict(json_object=True, memory_ids=[]))
        assert old == req["message"] + "\n\n答复格式\n" + output.INSTRUCTION


@pytest.mark.parametrize(
    "spec",
    [
        "",
        "n",
        "n:int,n:bool",
        "n:obj",
        "n:text??",
        "a:int\nb:int",
        "n:bool,",
        1,
        ["n:int"],
        "x" * 33 + ":int",
        ",".join(f"x{i}:int" for i in range(13)),
    ],
)
def test_fields_must_be_a_bounded_opt_in(tmp_path, spec):
    db, d = fixture(tmp_path)
    with database(db) as s:
        with pytest.raises(ValueError):
            confirm(s, draft(d, json_object=True, json_fields=spec))
        with pytest.raises(ValueError):
            confirm(s, draft(d, json_fields=SPEC))


@pytest.mark.parametrize(
    ("raw", "part"),
    [
        ('{"ok":true,"why":"理由"}', "count"),
        ('{"ok":0,"count":0,"why":"理由"}', "ok"),
        ('{"ok":true,"count":false,"why":"理由"}', "count"),
        ('{"ok":true,"count":2.0,"why":"理由"}', "count"),
        ('{"ok":true,"count":"2","why":"理由"}', "count"),
        ('{"ok":true,"count":2,"why":"  "}', "why"),
        ('{"ok":true,"count":2,"why":null}', "why"),
        ('{"ok":true,"count":2,"why":"理由","extra":1}', "多出"),
    ],
)
def test_parsing_alone_never_satisfies_a_field_contract(tmp_path, raw, part):
    db, d = fixture(tmp_path)
    with database(db) as s:
        job = confirm(s, draft(d, json_object=True, json_fields=SPEC))["id"]
        complete(s, job, text=raw)
        row = handoff.live(s, job)
        assert row["status"] == "format_error" and row["reply"]["text"] == raw
        assert row["format_check"]["syntax"] and not row["format_check"]["fields"]
        assert part in row["format_error"]
        with pytest.raises(ValueError):
            confirm(s, dict(op="handoff_review", job=job, reviewer=2))


@pytest.mark.parametrize(
    ("late", "raw", "assistant", "expected"),
    [
        (False, ANSWER, ANSWER, "same"),
        (True, ANSWER, None, "unavailable"),
        (True, ANSWER.replace('"', ""), ANSWER, "different"),
        (False, ANSWER + "\n", "已回复", "different"),
    ],
)
def test_transport_evidence_never_replaces_the_body(
    tmp_path, monkeypatch, late, raw, assistant, expected
):
    db, d = fixture(tmp_path)
    monkeypatch.setenv("ORCA_TERMINAL_HANDLE", TERMINAL)
    with database(db) as s:
        job = confirm(s, draft(d, json_object=True, json_fields=SPEC))["id"]
    mail = LateMail() if late else Mail()

    def call(*args, body=None):
        result = mail(*args, body=body)
        if args[:2] == ("agent", "read") and assistant:
            result["entries"].append(dict(role="assistant", text=assistant))
        for msg in result.get("messages", []):
            if msg.get("body"):
                msg["body"] = raw
        return result

    fp = relay(db, 1, job, "one", call=call)["confirm"]
    if late:
        with pytest.raises(TimeoutError):
            relay(db, 1, job, "one", fp, call=call, attempts=0)
        resume(db, 1, job, "one", TERMINAL, call=call)
    else:
        relay(db, 1, job, "one", fp, call=call, attempts=1)
    outcome = resume(db, 1, job, "one", TERMINAL, call=call)
    assert outcome["duplicate"] and len(mail.sent) == 1
    assert outcome["confirmed_reply"] and outcome["status"] == (
        "submitted" if raw == ANSWER else "format_error"
    )
    assert outcome["syntax"] == (raw == ANSWER) and outcome["fields"] == (
        True if raw == ANSWER else None
    )
    with database(db) as s:
        row = handoff.live(s, job)
        proof = s.last("handoff_transport", str(job))
        assert row["matched"] and proof["answer"] == digest(raw)
        assert row["reply"]["text"] == raw and row["assistant_match"] == expected
        assert not row["accepted"] and row["status"] == (
            "submitted" if raw == ANSWER else "format_error"
        )
        if raw == ANSWER:
            assert row["format_check"]["fields"] is True
            review = confirm(s, dict(op="handoff_review", job=job, reviewer=2))["id"]
            prompt = agent(s, 2, dict(op="handoff_claim", job=review))["message"]
            assert SPEC in prompt and ANSWER in prompt and "--body-file" not in prompt


def test_waiting_for_completion_after_the_mail_arrives(tmp_path, monkeypatch):
    db, d = fixture(tmp_path)
    monkeypatch.setenv("ORCA_TERMINAL_HANDLE", TERMINAL)
    with database(db) as s:
        job = confirm(s, draft(d, json_object=True))["id"]
    early = Mail()

    def working(*args, body=None):
        value = early(*args, body=body)
        if args[:2] == ("agent", "read"):
            value["state"] = "working"
        return value

    fp = relay(db, 1, job, "one", call=working)["confirm"]
    with pytest.raises(TimeoutError):
        relay(db, 1, job, "one", fp, call=working, attempts=1)
    with database(db) as s:
        row = handoff.live(s, job)
        assert row["awaiting_mail"] and not row["matched"] and not row["reply"]
    done = LateMail()
    done.sent = early.sent
    receipt = resume(db, 1, job, "one", TERMINAL, call=done)
    assert len(done.sent) == 1 and receipt["confirmed_reply"] and receipt["status"] == "format_error"
    with database(db) as s:
        assert not handoff.live(s, job)["awaiting_mail"]


def test_resume_here_needs_the_sending_terminal_and_never_calls_relay(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        "sys.argv", ["relay", "--role", "1", "--job", "7", "--bot-id", "one", "--resume-here"]
    )
    monkeypatch.setattr(orca_handoff, "home", lambda: tmp_path)
    monkeypatch.setattr(orca_handoff, "relay", lambda *a: pytest.fail("unexpected send"))
    monkeypatch.delenv("ORCA_TERMINAL_HANDLE", raising=False)
    with pytest.raises(SystemExit):
        orca_handoff.main()
    calls = []

    def bound(*args):
        calls.append(args)
        return {"status": "submitted"}

    monkeypatch.setattr(orca_handoff, "resume", bound)
    monkeypatch.setenv("ORCA_TERMINAL_HANDLE", TERMINAL)
    orca_handoff.main()
    assert calls == [(tmp_path / "personal.sqlite3", 1, 7, "one", TERMINAL)]
    assert TERMINAL not in capsys.readouterr().out
