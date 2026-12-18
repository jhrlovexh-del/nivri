"""Offline transport failures must never look like verified replies."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from test_handoff import confirm, request
from test_model import fixture

from nivri.handoff import live
from nivri.store import database, digest, encode
from scripts import orca_handoff
from scripts.orca_handoff import relay


class Mail:
    def __init__(self, fault=None):
        self.sent = []
        self.fault = fault

    def __call__(self, *args, body=None):
        if args[:2] == ("bot", "list"):
            return dict(bots=[dict(id="one", name="X", agent="fixture", paused=False)])
        if args[:2] == ("orchestration", "send"):
            assert args[args.index("--chat") + 1] == "new"
            assert args[args.index("--to") + 1] == "bot:one"
            assert args[args.index("--type") + 1] == "question"
            assert args[args.index("--body-file") + 1] == "-"
            self.sent.append(body)
            if self.fault == "uncertain":
                raise TimeoutError
            return dict(messageId="msg_one")
        if args[:2] == ("orchestration", "check"):
            assert args[2:] == ("--peek",)
            if not self.sent and self.fault != "occupied":
                return dict(messages=[])
            msg = dict(
                payload=dict(
                    requestId="msg_other" if self.fault == "other" else "msg_one",
                    botAnswer=dict(**{"from": "X" if self.fault != "sender" else "someone else"}),
                ),
                body="sample reply",
                **{"from": "orca_session_id:" + "a" * 36},
            )
            return dict(messages=[msg, msg] if self.fault == "two" else [msg])
        assert args[:2] == ("agent", "read")
        row = dict(
            role="user", text="msg_one\n" + ("other" if self.fault == "content" else self.sent[0])
        )
        return dict(
            orcaSessionId="a" * 36,
            kind="chat",
            agent="fixture",
            limited=False,
            state="done",
            entries=[row, row] if self.fault == "history" else [row],
        )


def ready(tmp_path):
    db, d = fixture(tmp_path)
    change = request(db, d)
    with database(db) as s:
        return db, confirm(s, change)["id"]


def test_explicit_single_bot_fresh_chat_and_digest_only_evidence(tmp_path):
    db, job = ready(tmp_path)
    mail = Mail()
    preview = relay(db, 1, job, "one", call=mail)
    assert not mail.sent
    with pytest.raises(ValueError):
        relay(db, 1, job, "one", confirm_send="guessed", call=mail)
    with pytest.raises(ValueError):
        relay(db, 2, job, "one", confirm_send=preview["confirm"], call=mail)
    assert not mail.sent
    receipt = relay(db, 1, job, "one", confirm_send=preview["confirm"], call=mail)
    assert mail.sent == ["How much time is available?"]
    with pytest.raises(ValueError):
        relay(db, 1, job, "one", confirm_send=preview["confirm"], call=mail)
    assert len(mail.sent) == 1
    with database(db) as s:
        row = s.last("handoff_reply", str(job))
        assert row["id"] == receipt["id"] and row["text"] == "sample reply"
        proof = s.last("handoff_transport", str(job))
        assert proof["receipt"] == row["id"] and "msg_one" not in encode(proof)
        assert "sample reply" not in encode(receipt)
        assert live(s, job)["matched"]


@pytest.mark.parametrize(
    "fault", ["occupied", "uncertain", "history", "other", "sender", "content", "two"]
)
def test_never_mistake_unrelated_mail_for_an_answer(tmp_path, fault):
    db, job = ready(tmp_path)
    mail = Mail(fault)
    preview = relay(db, 1, job, "one", call=mail)
    with pytest.raises((TimeoutError, ValueError)):
        relay(db, 1, job, "one", confirm_send=preview["confirm"], call=mail, attempts=1)
    assert len(mail.sent) == (0 if fault == "occupied" else 1)
    with database(db) as s:
        assert not s.last("handoff_reply", str(job)) and not s.last("handoff_transport", str(job))


def test_ambiguous_delivery_cannot_be_retried_automatically(tmp_path):
    db, job = ready(tmp_path)
    mail = Mail("uncertain")
    fp = relay(db, 1, job, "one", call=mail)["confirm"]
    with pytest.raises(TimeoutError):
        relay(db, 1, job, "one", fp, call=mail)
    with pytest.raises(ValueError):
        relay(db, 1, job, "one", fp, call=mail)
    assert len(mail.sent) == 1


def test_withdrawal_while_waiting_cannot_publish_reply(tmp_path):
    from nivri.owner import OwnerChanges

    db, job = ready(tmp_path)
    mail = Mail()

    def stop_at_read(*args, body=None):
        if args[:2] == ("agent", "read"):
            with database(db) as s:
                OwnerChanges().action(s, "personal", dict(op="handoff_stop", job=job))
        return mail(*args, body=body)

    fp = relay(db, 1, job, "one", call=stop_at_read)["confirm"]
    with pytest.raises(ValueError):
        relay(db, 1, job, "one", fp, call=stop_at_read, attempts=1)
    with database(db) as s:
        assert live(s, job)["status"] == "cancelled"
        assert not s.last("handoff_reply", str(job)) and not s.last("handoff_transport", str(job))


TERMINAL = "synthetic-terminal:alpha"


class LateMail(Mail):
    def __init__(self):
        super().__init__()
        self.reads = []

    def __call__(self, *args, body=None):
        if self.sent:
            assert body is None and args[:2] in (
                ("bot", "list"),
                ("orchestration", "inbox"),
                ("agent", "read"),
            )
            self.reads.append(args)
        if args[:2] == ("orchestration", "inbox"):
            assert args[2:] == ("--terminal", TERMINAL, "--limit", "20", "--full")
            message = dict(
                type="status",
                thread_id="msg_one",
                from_handle="orca_session_id:" + "a" * 36,
                to_handle=TERMINAL,
                body="sample reply",
                payload=encode({"requestId": "msg_one", "botAnswer": {"from": "X"}}),
            )
            if self.fault in message:
                message[self.fault] = "wrong"
            if self.fault == "request":
                message["payload"] = encode({"requestId": "other", "botAnswer": {"from": "X"}})
            if self.fault == "sender":
                message["payload"] = encode({"requestId": "msg_one", "botAnswer": {"from": "other"}})
            messages = [message, message] if self.fault == "duplicate" else [message]
            return dict(messages=[{"type": "other", "payload": "unrelated"}, *messages])
        response = super().__call__(*args, body=body)
        if args[:2] == ("bot", "list") and self.fault in ("agent", "name"):
            response["bots"][0][self.fault] = "changed"
        if args[:2] == ("agent", "read"):
            if self.fault == "partial":
                response["entries"][0]["text"] = "msg_one_else\n" + self.sent[0]
            if self.fault == "limited":
                response["limited"] = True
        return response


def delayed(tmp_path, monkeypatch):
    monkeypatch.setenv("ORCA_TERMINAL_HANDLE", TERMINAL)
    db, job = ready(tmp_path)
    mail = LateMail()
    fp = relay(db, 1, job, "one", call=mail)["confirm"]
    with pytest.raises(TimeoutError):
        relay(db, 1, job, "one", fp, call=mail, attempts=0)
    return db, job, mail


def test_resume_reads_only_original_terminal_once(tmp_path, monkeypatch):
    db, job, mail = delayed(tmp_path, monkeypatch)
    with database(db) as s:
        sent = s.last("handoff_sent", str(job))
        assert sent and sent["request"] == digest("msg_one") and sent["terminal"] == digest(TERMINAL)
        assert not any(raw in encode(sent) for raw in ("msg_one", TERMINAL, "fixture", "sample reply"))
    for role, bot, terminal in [(2, "one", TERMINAL), (1, "two", TERMINAL), (1, "one", "wrong")]:
        with pytest.raises(ValueError):
            orca_handoff.resume(db, role, job, bot, terminal, call=mail)
    assert not mail.reads
    proof = orca_handoff.resume(db, 1, job, "one", TERMINAL, call=mail)
    count = len(mail.reads)
    again = orca_handoff.resume(db, 1, job, "one", TERMINAL, call=mail)
    assert again == dict(proof, duplicate=True)
    assert len(mail.reads) == count and len(mail.sent) == 1
    with database(db) as s:
        row = live(s, job)
        assert row["matched"] and row["reply"]["text"] == "sample reply"
        assert len(list(s.get("handoff_transport", str(job)))) == 1


@pytest.mark.parametrize(
    "fault",
    [
        "type",
        "thread_id",
        "from_handle",
        "to_handle",
        "payload",
        "request",
        "sender",
        "duplicate",
        "history",
        "content",
        "agent",
        "name",
        "limited",
        "partial",
    ],
)
def test_resume_rejects_mismatches(tmp_path, monkeypatch, fault):
    db, job, mail = delayed(tmp_path, monkeypatch)
    mail.fault = fault
    with pytest.raises(ValueError):
        orca_handoff.resume(db, 1, job, "one", TERMINAL, call=mail)
    with database(db) as s:
        assert live(s, job)["status"] == "claimed" and not s.last("handoff_transport", str(job))
    assert len(mail.sent) == 1


def test_resume_rechecks_after_inbox_lookup(tmp_path, monkeypatch):
    from nivri.owner import OwnerChanges

    db, job, mail = delayed(tmp_path, monkeypatch)

    def cancel(*args, body=None):
        if args[:2] == ("agent", "read"):
            with database(db) as s:
                OwnerChanges().action(s, "personal", dict(op="handoff_stop", job=job))
        return mail(*args, body=body)

    with pytest.raises(ValueError):
        orca_handoff.resume(db, 1, job, "one", TERMINAL, call=cancel)
    with database(db) as s:
        assert live(s, job)["status"] == "cancelled" and not s.last("handoff_reply", str(job))


@pytest.mark.parametrize("fault", ["expired", "unmatched", "second_claim", "reuse_request", "restored"])
def test_invalid_local_state_prevents_any_lookup(tmp_path, monkeypatch, fault):
    db, job, mail = delayed(tmp_path, monkeypatch)
    with database(db) as s:
        if fault == "expired":
            deadline = datetime.fromisoformat(live(s, job)["deadline"])
            monkeypatch.setattr("nivri.store.utc", lambda: deadline)
        elif fault == "unmatched":
            s.put("handoff_reply", str(job), result="done", text="unverified")
        elif fault == "second_claim":
            s.put("handoff_claim", str(job), fingerprint=digest("other"))
        elif fault == "reuse_request":
            s.put("handoff_sent", "other", request=digest("msg_one"))
        else:
            from nivri.handoff import revoke_on_restore

            assert revoke_on_restore(s) == 1
    with pytest.raises(ValueError):
        orca_handoff.resume(db, 1, job, "one", TERMINAL, call=mail)
    assert not mail.reads and len(mail.sent) == 1


def test_concurrent_resume_produces_one_receipt(tmp_path, monkeypatch):
    db, job, mail = delayed(tmp_path, monkeypatch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = list(
            pool.map(lambda _: orca_handoff.resume(db, 1, job, "one", TERMINAL, call=mail), range(2))
        )
    assert (
        receipts[0]["id"] == receipts[1]["id"] and sum(bool(r.get("duplicate")) for r in receipts) == 1
    )
    with database(db) as s:
        assert (
            len(list(s.get("handoff_reply", str(job))))
            == len(list(s.get("handoff_transport", str(job))))
            == 1
        )


def test_inbox_recovery_wins_while_the_initial_poll_is_waiting(tmp_path, monkeypatch):
    monkeypatch.setenv("ORCA_TERMINAL_HANDLE", TERMINAL)
    db, job = ready(tmp_path)
    mail = Mail("other")
    inbox = LateMail()
    result = []

    def recover(_delay):
        assert not result
        inbox.sent = mail.sent.copy()
        result.append(orca_handoff.resume(db, 1, job, "one", TERMINAL, call=inbox))

    fp = relay(db, 1, job, "one", call=mail)["confirm"]
    monkeypatch.setattr(orca_handoff.time, "sleep", recover)
    receipt = relay(db, 1, job, "one", fp, call=mail, attempts=2)
    assert receipt == dict(result[0], duplicate=True)
    assert len(mail.sent) == 1
    with database(db) as s:
        assert len(list(s.get("handoff_reply"))) == len(list(s.get("handoff_transport"))) == 1
