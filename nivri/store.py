"""Append-only local records. Scope is an application filter, not an OS security boundary."""

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(encode(data).encode()).hexdigest()


def utc():
    return datetime.now(UTC).replace(microsecond=0)


def require(test, why):
    if not test:
        raise ValueError(why)


def fields(d, names):
    for k in names.split():
        require(type(d.get(k)) is str and 0 < len(d[k].strip()) <= 1000, "required text: " + k)


def integer(n, low=0, high=10**9):
    require(type(n) is int and low <= n <= high, f"expected integer {low}..{high}")
    return n


def clean(obj):
    raw = encode(obj)
    require(len(raw) <= 16000, "record too long")
    pattern = r"(?i)(?:github_pat_|gh[pousr]_|sk-[a-z0-9_-]{16}|BEGIN [A-Z ]*PRIVATE KEY|bearer\s+\S+|https?://[^/\s]+@|[?&](?:token|key|signature)=)"
    require(not re.search(pattern, raw), "possible secret: use a short private locator instead")


class Store:
    def __init__(self, conn, now):
        self.conn = conn
        self.now = now

    def get(self, kind, key=None, *, entry_id=None, latest=False):
        sql = "select id,stamp,ref,payload from entries where kind=?"
        params = (kind,)
        if key is not None:
            sql += " and ref=?"
            params += (key,)
        if entry_id is not None:
            sql += " and id=?"
            params += (entry_id,)
        sql += " order by id desc limit 1" if latest else " order by id"
        for i, stamp, ref, raw in self.conn.execute(sql, params):
            yield {**json.loads(raw), "id": i, "at": stamp, "key": ref}

    def last(self, kind, key):
        return next(self.get(kind, key, latest=True), None)

    def by_id(self, kind, entry_id):
        return next(self.get(kind, entry_id=integer(entry_id, 1)), None)

    def put(self, kind, key, **data):
        fields({"key": key}, "key")
        require(len(key) <= 100, "use a short key")
        clean([kind, key, data])
        cur = self.conn.execute(
            "insert into entries(stamp,kind,ref,payload) values(?,?,?,?)",
            (self.now.isoformat(), kind, key, encode(data)),
        )
        return {"id": cur.lastrowid, "key": key, "stored": kind}


@contextmanager
def database(path=None, now=None):
    if path:
        path = Path(path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path or ":memory:", timeout=5)
    try:
        conn.execute("pragma trusted_schema=OFF")
        conn.execute("begin immediate")
        version = conn.execute("pragma user_version").fetchone()[0]
        require(version in (0, 1), "unsupported schema")
        if not version:
            require(not conn.execute("select 1 from sqlite_master").fetchone(), "unrelated database")
            conn.execute(
                "create table entries(id integer primary key, stamp text not null, kind text not null, ref text not null, payload text not null)"
            )
            conn.execute("create index lookup on entries(kind,ref,id)")
            conn.execute("pragma user_version=1")
        yield Store(conn, now or utc())
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def export_file(store, name):
    """Explicit private backup. No automatic upload or overwrite."""
    chain = "nivri/1"
    with Path(name).open("x", encoding="utf-8", newline="\n") as f:
        for row in store.conn.execute("select * from entries order by id"):
            chain = digest([chain, row])
            f.write(encode(row) + "\n")
        f.write(encode({"format": "nivri/1", "checksum": chain}) + "\n")
    return {"checksum": chain, "private": True}


def restore_file(store, name):
    """Keep a failed import atomic even if the caller handles the error and continues."""
    conn = store.conn
    conn.execute("SAVEPOINT nivri_restore")
    try:
        from . import (
            check_trial,
            evidence_lab,
            intent_memory,
            lab_lessons,
            quantity_lab,
            selection_recall,
            study_cards,
            table_methods,
            writing_memory,
        )

        result = _restore_file(store, name)
        evidence_lab.on_restore(store)
        quantity_lab.on_restore(store)
        table_methods.on_restore(store)
        writing_memory.on_restore(store)
        selection_recall.on_restore(store)
        intent_memory.on_restore(store)
        lab_lessons.on_restore(store)
        study_cards.on_restore(store)
        check_trial.on_restore(store)
    except BaseException:
        conn.execute("ROLLBACK TO nivri_restore")
        conn.execute("RELEASE nivri_restore")
        raise
    conn.execute("RELEASE nivri_restore")
    return result


def _restore_file(store, name):
    require(not store.conn.execute("select 1 from entries").fetchone(), "restore only into empty state")
    chain = "nivri/1"
    end = False
    with Path(name).open(encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            require(not end and len(line) < 100000, "trailing or oversized data")
            row = json.loads(line)
            if isinstance(row, dict):
                require(row == {"format": "nivri/1", "checksum": chain}, "bad checksum")
                end = True
                continue
            require(type(row) is list and len(row) == 5 and row[0] == i, "bad order")
            require(all(type(x) is str for x in row[1:]), "bad row")
            require(isinstance(json.loads(row[4]), dict), "bad record")
            chain = digest([chain, row])
            store.conn.execute("insert into entries values(?,?,?,?,?)", row)
    require(end, "missing footer")
    from .handoff import revoke_on_restore
    from .profiles import on_restore

    stopped = revoke_on_restore(store)
    on_restore(store)
    return {"verified": chain, **({"stopped_handoffs": stopped} if stopped else {})}
