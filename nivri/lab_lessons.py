"""Shorten a verified recurrence. No model call, file execution or persistent skill grant."""

import json
import operator
from itertools import combinations

from . import bpsk, experiment_numbers, project_policy
from .mission_flow import Halt
from .store import digest, require

VERSION = "counterexamples-bpsk-v1"
FUNCTIONS = dict(
    zip(
        bpsk.comparison_space((-1, 1)),
        (operator.lt, operator.le, operator.gt, operator.ge),
        strict=True,
    )
)


def bit(expression, x):
    return int(FUNCTIONS[expression](x, 0))


def probes(wrong, correct):
    """Choose the smallest distinguishing test set on representatives of the three regions."""
    for size in (1, 2, 3):
        for subset in combinations((-1, 0, 1), size):
            if all(any(bit(bad, x) != bit(correct, x) for x in subset) for bad in wrong):
                return [[x, bit(correct, x)] for x in subset]
    raise ValueError("反例不足以区分候选")


def signals(protocol, observations=None):
    samples = observations.samples(protocol) if observations else bpsk.replay.samples(protocol)
    return [x for *_, x in samples]


def mismatch(expr, values):
    for x in [*values, *bpsk.PROBES]:
        y = bit(expr, x)
        if y != int(x >= 0):
            return bpsk.failed_decision(x, y)
    return ""


def extract(s, old, approval):
    """Only a primary observed failure and its approved replacement may teach a lesson."""
    events = list(s.get("mission_event", str(old["id"])))
    by_id = {e["id"]: e for e in events}
    observed = experiment_numbers.read(s, old, s.last("mission_end", str(old["id"])))
    values = signals(old["protocol"], observed)
    rejected = []
    roles = set()
    corrected = None
    for e in events:
        if e["action"] != "measurement":
            continue
        parent = by_id[e["parent"]]
        if parent["action"] == "response" and parent["stage"] == "编写算法":
            expr = json.loads(parent["text"])["expression"]
        elif parent["action"] == "synthesis":
            expr = parent["expression"]
        else:
            return None
        if expr not in FUNCTIONS or e["source"] != digest(bpsk.solver(expr)):
            return None
        expected = mismatch(expr, values)
        if expected:
            if e.get("failure") != expected or parent["action"] != "response" or "bits" in e:
                return None
            rejected.append(expr)
            roles.add(parent["role"])
        elif "bits" in e and "failure" not in e:
            corrected = expr
        else:
            return None
    if not rejected or not corrected:
        return None
    wrong = sorted(set(rejected))
    return dict(
        version=VERSION,
        origin=old["id"],
        seed=old["protocol"]["seed"],
        approval=approval["stamp"],
        wrong=wrong,
        correct=corrected,
        probes=probes(wrong, corrected),
        authors=sorted(roles),
        evidence=digest(events),
        source_kind="member" if "code" in approval["owners"] else "program",
    )


def available(s, old):
    return (
        old.get("delivery") == "bpsk"
        and not old.get("lesson")
        and not old.get("without_lesson")
        and not s.last("lab_stop", str(old["id"]))
    )


def recover(s, old, verify):
    end = s.last("mission_end", str(old["id"]))
    if not end or end["status"] != "delivered" or old.get("lesson"):
        return None
    try:
        return extract(s, old, verify(s, old, end))
    except (ValueError, KeyError, TypeError, IndexError, ArithmeticError, Halt):
        return None


def select(s, p, seats, spec, flow, verify):
    rows = [
        r
        for r in s.get("mission", p["key"])
        if r.get("delivery") == "bpsk" and r["project_id"] == p["id"]
    ]
    if any(row["protocol"]["seed"] == spec["seed"] for row in rows):
        return None
    for old in reversed(rows[-16:]):
        if old.get("flow") != flow or old["local_seats"] != seats or not available(s, old):
            continue
        candidate = recover(s, old, verify)
        if candidate:
            return candidate
    return None


def validate(s, run, verify, *, history):
    lesson = run.get("lesson")
    if not lesson:
        return
    old = s.by_id("mission", lesson["origin"])
    require(
        old
        and old["id"] < run["id"]
        and old["project_id"] == run["project_id"]
        and old["key"] == run["key"]
        and old["local_seats"] == run["local_seats"]
        and old.get("flow") == run["flow"]
        and old.get("delivery") == "bpsk"
        and not old.get("lesson")
        and not old.get("without_lesson")
        and old["protocol"]["seed"] != run["protocol"]["seed"]
        and (history or available(s, old))
        and lesson == recover(s, old, verify),
        "纠错依据已撤回或变更，不能继续。",
    )
    require(
        not any(
            r["id"] < run["id"]
            and r.get("delivery") == "bpsk"
            and r["project_id"] == run["project_id"]
            and r["protocol"]["seed"] == run["protocol"]["seed"]
            for r in s.get("mission", run["key"])
        ),
        "此组实验已用过该种子。",
    )


def compare(lesson, spec, expression, failure, *, observations=None):
    """Neither source slice nor candidate is a verdict. Require the real baseline measurement."""
    if expression not in FUNCTIONS:
        return dict(actual="unsupported", switch=False, repeated=False, checked=0, fixed=0, lost=0)
    values = signals(spec, observations)
    expected = mismatch(expression, values)
    if failure != expected:
        raise Halt("lab_mismatch")
    # Repeated artificial boundary probes are safety checks, never fresh gains.
    original, alternate = {}, {}
    candidate = lesson["correct"]
    for i, x in enumerate(values):
        gold = int(abs(x - 1) <= abs(x + 1))
        sample = (spec["seed"], i)
        original[sample] = bit(expression, x) == gold
        alternate[sample] = bit(candidate, x) == gold
    repeated = expression in lesson["wrong"] and any(
        bit(expression, x) != y for x, y in lesson["probes"]
    )
    approved = project_policy.can_promote(
        tuple(original),
        ((lesson["seed"], i) for i in range(len(values))),
        original,
        alternate,
        cost=0,  # Additional model calls only. Total wall time includes the comparison.
        cap=0,
        veto=bool(
            lesson["seed"] == spec["seed"] or not repeated or not failure or mismatch(candidate, values)
        ),
    )
    return dict(
        actual="failed" if failure else "passed",
        switch=approved,
        repeated=repeated,
        checked=len(values),
        fixed=sum(not original[k] and alternate[k] for k in original),
        lost=sum(original[k] and not alternate[k] for k in original),
        baseline_misses=sum(not a for a in original.values()),
        candidate_misses=sum(not a for a in alternate.values()),
        input_hash=digest(values),
        baseline=expression,
        candidate=candidate,
    )


def on_restore(s):
    for run in s.get("mission"):
        if available(s, run):
            s.put("lab_stop", str(run["id"]), reason="restore")
