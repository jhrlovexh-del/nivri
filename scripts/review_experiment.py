"""Compare a fixed audit with an isolated candidate. Retain every run including failures."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nivri.relation_plan import need, stamp  # noqa: E402
from nivri.relations import compare, summarize  # noqa: E402

CLOCK = time.perf_counter_ns


def run(task, method, truth=None):
    start = CLOCK()
    try:
        proc = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                "-X",
                "utf8",
                str(Path(__file__).with_name("inspect_relations.py")),
                task,
                method,
            ],
            capture_output=True,
            timeout=60,
            check=True,
        )
        completed = CLOCK()
        row = json.loads(proc.stdout)
        need(row["task"] == task and row["method"] == method and stamp(row["queries"]) == row["source"])
        if truth is None:
            return row
        need(row["queries"] == truth["queries"] and row["revision"] == truth["revision"])
        check = compare(truth["answers"], row["answers"])
        times = [row[key] for key in ("load_ns", "prepare_ns", "execute_ns")]
        rest = completed - start - sum(times)
        record = dict(
            method=method,
            quality=check,
            start_io_ns=rest,
            load_ns=times[0],
            prepare_ns=times[1],
            execute_ns=times[2],
            compute_ns=row.get("compute_ns"),
            answer=stamp(row["answers"]),
            program=row.get("program"),
            traversals=row.get("traversals"),
        )
        end = CLOCK()
        record.update(verify_ns=end - completed, total_ns=end - start)
        return record
    except (ValueError, KeyError, TypeError, subprocess.SubprocessError, OSError) as exc:
        if truth is None:
            raise ValueError("独立参考不可用，不开展比较") from exc
        return dict(method=method, error=type(exc).__name__, total_ns=CLOCK() - start)


def implementation():
    # Include the runner and the evaluator in the dependency identity, independent of checkout path.
    import hashlib

    root = Path(__file__).resolve().parents[1]
    paths = [
        "scripts/inspect_relations.py",
        "scripts/review_experiment.py",
        "nivri/relations.py",
        "nivri/relation_plan.py",
    ]
    return stamp({p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in paths})


def measure(task):
    started = CLOCK()
    fingerprint = implementation()
    truth = run(task, "oracle")
    frozen = stamp([truth["queries"], truth["answers"]])
    oracle_ns = CLOCK() - started
    pairs = []
    for first in ("baseline", "candidate", "candidate", "baseline"):
        order = (first, "candidate" if first == "baseline" else "baseline")
        results = {arm: run(task, arm, truth) for arm in order}
        pairs.append(dict(first=first, **results))
    need(fingerprint == implementation())
    return dict(
        version=1,
        implementation=fingerprint,
        task=task,
        revision=truth["revision"],
        frozen=frozen,
        questions=len(truth["queries"]),
        positives=sum(truth["answers"]),
        oracle_ns=oracle_ns,
        pairs=pairs,
        summary=summarize(pairs),
        wall_ns=CLOCK() - started,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=["pilot", "held", "integration", "rollback", "imports"])
    print(json.dumps(measure(parser.parse_args().task), ensure_ascii=True))
