"""Replay the restore defect on generated databases, without reading the owner's workspace."""

import hashlib
import inspect
import sqlite3
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter_ns

from . import store
from .store import database, digest, integer, require

ORIGINAL = "595ced71e13faae5bd5ec36e080866e32ab60aaffabd8bed1c076fcd78feaa93"
CHECKS = ("response", "unchanged", "retry", "reopened", "integrity", "outer_transaction")
QUERY = "select * from entries order by id"


def source_digest():
    package = Path(__file__).parent
    return digest(
        {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(package.glob("*.py"))}
    )


def fixture(seed, folder):
    integer(seed, 0, 999999999)
    source = folder / "backup"
    with database(now=datetime(2026, 1, 1, tzinfo=UTC)) as s:
        for i in range(3 + seed % 5):
            s.put("sample", str(i), text="example-" + digest([i, seed])[:12])
        checksum = store.export_file(s, source)["checksum"]
        original = s.conn.execute(QUERY).fetchall()
    body = source.read_bytes()
    lines = body.splitlines(keepends=True)
    # Only checksum, valid and occupied may inform selection of the extra check.
    inputs = {
        "checksum": body.replace(b"example-", b"changed-", 1),
        "valid": body,
        "occupied": body,
        "missing_footer": b"".join(lines[:-1]),
        "skipped_row": b"".join(lines[:1] + lines[2:]),
        "trailing": body + b"{}\n",
        "torn_record": b"".join(lines[:2]) + b"[3,",
        "early_rejection": b"null\n" + body,
        "duplicate_row": b"".join(lines[:2] + lines[1:]),
    }
    cases = [
        dict(name=k, digest=hashlib.sha256(v).hexdigest(), training=i < 3)
        for i, (k, v) in enumerate(inputs.items())
    ]
    history = inspect.getsource(store._restore_file).replace(
        "def _restore_file(", "def restore_file(", 1
    )
    require(hashlib.sha256(history.encode()).hexdigest() == ORIGINAL, "旧实现已变化，请重新核对基线")
    plan = dict(
        source="70d1920",
        baseline_sha256=ORIGINAL,
        source_digest=source_digest(),
        seed=seed,
        fixture="synthetic",
        cases=cases,
        checks=list(CHECKS),
        order="ABBA/BAAB",
        python=sys.version.split()[0],
        sqlite=sqlite3.sqlite_version,
    )
    return dict(plan, fingerprint=digest(plan)), inputs, original, checksum


def prepare(seed):
    with tempfile.TemporaryDirectory() as root:
        return fixture(seed, Path(root))[0]


def schedule(plan):
    for i, item in enumerate(plan["cases"]):
        order = ("original", "current") if (plan["seed"] + i) % 2 == 0 else ("current", "original")
        for implementation in (*order, *reversed(order)):
            yield item["name"], implementation


def measure(folder, index, name, implementation, content, original, checksum):
    db = folder / f"isolated-{index}.sqlite3"
    sample = folder / f"case-{index}"
    sample.write_bytes(content)
    restore = store._restore_file if implementation == "original" else store.restore_file
    with database(db) as s:
        if name == "occupied":
            s.put("sentinel", "before", text="keep")
        before = s.conn.execute(QUERY).fetchall()
        start = perf_counter_ns()
        try:
            result = restore(s, sample)
            response = name == "valid" and result["verified"] == checksum
        except ValueError:
            response = name != "valid"
        elapsed = perf_counter_ns() - start
        outer = s.conn.in_transaction
        now = s.conn.execute(QUERY).fetchall()
        unchanged = now == (original if name == "valid" else before)
        retry = True
        if name not in ("valid", "occupied"):
            try:
                retry = restore(s, folder / "backup")["verified"] == checksum
            except ValueError:
                retry = False
    with database(db) as s:
        reopened = s.conn.execute(QUERY).fetchall() == (before if name == "occupied" else original)
        integrity = s.conn.execute("pragma quick_check").fetchall() == [("ok",)]
    return dict(
        case=name,
        implementation=implementation,
        response=response,
        unchanged=unchanged,
        retry=retry,
        reopened=reopened,
        integrity=integrity,
        outer_transaction=outer,
        rows_after=len(now),
        elapsed_ns=elapsed,
    )


def passed(row, checks):
    return all(row[k] is True for k in checks)


def derive(training):
    """Cover missed unsafe results using the training observations only. Fixed order breaks ties."""
    missed = [r for r in training if r["response"] and not passed(r, CHECKS)]
    selected = ["response"]
    while missed:
        next_check = max(CHECKS, key=lambda k: sum(not r[k] for r in missed))
        selected.append(next_check)
        missed = [r for r in missed if r[next_check]]
    return selected


def score(plan, runs):
    require(
        digest({k: v for k, v in plan.items() if k != "fingerprint"}) == plan.get("fingerprint"),
        "方案已变更",
    )
    expected = list(schedule(plan))
    require([r["index"] for r in runs] == list(range(len(expected))), "不能用相同次序重复计数")
    require([(r["case"], r["implementation"]) for r in runs] == expected, "执行记录缺失或顺序有误")
    require(all(type(r[k]) is bool for r in runs for k in CHECKS), "检查项不完整")
    training = {item["name"] for item in plan["cases"] if item["training"]}
    rule = derive([r for r in runs if r["case"] in training])
    unique = {}
    stable = True
    regressions = set()
    failures = sum(r["error"] is not None for r in runs)
    for obs in runs:
        row = dict(obs, oracle=passed(obs, CHECKS))
        key = (obs["case"], obs["implementation"])
        old = unique.setdefault(key, row)
        stable &= all(old[k] == row[k] for k in (*CHECKS, "rows_after", "error"))
        if row["error"] is None and row["implementation"] == "current" and not row["oracle"]:
            regressions.add(row["case"])

    def misses(checks, held=False):
        return sum(
            passed(r, checks) != r["oracle"]
            for r in unique.values()
            if r["error"] is None and (not held or r["case"] not in training)
        )

    before = misses(["response"])
    after = misses(rule)
    seen = not unique["checksum", "original"]["oracle"] and unique["checksum", "current"]["oracle"]
    promote_to_review = (
        stable
        and not failures
        and not regressions
        and seen
        and before > after == 0
        and misses(["response"], True) > 0
    )
    return dict(
        rule=rule,
        misses_before=before,
        misses_after=after,
        held_out_misses_before=misses(["response"], True),
        held_out_misses_after=misses(rule, True),
        regressions=sorted(regressions),
        reproducible=stable,
        adopted=False,
        decision="review" if promote_to_review else "stop",
        distinct_pairs=len(unique),
        timed_calls=len(runs),
        failed_calls=failures,
    )


def replay(seed, fingerprint):
    with tempfile.TemporaryDirectory() as root:
        folder = Path(root)
        plan, inputs, original, checksum = fixture(seed, folder)
        require(plan["fingerprint"] == fingerprint, "环境、样本、工具或规则已变更，请重新固定")
        training = {case["name"] for case in plan["cases"] if case["training"]}
        runs = []
        rule = None
        for index, (name, method) in enumerate(schedule(plan)):
            if name not in training and rule is None:
                rule = derive(runs)
            start = perf_counter_ns()
            error = None
            try:
                row = measure(folder, index, name, method, inputs[name], original, checksum)
            except (OSError, sqlite3.Error, ValueError) as exc:
                error = type(exc).__name__
                row = dict(
                    case=name,
                    implementation=method,
                    rows_after=None,
                    elapsed_ns=None,
                    **dict.fromkeys(CHECKS, False),
                )
            runs.append(
                dict(
                    row,
                    index=index,
                    error=error,
                    oracle=passed(row, CHECKS),
                    total_ns=perf_counter_ns() - start,
                )
            )
        result = score(plan, runs)
        require(
            rule == result["rule"] and source_digest() == plan["source_digest"],
            "试验期间工具或选择规则有变",
        )
        return dict(plan=plan, runs=runs, **result)
