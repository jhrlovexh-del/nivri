import base64
import hashlib
import json
import sqlite3
from email import message_from_bytes
from email.policy import default

import pytest

from scripts import field_mail as field
from scripts import official_channels as official


def fixture(root):
    wire = "abc test\n验证"
    plan = json.dumps({"inputs": {"a": wire}}).encode()
    (root / "plan.json").write_bytes(plan)
    (root / "freeze.json").write_text(
        json.dumps(
            dict(
                sha256=hashlib.sha256(plan).hexdigest(),
                wire={"a": hashlib.sha256(wire.encode()).hexdigest()},
            )
        )
    )
    db = sqlite3.connect(root / "field.sqlite")
    db.executescript("""
    create table batch(cap);insert into batch values(0);
    create table slots(id,who,wave,ref);insert into slots values('a','member',1,'abc');
    create table log(seq integer primary key,id,phase,at,detail,unique(id,phase));
    insert into log(id,phase) values('a','frozen');
    """)
    return db, wire


def test_routine_timeout_never_releases(tmp_path):
    db, wire = fixture(tmp_path)
    route = dict(channel="grok_hook", bot_id="sample", url="https://example.grok.com/test")
    pin = field.binding(route, official.ledger(tmp_path)["a"])
    with db:
        field.note(
            db,
            "a",
            "cleared",
            dict(
                binding=pin,
                independent=True,
                no_extra_cost=True,
                verified_sender=True,
                return_path=True,
                scope_complete=True,
                expires=4000000000,
                routine_verified=True,
                independent_bot_verified=True,
            ),
        )
    calls = []

    def timeout(url, token, body):
        assert json.loads(body)["message"] == wire
        calls.append(url)
        raise TimeoutError

    def attempt(target):
        field.transact(tmp_path, "a", target, "testing-only", send=True, transport=timeout)

    with pytest.raises(ValueError):
        attempt(dict(route, bot_id="another"))
    with pytest.raises(TimeoutError):
        attempt(route)
    with pytest.raises(ValueError):
        attempt(route)
    assert calls == [route["url"]]
    db.close()


def test_reconcile(tmp_path):
    db, wire = fixture(tmp_path)
    db.close()
    row = official.ledger(tmp_path)["a"]
    row["phases"].update(["sent", "original"])
    (tmp_path / "a-sent.json").write_text(json.dumps(dict(record=dict(messageId="request1"))))
    sid = "a" * 36
    record = dict(
        kind="chat",
        orcaSessionId=sid,
        limited=False,
        agent="engine",
        state="done",
        entries=[{}, dict(role="user", text="request1\n" + wire)],
    )

    def check():
        return official.history(
            tmp_path,
            "a",
            row,
            dict(agent="engine"),
            [dict(id=sid, title="abc", home=False)],
            lambda *args: record,
        )

    assert check() == "original_recorded"
    record["agent"] = "changed"
    assert check() == "provider_changed"
    record["entries"][1]["text"] += "!"
    assert check() == "unconfirmed"
    (tmp_path / "plan.json").write_bytes(b"edited")
    with pytest.raises(ValueError):
        official.ledger(tmp_path)


def test_gmail_binding(tmp_path):
    db, wire = fixture(tmp_path)
    sender = "owner" + "@example.org"
    target = "personal" + "@muse.ai"
    route = dict(sender=sender, recipient=target, messages=["abcd0123"])

    def message(mid, src, dst, headers, content=b"reply"):
        h = {
            "From": src,
            "To": dst,
            "Authentication-Results": "mx.google.com; dkim=pass header.i=@muse.ai; dmarc=pass header.from=muse.ai",
            **headers,
        }
        return dict(
            id=mid,
            threadId="deadbeef",
            labelIds=[],
            payload=dict(
                mimeType="text/plain",
                body=dict(data=base64.urlsafe_b64encode(content).decode()),
                headers=[dict(name=k, value=v) for k, v in h.items()],
            ),
        )

    first = message("1234abcd", sender, target, {"Message-ID": "<original>"}, wire.encode())
    first["labelIds"] = ["SENT"]
    reply = message("9999aaaa", target, sender, {"In-Reply-To": "<original>"})
    sent = []

    def request(path, data=None):
        if path == "profile":
            return dict(emailAddress=sender)
        if path.startswith("messages/abcd0123?format=metadata"):
            return message("abcd0123", target, sender, {})
        if path == "messages/send":
            assert db.execute("select count(*) from log where phase='reserved'").fetchone() == (1,)
            assert set(data) == {"raw"}
            msg = message_from_bytes(base64.urlsafe_b64decode(data["raw"]), policy=default)
            assert msg.get_payload(decode=True) == wire.encode() and msg["To"] == target
            sent.append(path)
            return first
        assert path == "threads/deadbeef?format=full"
        return dict(id="deadbeef", messages=[first, reply])

    def run(send=True):
        return field.transact(tmp_path, "a", route, request, send=send)

    with pytest.raises(ValueError):
        run()
    approval = dict(
        binding=field.binding(route, official.ledger(tmp_path)["a"]),
        independent=True,
        no_extra_cost=True,
        verified_sender=True,
        return_path=True,
        scope_complete=True,
        expires=4000000000,
    )
    with db:
        field.note(db, "a", "cleared", approval)
    run()
    with pytest.raises(ValueError):
        run()
    assert len(sent) == 1 and run(False) == b"reply"
    reply["payload"]["headers"][-1]["value"] = "<another>"
    with pytest.raises(ValueError):
        run(False)
    reply["payload"]["headers"][-1]["value"] = "<original>"
    reply["payload"]["headers"][2]["value"] = (
        "mx.google.com; dkim=pass header.i=@muse.ai.evil; dmarc=pass header.from=muse.ai"
    )
    with pytest.raises(ValueError):
        run(False)
    db.close()
