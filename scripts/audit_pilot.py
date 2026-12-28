"""Run paired evidence checks with and without a plan, in separate restored branches."""

import argparse
import json
import multiprocessing
import os
import sqlite3
import sys
from contextlib import closing
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri.engine import LocalModel, _prepare, runs
from nivri.inquiry import describe
from nivri.service import execute
from nivri.store import Store, database, digest, encode, export_file, require, restore_file, utc
from nivri.team import setup
from scripts.audit_cases import BRANCHES, CASES, measure, order
from scripts.inquiry_pilot import history, note, request, session
from scripts.revision_pilot import ask


def base(s, n):
    key = str(n)
    return dict(role=4, key=key, expected=s.last("project", key)["id"])


def paired(params, case, prior, extra, mode):
    d = request(params, case, "audit", prior, extra)
    if mode == "given":
        d["protocol"] = case.plan()
    return d


def before(folder, engine, pid):
    db = folder / "before.sqlite3"
    with database(db) as s:
        setup(s, ["One", "Two", "Three", "Reader"])
        s.put("session", "before", app=os.getpid(), server=pid)
    for n, case in enumerate(CASES, 1):
        with database(db) as s:
            execute(
                s, dict(role=4, key=str(n), op="project", title="核对记录", goal="核实", version="v1")
            )
            params = base(s, n)
            first = note(s, params, case.summary())
        ask(engine, db, dict(params, message=case.question, evidence=[first]))
        with database(db) as s:
            (original,) = history(s, n)
            rival = note(s, params, case.summary(True))
        if original["status"] == "succeeded":
            for mode in ("open", "plan"):
                ask(engine, db, request(params, case, mode, original, rival))
        print("before", n, flush=True)
    with database(db) as s:
        export_file(s, folder / "transfer.jsonl")


REPEAT = ("change", "same", "gap1")


def after(folder, engine, pid, reference=None):
    for branch in REPEAT if reference else BRANCHES:
        db = folder / (branch + ".sqlite3")
        with database(db) as s:
            restore_file(s, (reference or folder) / "transfer.jsonl")
            s.put("session", "after", app=os.getpid(), server=pid)
        for n, case in enumerate(CASES, 1):
            with database(db) as s:
                prior = next((x for x in history(s, n) if x.get("inquiry") == "open"), {})
                params = base(s, n)
                extra = note(s, params, case.supplement(branch))
            if prior.get("status") == "succeeded":
                for mode in order(n, branch):
                    ask(engine, db, paired(params, case, prior, extra, mode))
        print("after", branch, flush=True)


def verify(folder, reference=None):
    """Rebuild both inputs, checking the only difference is the disclosed plan."""
    attempts = []
    checks = []
    sessions = {}
    source = reference or folder
    path = source / "transfer.jsonl"
    with database() as s:
        checksum = restore_file(s, path)["verified"]
        frozen = s.conn.execute("select * from entries order by id").fetchall()

    def validate(s, req, row, tokens=256):
        body, basis = _prepare(s, req, LocalModel(alias, 8001, tokens=tokens, timeout=75))
        require(
            row["model"] == alias
            and row["limit"] == tokens
            and row["timeout"] == 75
            and row["request_hash"] == digest(body)
            and all(row.get(k) == v for k, v in basis.items())
            and row.get("protocol") == req.get("protocol"),
            "request drift",
        )
        require(row["receipt"] > row["id"], "missing receipt")
        attempts.append(row)
        return body["messages"]

    def connect(name, directory=folder):
        return closing(
            sqlite3.connect((directory / (name + ".sqlite3")).resolve().as_uri() + "?mode=ro", uri=True)
        )

    def entries(s):
        return s.conn.execute("select * from entries order by id").fetchall()

    with connect("before", source) as conn:
        s = Store(conn, utc())
        require(entries(s) == frozen, "history drift")
        alias = runs(s)[0]["model"]
        for n, case in enumerate(CASES, 1):
            params = base(s, n)
            a, b = s.get("note", str(n))
            require([a["message"], b["message"]] == [case.summary(), case.summary(True)], "case drift")
            old, *previous = history(s, n)
            validate(s, dict(params, message=case.question, evidence=[a["id"]]), old)
            require(
                old["receipt"] < b["id"]
                and len(previous) == (2 if old["status"] == "succeeded" else 0),
                "wrong order",
            )
            for mode, row in zip(("open", "plan"), previous, strict=False):
                validate(s, request(params, case, mode, old, b["id"]), row)
        require(len(runs(s)) == len(attempts), "unexpected original")

    if reference:
        attempts.clear()
        verify(reference)
    for branch in REPEAT if reference else BRANCHES:
        if reference:
            with connect(branch, reference) as original:
                hashes = {r["id"]: r["request_hash"] for r in runs(Store(original, utc()))}
        with connect(branch) as conn:
            s = Store(conn, utc())
            require(entries(s)[: len(frozen)] == frozen, "history drift")
            sessions[branch] = list(s.get("session"))
            for n, case in enumerate(CASES, 1):
                notes = list(s.get("note", str(n)))
                require(
                    [r["message"] for r in notes[2:]] == [case.supplement(branch)],
                    "branch contamination",
                )
                rows = history(s, n)
                prior = next((r for r in rows if r.get("inquiry") == "open"), {})
                actual = [r for r in rows if r.get("inquiry") == "audit"]
                messages = {}
                for mode in order(n, branch):
                    row = {}
                    if prior.get("status") == "succeeded":
                        require(actual, "missing response")
                        row = actual.pop(0)
                        req = paired(base(s, n), case, prior, notes[-1]["id"], mode)
                        messages[mode] = validate(s, req, row, 512 if reference else 256)
                        if reference:
                            initial, _ = _prepare(
                                s, req, LocalModel(alias, 8001, tokens=256, timeout=75)
                            )
                            require(
                                hashes.get(row["id"]) == digest(initial),
                                "repeat differs beyond token limit",
                            )
                    checks.append(dict(case=n, branch=branch, mode=mode, **measure(case, branch, row)))
                require(not actual, "unexpected response")
                if messages:
                    marker = "指定核验方案（用户提供）\n" + encode(describe(case.plan())) + "\n"
                    a, b = messages["given"], messages["free"]
                    require(
                        a[0] == b[0]
                        and a[1]["content"].count(marker) == 1
                        and a[1]["content"].replace(marker, "") == b[1]["content"],
                        "unmatched pair",
                    )
    return dict(
        model=alias,
        checksum=checksum,
        sessions=sessions,
        calls=len(attempts),
        completed=sum(r["status"] == "succeeded" for r in attempts),
        elapsed_ms=sum(r.get("elapsed_ms", 0) for r in attempts),
        tokens=sum(r.get("prompt_tokens", 0) + r.get("completion_tokens", 0) for r in attempts),
        checks=checks,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("server", "weights", "output"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--alias", required=True)
    parser.add_argument(
        "--repeat-from", type=Path, help="Use a trusted completed trial for the 512-token follow-up"
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    phases = (before, after)
    if args.repeat_from:
        require(verify(args.repeat_from)["model"] == args.alias, "different model alias")
        phases = (partial(after, reference=args.repeat_from),)
    for phase in phases:
        child = multiprocessing.get_context("spawn").Process(
            target=session, args=(args, phase, 512 if args.repeat_from else 256)
        )
        child.start()
        child.join()
        if child.exitcode:
            raise SystemExit("Keep partial results. Use a new output directory.")
    report = verify(args.output, args.repeat_from)
    (args.output / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print("OK", report["model"], report["completed"], "/", report["calls"])


if __name__ == "__main__":
    main()
