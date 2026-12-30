"""An executable method, a contrary observation and a private, ungraded derivation."""

import operator
import re
import unicodedata
from fractions import Fraction

from . import table_plan, table_replay
from .store import digest, fields, require


def normalize(text):
    return "".join(x for x in unicodedata.normalize("NFKC", text).casefold() if x.isalnum())


def fingerprint(text):
    return digest(normalize(text))


def outcomes(run, sample):
    if run["delivery"] == "bpsk":
        data = sample["data"]
        return {
            str(i): Fraction(
                data["tie"] if not x else int(abs(x - data["one"]) < abs(x - data["zero"]))
            )
            for i, x in enumerate(data["received"], 1)
        }
    source = table_plan.prepare(run["goal"], sample["data"])
    node, _ = source.questions[sample["topic"]]
    return dict(zip(source.labels, table_plan.certify(source, node), strict=True))


def apply(run, sample, rule):
    # Only the same closed grammar that is used by the product may execute.
    if run["delivery"] == "bpsk":
        parts = re.fullmatch(r"x(<=|>=|<|>)0(?:\.0+)?", rule)
        if not parts:
            return []
        fn = {"<=": operator.le, ">=": operator.ge, "<": operator.lt, ">": operator.gt}[parts[1]]
        return [int(fn(x, 0)) for x in sample["data"]["received"]]
    _, _, columns = table_replay.sheet(sample["data"])
    node = table_replay.expression(rule, columns)
    return table_replay.series(node, columns, {})


def assess(run, public, hidden, proof, result):
    require(
        type(proof) is dict and set(proof) == {"rule", "index", "witness", "derivation"},
        "请写出规则、推导和反例。",
    )
    fields(proof, "rule index witness derivation")
    require(
        len(proof["rule"]) <= 220
        and len(proof["witness"]) <= 80
        and len(proof["index"]) <= 12
        and normalize(proof["derivation"]),
        "请写下自己的解题依据。",
    )
    values = outcomes(run, public)
    other = outcomes(run, hidden)
    # A counterexample has to refute the claim that every row gives the very first result.
    row = proof["index"].strip()
    try:
        witness = (
            Fraction(proof["witness"].strip().replace("−", "-"))
            if re.fullmatch(
                r"[+\-−]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+|[0-9]+/[1-9][0-9]*)", proof["witness"].strip()
            )
            else None
        )
    except (ArithmeticError, ValueError):
        witness = None
    valid = row in values and values[row] == witness and values[row] != next(iter(values.values()))
    rule = (
        re.sub(r"\s+", "", proof["rule"])
        .replace("−", "-")
        .replace("÷", "/")
        .replace("×", "*")
        .replace("≤", "<=")
        .replace("≥", ">=")
    )
    try:
        passes = apply(run, public, rule) == list(values.values()) and apply(run, hidden, rule) == list(
            other.values()
        )
    except (ArithmeticError, ValueError):
        passes = False
    result["checks"] = dict(rule=passes, witness=valid, derivation="unreviewed")
    result["missed"].extend(k for k, passed in (("rule", passes), ("witness", valid)) if not passed)
    result["correct"] = not result["missed"]
    return bool(passes and valid and result["correct"])
