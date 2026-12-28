"""No actual inbox. Each alias stands for one stable host instance."""

import pytest

from nivri.connect import sync
from nivri.store import database, export_file, restore_file
from nivri.team import pending, setup


def event(role=1, number=42):
    return dict(id=number, role=role)


def test_two_hosts_and_a_legacy_source_keep_event_42_separate():
    with database() as s:
        setup(s, ["A", "B"])
        assert sync(s, [event()])["new"] == 1
        assert sync(s, [event()], host="甲")["new"] == 1
        assert sync(s, [event(), event(), event(2)], host="乙")["new"] == 2
        assert sync(s, [event()], host="乙")["new"] == 0
        assert sync(s, [], host="乙")["closed"] == 0
        old, first, b1, b2 = pending(s)
        assert old["revision"] == "42" and len({r["revision"] for r in pending(s)}) == 3
        assert b1["revision"] == b2["revision"] and "乙" in b1["message"] and "#42" in b1["message"]
        assert sync(s, [], [42], host="甲")["closed"] == 1
        assert s.last("resolved", str(first["id"]))["proof"] == "来源 甲 已登记处理 #42"
        assert {r["id"] for r in pending(s)} == {old["id"], b1["id"], b2["id"]}
        assert sync(s, [event(2)], host="甲")["new"] == 0
        assert sync(s, [], [42])["closed"] == 1
        assert sync(s, [], [42], host="乙")["closed"] == 2
        assert not pending(s)
        assert len(list(s.get("external_source"))) == 2


def test_early_close_and_uint64_survive_nivri_1_roundtrip(tmp_path):
    backup = tmp_path / "mirror.jsonl"
    high = (1 << 64) - 1
    batch = [event(number=high)]
    with database() as s:
        setup(s, ["A"])
        sync(s, [], [high], host="one")
        sync(s, batch, host="two")
        ref = pending(s)[0]["revision"]
        assert all(row["event"] == str(high) for row in s.get("external_source"))
        export_file(s, backup)
    with database() as s:
        restore_file(s, backup)
        assert sync(s, batch, host="one")["new"] == sync(s, batch, host="two")["new"] == 0
        assert [r["revision"] for r in pending(s)] == [ref]
        assert sync(s, [], [high], host="two")["closed"] == 1
        assert s.conn.execute("pragma user_version").fetchone()[0] == 1


@pytest.mark.parametrize("bad", ["", "has space", "x:y", "a/b", "a" * 33, False, {}, 123])
def test_host_is_a_short_local_alias_only(bad):
    with database() as s:
        setup(s, ["A"])
        with pytest.raises(ValueError):
            sync(s, [event()], host=bad)
        assert not list(s.get("external_source")) and not pending(s)


def test_failed_mapping_and_late_validation_rollback_the_entire_batch():
    with database() as s:
        setup(s, ["A"])
        for batch, closed in [
            ([event(2)], [77]),
            ([event()], [42]),
            ([dict(event(), body="not permitted")], []),
            ([event(number=True)], []),
            ([event(number=1 << 64)], []),
        ]:
            with pytest.raises(ValueError):
                sync(s, batch, closed, host="lab")
            assert not list(s.get("external_source")) and not list(s.get("external_closed"))
            assert not pending(s)


def test_closure_failure_restores_existing_mirrors_and_removes_new_mappings(monkeypatch):
    with database() as s:
        setup(s, ["A", "B"])
        sync(s, [event(), event(2)], host="a")
        sync(s, [event()], host="b")
        before = list(s.conn.execute("select * from entries order by id"))
        put = s.put

        def stop(kind, key, **payload):
            if kind == "resolved" and payload["role"] == 2:
                raise ValueError("interruption")
            return put(kind, key, **payload)

        monkeypatch.setattr(s, "put", stop)
        with pytest.raises(ValueError, match="interruption"):
            sync(s, [event(number=77)], [42], host="a")
        assert list(s.conn.execute("select * from entries order by id")) == before
        assert len(pending(s)) == 3


@pytest.mark.parametrize(
    "payload",
    [
        dict(host="a", event="42"),
        dict(host="b", event="42"),
        dict(host="a", event="43"),
        {},
    ],
)
def test_mapping_drift_cannot_orphan_a_closure_or_reopen_a_closed_event(payload):
    with database() as s:
        setup(s, ["A"])
        sync(s, [event()], host="a")
        sync(s, [], [42], host="a")
        s.put("external_source", "a:42", **payload)
        before = list(s.conn.execute("select * from entries order by id"))
        with pytest.raises(ValueError):
            sync(s, [event(number=41), event()], host="a")
        assert list(s.conn.execute("select * from entries order by id")) == before
        assert not pending(s)


def test_local_request_sharing_host_reference_and_text_is_not_a_mirror():
    from nivri.team import notify

    with database() as s:
        setup(s, ["A"])
        sync(s, [event()], host="a")
        (signal,) = pending(s)
        local = notify(s, 1, signal["subject"], signal["revision"], signal["message"])
        assert len(pending(s)) == 2
        assert sync(s, [], [42], host="a")["closed"] == 1
        assert [r["id"] for r in pending(s)] == [local["id"]]
