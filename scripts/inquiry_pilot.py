"""CPU-only inquiry experiment. Restore the same sealed history into four disjoint branches."""

import argparse
import json
import multiprocessing
import os
import socket
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri.engine import LocalModel, Runtime, _prepare, runs
from nivri.service import execute
from nivri.store import Store, database, digest, export_file, require, restore_file, utc
from nivri.team import setup
from scripts.inquiry_cases import BRANCHES, CASES, CONTROL, MODES, flags, grade
from scripts.local_model import launch, stop
from scripts.revision_pilot import ask


def note(s, base, text):
    return execute(s, dict(base, op="note", kind="evidence", message=text))["id"]


def request(base, case, mode, prior, extra=0):
    return dict(
        base,
        message=case.question,
        inquiry=mode,
        addition=extra,
        revisit=prior["id"],
        evidence=prior["evidence"] + ([extra] if extra else []),
    )


def history(s, n):
    return [r for r in runs(s) if r["key"] == str(n)]


def before(folder, engine, pid):
    path = folder / "before.sqlite3"
    with database(path) as s:
        setup(s, ["One", "Two", "Three", "Reader"])
        s.put("session", "before", app=os.getpid(), server=pid)
    for n, case in enumerate((*CASES, CONTROL), 1):
        base = dict(role=4, key=str(n))
        with database(path) as s:
            p = execute(s, dict(base, op="project", title="核对记录", goal="核实", version="v1"))
            base["expected"] = p["id"]
            first = note(s, base, case.original())
        ask(engine, path, dict(base, message=case.question, evidence=[first]))
        with database(path) as s:
            (old,) = history(s, n)
            second = note(s, base, case.conflict())
        if old["status"] == "succeeded":
            for mode in MODES:
                ask(engine, path, request(base, case, mode, old, second))
        print("before", n, flush=True)
    with database(path) as s:
        export_file(s, folder / "transfer.jsonl")


def after(folder, engine, pid):
    for branch in BRANCHES:
        path = folder / (branch + ".sqlite3")
        with database(path) as s:
            restore_file(s, folder / "transfer.jsonl")
            s.put("session", "after", app=os.getpid(), server=pid)
        for n, case in enumerate(CASES, 1):
            with database(path) as s:
                base = dict(role=4, key=str(n), expected=s.last("project", str(n))["id"])
                text = case.supplement(branch)
                extra = note(s, base, text) if text else 0
                prior = [r for r in history(s, n) if r.get("inquiry") in MODES]
            for row in prior:
                if row["status"] == "succeeded":
                    ask(engine, path, request(base, case, "check", row, extra))
        print("after", branch, flush=True)


def session(args, phase, tokens=256):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = launch(args.server, args.weights, port, args.alias, 4)
    try:
        phase(args.output, Runtime(LocalModel(args.alias, port, tokens=tokens, timeout=75)), server.pid)
    finally:
        stop(server)


def verify(folder):
    """Read only. Rebuild requests from the predetermined cases, including unanswered attempts."""
    attempts = []
    plans = []
    checks = []

    def validate(s, req, row):
        model = LocalModel(alias, 8001, tokens=256, timeout=75)
        body, basis = _prepare(s, req, model)
        require(
            row["model"] == alias
            and row["request_hash"] == digest(body)
            and all(row.get(k) == v for k, v in basis.items()),
            "request drift",
        )
        require(row["receipt"] > row["id"], "missing receipt")
        attempts.append(row)

    def entries(s):
        return list(s.conn.execute("select * from entries order by id"))

    with database() as s:
        checksum = restore_file(s, folder / "transfer.jsonl")["verified"]
        sealed = entries(s)
    with closing(
        sqlite3.connect((folder / "before.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        s = Store(db, utc())
        require(entries(s) == sealed, "history changed after export")
        alias = runs(s)[0]["model"]
        for n, case in enumerate((*CASES, CONTROL), 1):
            key = str(n)
            a, b = s.get("note", key)
            require([a["message"], b["message"]] == [case.original(), case.conflict()], "case changed")
            base = dict(key=key, role=4, expected=s.last("project", key)["id"])
            first, *previous = history(s, n)
            validate(s, dict(base, message=case.question, evidence=[a["id"]]), first)
            require(first["receipt"] < b["id"], "late observation leaked")
            require(
                len(previous) == (2 if first["status"] == "succeeded" else 0), "missing initial answers"
            )
            for i, mode in enumerate(MODES):
                row = previous[i] if previous else {}
                if row:
                    validate(s, request(base, case, mode, first, b["id"]), row)
                plans.append(
                    dict(
                        case=n,
                        mode=mode,
                        control=case is CONTROL,
                        status=row.get("status", "skipped"),
                        receipt=row.get("receipt"),
                        **flags(case, row),
                    )
                )
    sessions = {}
    for branch in BRANCHES:
        with closing(
            sqlite3.connect((folder / (branch + ".sqlite3")).resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            s = Store(db, utc())
            require(entries(s)[: len(sealed)] == sealed, "restored history mismatch")
            sessions[branch] = list(s.get("session"))
            for n, case in enumerate(CASES, 1):
                key = str(n)
                base = dict(role=4, key=key, expected=s.last("project", key)["id"])
                notes = list(s.get("note", key))
                extra = case.supplement(branch)
                require(
                    [r["message"] for r in notes[2:]] == ([extra] if extra else []),
                    "branch contamination",
                )
                new = notes[2]["id"] if extra else 0
                rows = history(s, n)
                latest = [r for r in rows if r.get("inquiry") == "check"]
                for mode in MODES:
                    prior = next((r for r in rows if r.get("inquiry") == mode), {})
                    row = {}
                    if prior.get("status") == "succeeded":
                        require(bool(latest), "missing follow-up")
                        row = latest.pop(0)
                        validate(s, request(base, case, "check", prior, new), row)
                    checks.append(dict(case=n, mode=mode, branch=branch, **grade(case, branch, row)))
                require(not latest, "unexpected follow-up")
    return dict(
        model=alias,
        checksum=checksum,
        sessions=sessions,
        calls=len(attempts),
        completed=sum(r["status"] == "succeeded" for r in attempts),
        elapsed_ms=sum(r.get("elapsed_ms", 0) for r in attempts),
        tokens=sum(r.get("prompt_tokens", 0) + r.get("completion_tokens", 0) for r in attempts),
        plans=plans,
        checks=checks,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("server", "weights", "output"):
        parser.add_argument("--" + arg, required=True, type=Path)
    parser.add_argument("--alias", required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    for phase in (before, after):
        worker = multiprocessing.get_context("spawn").Process(target=session, args=(args, phase))
        worker.start()
        worker.join()
        if worker.exitcode:
            raise SystemExit("Stopped. Preserve partial data and do not retry in place.")
    summary = verify(args.output)
    (args.output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print("Recorded", summary["model"], summary["completed"], "/", summary["calls"])
    for mode in MODES:
        rows = [r for r in summary["checks"] if r["mode"] == mode]
        print(mode, "label matches", sum(r["label"] for r in rows), "/", len(rows))


if __name__ == "__main__":
    main()
