"""Offline transport failures must never look like verified replies."""

import pytest
from test_handoff import confirm, request
from test_model import fixture

from nivri.handoff import live
from nivri.store import database, encode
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
