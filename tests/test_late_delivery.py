"""The source explicitly closed a stable event. Delivery order is unconstrained."""

import pytest

from nivri.connect import sync
from nivri.store import database, export_file, restore_file
from nivri.team import pending, setup


@pytest.mark.parametrize("number", [153614295494, (1 << 64) - 1])
def test_source_closure_before_delivery_survives_reopen_and_restore(tmp_path, number):
    db = tmp_path / "inbox.sqlite3"
    backup = tmp_path / "mirror.jsonl"
    with database(db) as s:
        setup(s, ["A", "B"])
        assert sync(s, [], closed=[number])["closed"] == 0
    with database(db) as s:
        assert sync(s, [dict(id=number, role=1)])["new"] == 0
        sync(s, [], closed=[number, number])
        assert len(list(s.get("external_closed", str(number)))) == 1
        export_file(s, backup)
    with database() as s:
        restore_file(s, backup)
        assert sync(s, [dict(id=number, role=2), dict(id=number - 1, role=1)])["new"] == 1
        assert [r["revision"] for r in pending(s)] == [str(number - 1)]


def test_new_recipient_cannot_reopen_explicitly_closed_event():
    with database() as s:
        setup(s, ["A", "B"])
        sync(s, [dict(id=8, role=1)])
        assert sync(s, [], [8])["closed"] == 1
        assert sync(s, [dict(id=8, role=2)])["new"] == 0
        assert not pending(s)
        with pytest.raises(ValueError, match="没有这个成员"):
            sync(s, [dict(id=8, role=3)], closed=[9])
        assert sync(s, [dict(id=9, role=1)])["new"] == 1


def test_explicit_close_does_not_follow_from_manual_receipt():
    from nivri.team import resolve

    with database() as s:
        setup(s, ["A", "B"])
        sync(s, [dict(id=42, role=1)])
        resolve(s, 1, pending(s)[0]["id"], "local")
        assert sync(s, [dict(id=42, role=2)])["new"] == 1
        assert not list(s.get("external_closed"))


def test_one_scan_for_batch_close_and_none_for_redelivery():
    with database() as s:
        setup(s, ["A"])
        batch = [dict(id=n, role=1) for n in range(1, 11)]
        sync(s, batch)
        statements = []
        s.conn.set_trace_callback(statements.append)
        try:
            assert sync(s, [], closed=range(1, 11))["closed"] == 10
            assert sync(s, batch)["new"] == 0
        finally:
            s.conn.set_trace_callback(None)
        assert sum("kind='signal' order by id" in q for q in statements) == 1


def test_failure_during_resolution_rolls_back_closure_and_receipts(monkeypatch):
    with database() as s:
        setup(s, ["A", "B", "C"])
        sync(s, [dict(id=20, role=i) for i in (1, 2)])
        put = s.put

        def fail_second(kind, key, **data):
            if kind == "resolved" and data["role"] == 2:
                raise ValueError("fixture interruption")
            return put(kind, key, **data)

        monkeypatch.setattr(s, "put", fail_second)
        with pytest.raises(ValueError, match="fixture interruption"):
            sync(s, [], [20])
        assert not list(s.get("resolved")) and not list(s.get("external_closed"))
        assert sync(s, [dict(id=20, role=3)])["new"] == 1
        assert len(pending(s)) == 3


def test_mixed_batch_cannot_override_an_earlier_closure():
    with database() as s:
        setup(s, ["A"])
        sync(s, [], [90])
        with pytest.raises(ValueError, match="inconsistent source"):
            sync(s, [dict(id=90, role=1)], [90])
        assert sync(s, [dict(id=90, role=1)])["new"] == 0
