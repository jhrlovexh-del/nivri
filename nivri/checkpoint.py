"""Ordered research history. No cross-run memoization or judgment replay."""

import hashlib
import json
import os
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

_active = ContextVar("study_checkpoint", default=None)


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def engine():
    root = Path(__file__).parent
    return hashlib.sha256(encode({p.name: checksum(p) for p in root.glob("*.py")})).hexdigest()


class Journal:
    def __init__(self, path, expected):
        if expected is None:
            path.touch(exist_ok=False)
        elif checksum(path) != expected:
            raise ValueError("changed checkpoint")
        if path.stat().st_size > 16000000:
            raise ValueError("research history exceeds budget")
        self.path = path
        self.rows = [json.loads(line) for line in path.read_bytes().splitlines()]
        self.index = 0

    def perform(self, kind, request, operation):
        key = hashlib.sha256(encode([kind, request])).hexdigest()
        if self.index < len(self.rows):
            row = self.rows[self.index]
            if row["key"] != key:
                raise ValueError("changed research sequence")
            self.index += 1
            return row["result"]
        started = time.time()
        clock = time.monotonic()
        token = _active.set(None)
        try:
            result = operation()
        finally:
            _active.reset(token)
        record = (
            encode(
                dict(
                    key=key, kind=kind, result=result, started=started, elapsed=time.monotonic() - clock
                )
            )
            + b"\n"
        )
        with self.path.open("ab") as out:
            if out.tell() + len(record) > 16000000:
                raise ValueError("research history exceeds budget")
            out.write(record)
            out.flush()
            os.fsync(out.fileno())
        return result


def perform(kind, request, operation):
    journal = _active.get()
    if journal is None:
        return operation()
    return journal.perform(kind, request, operation)


@contextmanager
def study(path, expected):
    if path is None:
        yield
        return
    journal = Journal(path, expected)
    token = _active.set(journal)
    try:
        yield
        if journal.index != len(journal.rows):
            raise ValueError("incomplete research replay")
    finally:
        _active.reset(token)
