"""Run an audit, then isolate extraction, rule use and reading the recorded first answer."""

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
from nivri.service import execute
from nivri.store import Store, database, digest, encode, export_file, require, restore_file, utc
from nivri.team import setup
from scripts.audit_pilot import base
from scripts.diagnostic_cases import BRANCHES, CASES, PROBES, RECALL, measure
from scripts.inquiry_pilot import history, note, request, session
from scripts.revision_pilot import ask

LIMIT = 384
CONTEXT_BRANCHES = ("change", "same", "gap")


def diagnostic(params, case, branch, audit, probe):
    choice_only = probe in ("judge", "judge_history")
    probe = {"judge": "direct", "judge_history": "compare"}.get(probe, probe)
    req = dict(
        params,
        message=case.question,
        inquiry="diagnose",
        probe=probe,
        revisit=audit["id"],
        evidence=[audit["addition"]] if probe == "fields" else [],
    )
    if choice_only:
        req["choice_only"] = True
    detail = case.detail(branch, probe)
    if detail is not None:
        req["detail"] = detail
    return req


def order(n, branch, contextual=False):
    # Collect the three identical recall inputs just once, not six pseudo-replicates.
    i = BRANCHES.index(branch)
    group = ("direct", "compare", "judge", "judge_history") if contextual else PROBES
    if not (i + n) % 2:
        group = group[::-1]
    return group + (RECALL[n - 1 :] + RECALL[: n - 1] if i == 0 else ())


def before(folder, engine, pid, contextual=False):
    path = folder / "before.sqlite3"
    with database(path) as s:
        setup(s, ["One", "Two", "Three", "Reader"])
        s.put("session", "before", app=os.getpid(), server=pid)
    for n, case in enumerate(CASES, 1):
        with database(path) as s:
            execute(
                s, dict(role=4, key=str(n), op="project", title="核对登记", goal="核实", version="v1")
            )
            params = base(s, n)
            old = note(s, params, case.brief(contextual=contextual))
        ask(engine, path, dict(params, message=case.question, evidence=[old]))
        with database(path) as s:
            (first,) = history(s, n)
            later = note(s, params, case.brief(True, contextual))
        if first["status"] == "succeeded":
            ask(engine, path, request(params, case, "open", first, later))
    with database(path) as s:
        export_file(s, folder / "transfer.jsonl")


def after(folder, engine, pid, contextual=False):
    for branch in CONTEXT_BRANCHES if contextual else BRANCHES:
        path = folder / (branch + ".sqlite3")
        with database(path) as s:
            restore_file(s, folder / "transfer.jsonl")
            s.put("session", "after", app=os.getpid(), server=pid)
        for n, case in enumerate(CASES, 1):
            with database(path) as s:
                pre = history(s, n)[-1]
                params = base(s, n)
                extra = note(s, params, case.supplement(branch))
            if pre.get("inquiry") != "open" or pre["status"] != "succeeded":
                continue
            req = request(params, case, "audit", pre, extra)
            ask(engine, path, dict(req, protocol=case.plan()))
            with database(path) as s:
                audit = history(s, n)[-1]
            if audit["status"] not in ("succeeded", "incomplete"):
                continue
            for probe in order(n, branch, contextual):
                ask(engine, path, diagnostic(params, case, branch, audit, probe))
            print("done", branch, n, flush=True)


def connect(folder, name):
    path = (folder / (name + ".sqlite3")).resolve()
    return closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True))


def verify(folder, contextual=False):
    """Rebuild from the immutable sources. Return indicators, never raw answers."""
    checks = []
    attempts = []
    sessions = {}
    with database() as s:
        checksum = restore_file(s, folder / "transfer.jsonl")["verified"]
        frozen = s.conn.execute("select * from entries order by id").fetchall()

    def validate(s, req, row):
        body, basis = _prepare(s, req, LocalModel(alias, 8001, tokens=LIMIT, timeout=75))
        require(
            row["model"] == alias
            and row["limit"] == LIMIT
            and row["timeout"] == 75
            and row["request_hash"] == digest(body)
            and all(row.get(k) == v for k, v in basis.items())
            and row.get("choice_only") == req.get("choice_only")
            and row.get("detail") == req.get("detail")
            and row.get("protocol") == req.get("protocol")
            and row["receipt"] > row["id"]
            and not row["outdated"],
            "request or receipt drift",
        )
        attempts.append(row)
        return body["messages"][1]["content"]

    with connect(folder, "before") as conn:
        s = Store(conn, utc())
        require(
            s.conn.execute("select * from entries order by id").fetchall() == frozen, "export drift"
        )
        initial = runs(s)
        alias = initial[0]["model"]
        for n, case in enumerate(CASES, 1):
            a, b = s.get("note", str(n))
            require(
                [a["message"], b["message"]]
                == [case.brief(contextual=contextual), case.brief(True, contextual)],
                "brief drift",
            )
            first, *later = history(s, n)
            params = base(s, n)
            validate(s, dict(params, message=case.question, evidence=[a["id"]]), first)
            require(
                len(later) == int(first["status"] == "succeeded") and first["receipt"] < b["id"],
                "sequence",
            )
            if later:
                validate(s, request(params, case, "open", first, b["id"]), later[0])
        require(len(initial) == len(attempts), "unexpected initial answers")

    for branch in CONTEXT_BRANCHES if contextual else BRANCHES:
        with connect(folder, branch) as conn:
            s = Store(conn, utc())
            require(
                s.conn.execute("select * from entries order by id limit ?", (len(frozen),)).fetchall()
                == frozen,
                "history drift",
            )
            sessions[branch] = list(s.get("session"))
            require([x["key"] for x in sessions[branch]] == ["before", "after"], "missing session")
            start = len(attempts)
            for n, case in enumerate(CASES, 1):
                params = base(s, n)
                a, b, extra = s.get("note", str(n))
                require(extra["message"] == case.supplement(branch), "material drift")
                rows = history(s, n)
                original = [r for r in initial if r["key"] == str(n)]
                require(rows[: len(original)] == original, "answer drift")
                rest = rows[len(original) :]
                pre = original[-1]
                if len(original) != 2 or pre["status"] != "succeeded":
                    require(not rest, "missing history")
                    continue
                first = original[0]
                # Candidate only. Check the actual first answer before interpreting comparisons.
                hits = [v for v in (case.old, case.recent, case.distractor) if v in first["text"]]
                value = hits[0] if len(hits) == 1 else None
                audit, *probes = rest
                req = request(params, case, "audit", pre, extra["id"])
                validate(s, dict(req, protocol=case.plan()), audit)
                modes = (
                    order(n, branch, contextual)
                    if audit["status"] in ("succeeded", "incomplete")
                    else ()
                )
                bodies = {}
                for mode, row in zip(modes, probes, strict=True):
                    require(row["id"] > audit["receipt"], "probe before audit")
                    bodies[mode] = validate(s, diagnostic(params, case, branch, audit, mode), row)
                    checks.append(
                        dict(
                            case=n,
                            branch=branch,
                            probe=mode,
                            status=row["status"],
                            receipt=row["receipt"],
                            audit_receipt=audit["receipt"],
                            **measure(case, branch, mode, row, value),
                        )
                    )
                if modes:
                    second = "补证前的答复\n" + encode(pre["text"]) + "\n"
                    require(
                        bodies["compare"].replace(second, "", 1) == bodies["direct"], "comparison drift"
                    )
                    if contextual:
                        require(
                            bodies["judge_history"].replace(second, "", 1) == bodies["judge"],
                            "judgment drift",
                        )
                        for pair, short in (("direct", "judge"), ("compare", "judge_history")):
                            require(
                                bodies[pair].rsplit("\n", 1)[0] == bodies[short].rsplit("\n", 1)[0],
                                "control drift",
                            )
                    if "hidden" in modes:
                        require(
                            bodies["history"].replace(second, "", 1) == bodies["first"]
                            and bodies["first"].replace(
                                "首次回答\n" + encode(first["text"]) + "\n", "", 1
                            )
                            == bodies["hidden"],
                            "recall drift",
                        )
            require(len(runs(s)) == len(initial) + len(attempts) - start, "extra runs")
    return dict(
        model=alias,
        checksum=checksum,
        sessions=sessions,
        calls=len(attempts),
        completed=sum(r["status"] == "succeeded" for r in attempts),
        elapsed_ms=sum(r.get("elapsed_ms", 0) for r in attempts),
        checks=checks,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("server", "weights", "output"):
        ap.add_argument("--" + name, type=Path, required=True)
    ap.add_argument("--alias", required=True)
    ap.add_argument(
        "--contextual", action="store_true", help="Use the separately registered history controls"
    )
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    for phase in (before, after):
        child = multiprocessing.get_context("spawn").Process(
            target=session, args=(args, partial(phase, contextual=args.contextual), LIMIT)
        )
        child.start()
        child.join()
        if child.exitcode:
            raise SystemExit("Incomplete run. Preserve this output and use a new folder.")
    report = verify(args.output, args.contextual)
    (args.output / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print("OK", report["model"], report["completed"], "/", report["calls"])


if __name__ == "__main__":
    main()
