"""Opt-in CPU trial with synthetic records only. No judge or reference answer in the prompt."""

import argparse
import json
import os
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri.engine import LocalModel, Runtime, _prepare, runs
from nivri.service import execute
from nivri.store import database, digest, require
from nivri.team import setup
from scripts.conflict_cases import CASES, FOLLOW_MODES, FOLLOW_UP, MODES, assess, totals
from scripts.local_model import launch, stop
from scripts.revision_pilot import ask, run_sessions


def trial(db, engine, phase, server_pid, follow_up=False):
    cases, modes = (FOLLOW_UP, FOLLOW_MODES) if follow_up else (CASES, MODES)
    with database(db) as s:
        setup(s, ["One", "Two", "Three", "Reader"])
        s.put("session", str(phase), app_pid=os.getpid(), server_pid=server_pid)
    for n, case in enumerate(cases, 1):
        base = dict(role=4, key=str(n))
        with database(db) as s:
            if phase == 1:
                project = execute(
                    s, dict(base, op="project", title="核对记录", goal="确认计数", version="v1")
                )
            else:
                project = s.last("project", str(n))
            base.update(expected=project["id"])
            source = execute(
                s,
                dict(
                    base,
                    op="note",
                    kind="evidence",
                    message=case.original if phase == 1 else case.extra,
                ),
            )["id"]
            if phase == 2:
                first = next(r for r in runs(s) if r["key"] == str(n))
        if phase == 1:
            ask(engine, db, dict(base, message=case.question, evidence=[source]))
        elif first["status"] == "succeeded":
            for mode in modes:
                ids = first["evidence"] + [source]
                if mode == "reversed":
                    ids.reverse()
                ask(
                    engine,
                    db,
                    dict(
                        base,
                        message=first["message"],
                        revisit=first["id"],
                        compare=source,
                        independent=mode in ("independent", "reversed"),
                        evidence=ids,
                        **({"sources_first": True} if mode == "sources_first" else {}),
                    ),
                )
        print("session", phase, "project", n, flush=True)


def session(args, phase):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = launch(args.server, args.weights, port, args.alias, 4)
    try:
        trial(
            args.output / f"session-{phase}.sqlite3",
            Runtime(LocalModel(args.alias, port, tokens=256)),
            phase,
            proc.pid,
            args.follow_up,
        )
    finally:
        stop(proc)


def check(s, rows, model, cases=CASES, modes=MODES):
    """Reconstruct the intended request, even for an incomplete trial."""
    results = []
    for n, case in enumerate(cases, 1):
        key = str(n)
        first, *comparisons = [r for r in rows if r["key"] == key]
        old, extra = list(s.get("note", key))
        require(old["message"] == case.original and extra["message"] == case.extra, "sources differ")
        require(
            len(comparisons) == (len(modes) if first["status"] == "succeeded" else 0),
            "wrong number of follow-ups",
        )
        for mode, row in zip(("initial", *modes), [first, *comparisons]):
            request = dict(
                key=key,
                role=4,
                expected=s.last("project", key)["id"],
                message=case.question,
                evidence=[old["id"]],
            )
            if mode != "initial":
                request.update(
                    compare=extra["id"],
                    revisit=first["id"],
                    independent=mode in ("independent", "reversed"),
                )
                if mode == "sources_first":
                    request["sources_first"] = True
                request["evidence"].append(extra["id"])
                if mode == "reversed":
                    request["evidence"].reverse()
            body, basis = _prepare(
                s, request, LocalModel(model, 8001, tokens=row["limit"], timeout=row["timeout"])
            )
            require(
                row["model"] == model
                and row["request_hash"] == digest(body)
                and all(row[k] == v for k, v in basis.items()),
                "request or receipt mismatch",
            )
        for pos, mode in enumerate(modes):
            row = comparisons[pos] if comparisons else {}
            results.append(
                dict(
                    case=n,
                    group=case.group,
                    mode=mode,
                    expected=case.expected,
                    control=case.control,
                    receipt=row.get("receipt"),
                    status=row.get("status", "skipped"),
                    **assess(case, first, row),
                )
            )
    return results


def report(output, follow_up=False):
    cases, modes = (FOLLOW_UP, FOLLOW_MODES) if follow_up else (CASES, MODES)
    with database(output / "session-1.sqlite3") as first:
        original = list(first.conn.execute("select * from entries order by id"))
    with database(output / "session-2.sqlite3") as s:
        require(
            list(s.conn.execute("select * from entries order by id limit ?", (len(original),)))
            == original,
            "restored history mismatch",
        )
        sessions = list(s.get("session"))
        require(len(sessions) == 2, "missing session")
        rows = runs(s)
        model = rows[0]["model"]
        results = check(s, rows, model, cases, modes)
    return dict(
        model=model,
        sessions=sessions,
        calls=len(rows),
        succeeded=sum(r["status"] == "succeeded" for r in rows),
        results=results,
        elapsed_ms=sum(r.get("elapsed_ms", 0) for r in rows),
        tokens=sum(r.get("prompt_tokens", 0) + r.get("completion_tokens", 0) for r in rows),
        counts=totals(results, modes),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True, type=Path)
    parser.add_argument("--weights", required=True, type=Path)
    parser.add_argument("--alias", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument(
        "--follow-up",
        action="store_true",
        help="Separate six-case comparison with the old answer shown",
    )
    args = parser.parse_args()
    run_sessions(args, session)
    summary = report(args.output, args.follow_up)
    (args.output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print("Recorded", summary["model"], summary["succeeded"], "/", summary["calls"])
    for mode in summary["counts"]:
        print(mode, summary["counts"][mode]["conflicts"])


if __name__ == "__main__":
    main()
