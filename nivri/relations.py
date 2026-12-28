"""Reusable evidence for a bounded experiment, independent of the project database."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .relation_plan import compile_plan, need, stamp, validate


def isolated(data, plan):
    validate(data)
    raw = json.dumps([data, plan], separators=(",", ":")).encode()
    need(len(raw) <= 1_000_000)
    worker = Path(__file__).with_name("relation_plan.py").resolve()
    # Pass opaque indices to fixed Python only. No repository paths, credentials or external code.
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    with tempfile.TemporaryDirectory() as root:
        try:
            p = subprocess.run(
                [
                    getattr(sys, "_base_executable", None) or sys.executable,
                    "-I",
                    "-B",
                    "-S",
                    "-X",
                    "utf8",
                    str(worker),
                ],
                env=env,
                cwd=root,
                input=raw,
                capture_output=True,
                check=True,
                timeout=8,
            )
            result = json.loads(p.stdout)
            need(
                result["program"] == stamp(plan)
                and len(result["results"]) == len(data["queries"])
                and all(type(x) is bool for x in result["results"])
            )
            return result
        except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError) as exc:
            raise ValueError("未能隔离验证，保留原流程") from exc


def compare(expected, actual):
    need(type(expected) is list and type(actual) is list and len(expected) == len(actual) > 0)
    need(all(type(v) is bool for v in expected + actual))
    wrong = [i for i, (a, b) in enumerate(zip(expected, actual)) if a != b]
    return dict(
        checked=len(actual),
        false_positive=[i for i in wrong if actual[i]],
        missed=[i for i in wrong if not actual[i]],
        state="stop" if wrong else "pending",
    )


def rehearse(data):
    plan = compile_plan(data)
    return dict(plan=plan, **isolated(data, plan))


def summarize(pairs):
    import statistics

    totals = [sum(p[k]["total_ns"] for p in pairs) for k in ("baseline", "candidate")]
    diffs = [(p["baseline"]["total_ns"] - p["candidate"]["total_ns"]) for p in pairs]
    failed = sum(
        1
        for p in pairs
        for k in ("baseline", "candidate")
        if p[k].get("quality", {}).get("state") != "pending"
    )
    stable = len({p["candidate"].get("program") for p in pairs}) == 1
    verdict = (
        "stop"
        if failed
        or not stable
        or sum(x > 0 for x in diffs) < 3
        or min(sum(diffs), statistics.median(diffs)) <= 0
        else "recheck"
    )
    return dict(
        total_ns=totals,
        saved_ns=diffs,
        median_ns=statistics.median(diffs),
        failed=failed,
        verdict=verdict,
    )
