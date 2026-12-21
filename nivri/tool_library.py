"""One owner-controlled local library per semantic contract."""

import argparse
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from . import workshop as w


@contextmanager
def library(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS versions(
            id INTEGER PRIMARY KEY, tool TEXT UNIQUE, report TEXT, state TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS trials(
            id INTEGER PRIMARY KEY, tool TEXT, suite TEXT, purpose TEXT, passed INTEGER)""")
        db.execute("CREATE TABLE IF NOT EXISTS inputs(key TEXT PRIMARY KEY)")
        yield db


def source(report):
    i = report["selected"]
    if report["image"] != w.IMAGE or type(i) is not int or not 0 <= i < len(report["history"]):
        raise ValueError("incompatible tool")
    code = report["history"][i]["source"]
    if not isinstance(code, str) or not code.strip():
        raise ValueError("missing source")
    return code


def candidates(db):
    for tool, raw in db.execute(
        "SELECT tool,report FROM versions WHERE state='ready' ORDER BY id DESC LIMIT 4"
    ).fetchall():
        report = json.loads(raw)
        if w.digest(source(report)) != tool:
            raise ValueError("tool changed")
        yield tool, report


def record(db, tool, rows, purpose, passed):
    db.execute(
        "INSERT INTO trials(tool,suite,purpose,passed) VALUES(?,?,?,?)",
        (tool, w.digest(rows), purpose, passed),
    )


def remember(db, rows):
    db.executemany("INSERT OR IGNORE INTO inputs VALUES(?)", [(w.digest(x),) for x, _ in rows])


def assess(db, rows, report=None):
    """Only independent assessments can change a version's eligibility."""
    rows = w.cases(rows)
    if report is not None:
        if db.execute("SELECT count(*) FROM versions WHERE state='ready'").fetchone()[0] >= 4:
            raise ValueError("disable a version before exceeding the four-tool review budget")
        code = source(report)
        tool = w.digest(code)
        if db.execute("SELECT 1 FROM versions WHERE tool=?", (tool,)).fetchone():
            raise ValueError("known version; challenge it or supply changed source")
        if w.check(code, w.cases(report["examples"])) is not None:
            raise ValueError("public examples failed")
        remember(db, report["examples"] + report["conjectures"])
        db.executemany(
            "INSERT OR IGNORE INTO inputs VALUES(?)", [(key,) for key in report.get("reuse_inputs", [])]
        )
        db.execute(
            "INSERT INTO versions(tool,report,state) VALUES(?,?,'ready')", (tool, w.pack(report))
        )
    if any(db.execute("SELECT 1 FROM inputs WHERE key=?", (w.digest(x),)).fetchone() for x, _ in rows):
        raise ValueError("assessment input already observed")
    checked = []
    for tool, version in candidates(db):
        passed = w.check(source(version), rows) is None
        checked.append(tool)
        record(db, tool, rows, "assessment", passed)
        if passed:
            remember(db, rows)
            return dict(selected=tool, disabled=checked[:-1])
        db.execute("UPDATE versions SET state='disabled' WHERE tool=?", (tool,))
    if not checked:
        raise ValueError("no eligible versions")
    remember(db, rows)
    return dict(selected=None, disabled=checked)


def select(db, examples):
    """Public observations may skip a version for this request, never retire it globally."""
    rows = w.cases(examples)
    remember(db, rows)
    for tool, report in candidates(db):
        passed = w.check(source(report), rows) is None
        record(db, tool, rows, "reuse", passed)
        if passed:
            return report
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("action", choices=["admit", "challenge", "list", "disable"])
    parser.add_argument("--artifact")
    parser.add_argument("--suite")
    parser.add_argument("--tool")
    args = parser.parse_args()
    with library(args.library) as db:
        if args.action == "list":
            result = db.execute("SELECT id,tool,state FROM versions ORDER BY id").fetchall()
        elif args.action == "disable":
            if (
                db.execute("UPDATE versions SET state='disabled' WHERE tool=?", (args.tool,)).rowcount
                != 1
            ):
                raise ValueError("unknown tool")
            result = dict(disabled=args.tool)
        else:
            if not args.suite or bool(args.artifact) != (args.action == "admit"):
                parser.error("supply a fresh suite, plus an artifact only for admission")
            result = assess(db, w.load(args.suite), w.load(args.artifact) if args.artifact else None)
    print(w.pack(result))
    return int(
        args.action in ("admit", "challenge")
        and (not result["selected"] or (args.action == "admit" and bool(result["disabled"])))
    )


if __name__ == "__main__":
    raise SystemExit(main())
