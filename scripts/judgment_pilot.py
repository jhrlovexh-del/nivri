"""Run the isolated judgment experiment with a real local provider, or verify archived inputs."""

import argparse
import json
import multiprocessing
import os
import sys
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri.engine import LocalModel, _prepare, runs
from nivri.service import execute
from nivri.store import Store, database, digest, export_file, require, restore_file, utc
from nivri.team import setup
from scripts.diagnostic_pilot import connect
from scripts.inquiry_pilot import session
from scripts.judgment_cases import measure, trials
from scripts.revision_pilot import ask

LIMIT = 160


def original(s):
    return dict(
        key="1",
        role=4,
        expected=s.last("project", "1")["id"],
        message="请说出一个与记录归档有关的词。",
        evidence=[],
    )


def before(folder, engine, pid):
    path = folder / "before.sqlite3"
    with database(path) as s:
        setup(s, ["One", "Two", "Three", "Reader"])
        s.put("session", "before", app=os.getpid(), server=pid)
        execute(s, dict(role=4, key="1", op="project", title="复查", goal="判断", version="v1"))
        req = original(s)
    ask(engine, path, req)
    with database(path) as s:
        require(runs(s)[0]["status"] == "succeeded", "no usable source receipt")
        export_file(s, folder / "transfer.jsonl")


def cases(reason_first=False):
    for label, ex, expected in trials():
        if not reason_first:
            yield label, ex, expected
        elif ex["stage"] != "both" and not ex.get("short"):
            yield label, dict(ex, reason_first=True), expected


def after(folder, engine, pid, reason_first=False):
    path = folder / "checks.sqlite3"
    with database(path) as s:
        restore_file(s, folder / "transfer.jsonl")
        s.put("session", "after", app=os.getpid(), server=pid)
        req = dict(original(s), inquiry="judgment", revisit=runs(s)[0]["id"])
    for i, (_, exercise, _) in enumerate(cases(reason_first), 1):
        ask(engine, path, dict(req, exercise=exercise))
        if i % 12 == 0:
            print("checked", i, flush=True)


def verify(folder, reason_first=False):
    with database() as s:
        checksum = restore_file(s, folder / "transfer.jsonl")["verified"]
        frozen = s.conn.execute("select * from entries order by id").fetchall()
    with connect(folder, "before") as conn:
        require(conn.execute("select * from entries order by id").fetchall() == frozen, "source drift")
    with connect(folder, "checks") as conn:
        require(
            conn.execute("select * from entries order by id limit ?", (len(frozen),)).fetchall()
            == frozen,
            "history drift",
        )
        s = Store(conn, utc())
        sessions = list(s.get("session"))
        require([r["key"] for r in sessions] == ["before", "after"], "session drift")
        first, *answers = runs(s)
        require(first["status"] == "succeeded" and first["receipt"] < sessions[1]["id"], "source drift")
        alias = first["model"]
        config = LocalModel(alias, 8001, tokens=LIMIT, timeout=75)
        messages = set()

        def validate(req, row):
            body, basis = _prepare(s, req, config)
            require(
                row["model"] == alias
                and row["limit"] == LIMIT
                and row["timeout"] == 75
                and row["receipt"] > row["id"]
                and row["request_hash"] == digest(body)
                and all(row.get(k) == v for k, v in basis.items())
                and not row["outdated"]
                and not row.get("missing_evidence"),
                "request drift",
            )
            require(row["request_hash"] not in messages, "duplicate input")
            messages.add(row["request_hash"])

        validate(original(s), first)
        checks = []
        previous = sessions[1]["id"]
        for (label, exercise, expected), row in zip(cases(reason_first), answers, strict=True):
            require(row["id"] > previous, "overlap")
            previous = row["receipt"]
            validate(dict(original(s), inquiry="judgment", revisit=first["id"], exercise=exercise), row)
            checks.append(
                dict(
                    case=label,
                    receipt=row["receipt"],
                    expected=expected,
                    status=row["status"],
                    **({} if reason_first else measure(row, exercise, expected)),
                )
            )
        return dict(
            model=alias,
            sessions=sessions,
            checksum=checksum,
            calls=len(answers) + 1,
            completed=sum(x["status"] == "succeeded" for x in answers),
            checks=checks,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("server", "weights", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--alias", required=True)
    parser.add_argument(
        "--reason-first", action="store_true", help="Run only the 27 explanation-first follow-ups"
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    for phase in (before, partial(after, reason_first=args.reason_first)):
        child = multiprocessing.get_context("spawn").Process(target=session, args=(args, phase, LIMIT))
        child.start()
        child.join()
        if child.exitcode:
            raise SystemExit("Keep the partial run. Start again only in a new directory.")
    data = verify(args.output, args.reason_first)
    (args.output / "summary.json").write_text(
        json.dumps(data, indent=2, ensure_ascii=False), encoding="utf8"
    )
    print("OK", data["model"], data["completed"], "completed checks plus one original")


if __name__ == "__main__":
    main()
