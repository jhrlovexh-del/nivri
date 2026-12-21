"""Local snapshot observer. A workspace is an explicit shared evidence boundary."""

import argparse
import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from . import fieldwork as field
from . import priority
from . import workshop as w
from .provider import LocalModel


def catalog(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY, project TEXT NOT NULL, snapshot TEXT NOT NULL, docs TEXT NOT NULL,
            state TEXT NOT NULL, started REAL NOT NULL, summary TEXT,
            UNIQUE(project,snapshot,docs)
        );
        CREATE TABLE IF NOT EXISTS tools (
            run INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL, state TEXT NOT NULL,
            artifact TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS inputs (key TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS refutations (key TEXT PRIMARY KEY, run INTEGER NOT NULL);
    """)


def transferable(db):
    seen = set()
    for mark, body in db.execute(
        "SELECT fingerprint,artifact FROM tools WHERE state='ready' ORDER BY run DESC"
    ):
        item = json.loads(body)
        if w.digest(item) != mark:
            raise ValueError("stored tool changed")
        source = w.digest(field.validated_source(item))
        if source in seen:
            continue
        yield item
        seen.add(source)
        if len(seen) >= 3:
            break


def reuse(raw, tools, adaptations=None):
    names, rows = field.table(raw)
    if not tools:
        return None
    choices = field.discover(names, rows)
    for selection, allocation in priority.agenda(names, rows, choices):
        cases = field.diverse(field.examples(names, rows, selection), 12)
        for item in tools:
            source = field.validated_source(item)
            errors = list(w.discrepancies(source, cases))
            if errors:
                if adaptations is None or any("input" not in err for err in errors):
                    continue
                failed = {err["input"] for err in errors}
                matched = [y for x, y in cases if x not in failed]
                key = w.digest(selection)
                if (
                    2 * len(matched) >= len(cases)
                    and len(set(matched)) >= 3
                    and len(matched) > adaptations.get(key, {}).get("matched", 0)
                ):
                    adaptations[key] = dict(
                        parent=w.digest(item),
                        source=source,
                        matched=len(matched),
                        tested=len(cases),
                        suite=w.digest(cases),
                        case=[errors[0]["input"], errors[0]["expected"]],
                    )
                continue
            candidate = dict(item)
            del candidate["field_check"]
            candidate.update(
                reused_from=w.digest(item),
                calls=0,
                diagnosis_calls=0,
                seconds=None,
                reuse_inputs=sorted(
                    {w.digest(x) for x, _ in cases} | set(candidate.get("reuse_inputs", []))
                ),
            )
            return dict(
                snapshot=hashlib.sha256(raw).hexdigest(),
                opportunities=len(choices),
                attempts=[
                    dict(selection=selection, evidence=[], tool=candidate, allocation=allocation)
                ],
                stop="candidate ready",
            )
    return None


def write(path, value):
    with path.open("x", encoding="utf8") as stream:
        stream.write(w.pack(value))


def phase(directory):
    try:
        with (directory / "progress.jsonl").open("rb") as stream:
            lines = stream.read(16384).splitlines()
        for line in reversed(lines):
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if isinstance(event, dict) and event.get("step") in (
                "compare",
                "reuse",
                "predict",
                "generate",
                "execute",
                "diagnose",
                "judge",
            ):
                return {k: event[k] for k in ("step", "attempt", "elapsed") if k in event}
    except OSError:
        pass
    return None


def changes(db, directory, run, opened):
    """Compare only the open partition to the last accepted scope for this project."""
    row = db.execute(
        """
        SELECT t.run,t.fingerprint,t.artifact FROM tools t JOIN runs r ON t.run=r.id
        WHERE r.project=(SELECT project FROM runs WHERE id=?) AND t.state='ready'
        ORDER BY t.run DESC LIMIT 1
        """,
        (run,),
    ).fetchone()
    if not row:
        return None
    previous, mark, body = row
    tool = json.loads(body)
    if w.digest(tool) != mark:
        raise ValueError("stored tool changed")
    source = field.validated_source(tool)
    scope = tool["field_check"]
    sel = scope["selection"]
    names, rows = field.table(opened)
    report = dict(baseline=previous, fields=[sel["input"], sel["output"]])
    if not set(report["fields"]).issubset(names):
        return dict(report, state="fields_missing")
    folder = directory.parent / str(previous)
    try:
        study = w.load(folder / "study.json")
        if w.digest(study) != scope["record"]:
            raise ValueError("study changed")
        before = {}
        for name, key in (("open", "snapshot"), ("sealed", "commitment")):
            blob = field.blob(folder / (name + ".csv"))
            if hashlib.sha256(blob).hexdigest() != study[key]:
                raise ValueError("previous partition changed")
            columns, old = field.table(blob)
            for x, y in field.examples(columns, old, sel):
                before.setdefault(x, set()).add(y)
    except (OSError, ValueError, KeyError):
        return dict(report, state="baseline_unavailable")
    present = set(field.examples(names, rows, sel))
    if len(dict(present)) != len(present):
        return dict(report, state="conflicting_observations")
    if not present:
        return dict(report, state="no_comparable_values")
    delta = [p for p in present if p[1] not in before.get(p[0], ())]
    delta.sort(key=lambda p: (p[0] not in before, w.digest(p)))
    panel = delta[:64]
    errors = list(w.discrepancies(source, panel))
    state = "consistent" if panel else "no_new_pairs"
    if any("actual" not in e for e in errors):
        state = "execution_inconclusive"
    elif errors:
        state = "disagreement"
    failed = {e["input"] for e in errors if "input" in e}
    return dict(
        report,
        suite=w.digest(panel),
        distinct_matches=len({y for x, y in panel if x not in failed}),
        state=state,
        changed=sum(x in before for x, _ in delta),
        new=sum(x not in before for x, _ in delta),
        scheduled=len(panel),
        disagreements=sum("actual" in e for e in errors),
        evidence=[
            dict(
                key=e["input"],
                recorded=e["expected"],
                predicted=e["actual"],
                previously=sorted(before.get(e["input"], set()))[:3],
            )
            for e in errors
            if "actual" in e
        ],
    )


def process(db, directory, run, raw, docs):
    start = time.monotonic()

    def progress(step, attempt=1):
        with (directory / "progress.jsonl").open("a", encoding="utf8") as stream:
            stream.write(
                w.pack(dict(step=step, attempt=attempt, elapsed=round(time.monotonic() - start, 2)))
                + "\n"
            )

    manifest = field.partition(raw, directory)
    opened = field.blob(directory / "open.csv")
    progress("compare")
    delta = changes(db, directory, run, opened)
    details = {}
    focus = None
    adaptations = {}
    if delta:
        write(directory / "changes.json", delta)
        details = dict(
            change={k: v for k, v in delta.items() if k != "evidence"}, change_digest=w.digest(delta)
        )
        if delta["state"] == "disagreement" and not delta["changed"]:
            focus = delta
        elif delta["state"] not in ("consistent", "no_new_pairs") or delta["changed"]:
            return dict(state="needs_review", reused=False, **details)
    progress("reuse")
    if focus:
        report = None
        source = json.loads(
            db.execute(
                "SELECT artifact FROM tools WHERE run=? AND state='ready'", (delta["baseline"],)
            ).fetchone()[0]
        )
        mismatch = delta["evidence"][0]
        matched = delta["scheduled"] - delta["disagreements"]
        if 2 * matched < delta["scheduled"] or delta["distinct_matches"] < 3:
            return dict(state="needs_review", reused=False, **details)
        else:
            focus = dict(
                delta,
                seed=dict(
                    source=field.validated_source(source),
                    parent=w.digest(source),
                    matched=matched,
                    tested=delta["scheduled"],
                    suite=delta["suite"],
                    case=[mismatch["key"], mismatch["recorded"]],
                ),
            )
    else:
        report = reuse(opened, list(transferable(db)), adaptations)
    if report is None:
        model = LocalModel.configured()
        if not model and focus:
            return dict(state="needs_review", reused=False, **details)
        if not model:
            raise ValueError("no verified match and no configured local model")
        negative = {
            key for (key,) in db.execute("SELECT key FROM refutations WHERE run>=?", (run - 10,))
        }
        report = field.research(
            opened,
            docs,
            model,
            negative=negative,
            progress=progress,
            adaptations=adaptations,
            focus=focus,
        )
        for entry in report["attempts"]:
            predictions = entry.get("predictions", [])
            if len(predictions) == 2 and all(
                row["predicted"] is not None and row["predicted"] != row["observed"]
                for row in predictions
            ):
                db.execute(
                    "INSERT OR REPLACE INTO refutations VALUES(?,?)", (entry["evidence_key"], run)
                )
    report.update(commitment=manifest["sealed"], references=hashlib.sha256(docs).hexdigest())
    if field.blob(directory / "open.csv") != opened:
        raise ValueError("snapshot changed during execution")
    write(directory / "study.json", report)
    mark = w.digest(report)
    result = dict(study=mark, state="no_candidate", reused=False, **details)
    if report["stop"] != "candidate ready":
        return result
    item = report["attempts"][-1]
    tool = item["tool"]
    selection = item["selection"]
    result["reused"] = "reused_from" in tool
    if not result["reused"] and tool["history"][0].get("parent"):
        result["adapted_from"] = tool["history"][0]["parent"]
    progress("judge")
    sealed = field.blob(directory / "sealed.csv")
    if hashlib.sha256(sealed).hexdigest() != report["commitment"]:
        raise ValueError("sealed data changed")
    for (body,) in db.execute("SELECT artifact FROM tools WHERE state='disabled'"):
        if field.validated_source(json.loads(body)) == tool["history"][tool["selected"]]["source"]:
            return dict(result, state="disabled")
    prior = {key for (key,) in db.execute("SELECT key FROM inputs")}
    try:
        receipt = field.verify(opened, sealed, report, exclude=prior, extended=True)
    except ValueError as exc:
        if str(exc) != "contradictory unseen evidence":
            raise
        return dict(result, state="conflicting_evidence")
    result.update(receipt=receipt, state="accepted" if receipt["passed"] else "unverified")
    if receipt["passed"] and focus and not receipt.get("parent_misses"):
        return dict(result, state="no_confirmed_gain")
    if receipt["passed"]:
        artifact = dict(tool, field_check=dict(receipt=receipt, selection=selection, record=mark))
        write(directory / "checker.json", artifact)
        db.execute(
            "INSERT INTO tools VALUES(?,?,'ready',?)", (run, w.digest(artifact), w.pack(artifact))
        )
    return result


def observe(workspace, project, snapshot, reference):
    if not project.strip() or len(project) > 120:
        raise ValueError("a short local project identifier is required")
    raw, docs = field.blob(snapshot), field.blob(reference)
    _, rows = field.table(raw)
    key = (project, hashlib.sha256(raw).hexdigest(), hashlib.sha256(docs).hexdigest())
    workspace.mkdir(exist_ok=True)
    with closing(sqlite3.connect(workspace / "history.db")) as db:
        catalog(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT id,state FROM runs WHERE project=? AND snapshot=? AND docs=?", key
            ).fetchone()
            if existing:
                return dict(state="unchanged", run=existing[0], previous=existing[1])
            if db.execute("SELECT 1 FROM runs WHERE state='running'").fetchone():
                raise ValueError("workspace busy or interrupted")
            run = db.execute(
                "INSERT INTO runs(project,snapshot,docs,state,started) VALUES(?,?,?,'running',?)",
                (*key, time.time()),
            ).lastrowid
        try:
            start = time.monotonic()
            with db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("SELECT state FROM runs WHERE id=?", (run,)).fetchone() != ("running",):
                    raise ValueError("run is no longer active")
                summary = process(db, workspace / str(run), run, raw, docs)
                keys = {w.digest(x) for row in rows for x in row if x and len(x) <= 96}
                db.executemany("INSERT OR IGNORE INTO inputs VALUES(?)", ((key,) for key in keys))
                summary.update(run=run, seconds=time.monotonic() - start)
                db.execute(
                    "UPDATE runs SET state=?,summary=? WHERE id=?",
                    (summary["state"], w.pack(summary), run),
                )
            return summary
        except BaseException:
            with db:
                db.execute("UPDATE runs SET state='interrupted' WHERE id=? AND state='running'", (run,))
            raise


def manage(workspace, action, run):
    path = workspace / "history.db"
    if not path.is_file():
        raise ValueError("unknown workspace")
    with closing(sqlite3.connect(path)) as db, db:
        if action == "status":
            return [
                dict(run=i, state=state, tool=tool, last_phase=phase(workspace / str(i)))
                for i, state, tool in db.execute(
                    "SELECT runs.id,runs.state,tools.state FROM runs LEFT JOIN tools ON runs.id=tools.run ORDER BY id DESC LIMIT 30"
                )
            ]
        db.execute("BEGIN IMMEDIATE")
        if action == "disable":
            row = db.execute("SELECT artifact FROM tools WHERE run=?", (run,)).fetchone()
            if not row:
                raise ValueError("unknown tool")
            source = field.validated_source(json.loads(row[0]))
            affected = [
                i
                for i, raw in db.execute("SELECT run,artifact FROM tools WHERE state='ready'")
                if field.validated_source(json.loads(raw)) == source
            ]
            db.executemany("UPDATE tools SET state='disabled' WHERE run=?", [(i,) for i in affected])
            return dict(disabled=affected)
        if (
            action != "abandon"
            or db.execute(
                "UPDATE runs SET state='interrupted' WHERE id=? AND state='running'", (run,)
            ).rowcount
            != 1
        ):
            raise ValueError("no interrupted reservation")
        return dict(interrupted=run)


def watch(workspace, project, snapshot, reference, polls, interval, budget):
    if not 1 <= polls <= 2880 or not 1 <= interval <= 3600 or not 1 <= budget <= 10:
        raise ValueError("invalid monitoring budget")
    paths = [Path(p).resolve(strict=True) for p in (snapshot, reference)]
    for turn in range(polls):
        if turn:
            time.sleep(interval)
        if any(p.resolve(strict=True) != p or not p.is_file() for p in paths):
            raise ValueError("source path changed")
        summary = observe(workspace, project, *paths)
        if summary["state"] != "unchanged":
            budget -= 1
        if not turn or summary["state"] != "unchanged":
            yield summary
        if not budget:
            break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path)
    cmds = parser.add_subparsers(dest="action", required=True)
    start = cmds.add_parser("watch")
    start.add_argument("project")
    start.add_argument("snapshot")
    start.add_argument("reference")
    start.add_argument("--polls", type=int, default=1)
    start.add_argument("--interval", type=int, default=30)
    start.add_argument("--budget", type=int, default=1)
    cmds.add_parser("status")
    for action in ("disable", "abandon"):
        cmds.add_parser(action).add_argument("run", type=int)
    args = parser.parse_args()
    if args.action != "watch":
        print(w.pack(manage(args.workspace, args.action, getattr(args, "run", None))))
        return 0
    failed = False
    for record in watch(
        args.workspace,
        args.project,
        args.snapshot,
        args.reference,
        args.polls,
        args.interval,
        args.budget,
    ):
        print(w.pack(record), flush=True)
        if record.get("previous", record["state"]) != "accepted":
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
