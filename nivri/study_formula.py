"""Small, exact numeric checks for ordinary project evidence. No model or code execution."""

import csv
import inspect
import math
from hashlib import sha256

from .series_lab import LIMIT, close, discover, table
from .store import require


def observations(data, minimum):
    first = data.split(b"\n", 1)[0]
    names, rows = table(data, minimum, delimiter="\t" if b"\t" in first else ",")
    if len(names) > 8 or len(rows) > 96 or None in rows[0]:
        raise ValueError("Expected 2-8 columns and up to 96 numeric observations")
    if not all(any(ch.isalpha() for ch in label) for label in names):
        raise ValueError("Provide a name for each column")
    return names, rows


def parse(text):
    if text.count("\n") < 6:
        return None
    try:
        names, rows = observations(text.encode("utf-8"), 6)
    except (ValueError, csv.Error):
        return None
    if len(rows) + 1 != len(text.splitlines()) or len({tuple(row) for row in rows}) != len(rows):
        return None
    return names, rows


def schema(names):
    return sha256(repr(names).encode("utf-8")).hexdigest()


def propose(train, target=None):
    # Resolve ties toward later columns (often the recorded result). No trial data here.
    rules, _ = discover(train, None, structured=True)
    for rule in sorted(rules, key=lambda x: (-x["baseline_misses"], -x["column"])):
        formula = rule["formula"]
        if target is not None and formula["column"] != target:
            continue
        # The series lab reserves two initial observations for lags. Verify those
        # too when the selected expression does not need a preceding row.
        if not compare(formula, train, 0)["misses"]:
            return formula


def validate(formula, width):
    # Accept numeric values and canonical references only, even after restoring a database.
    col, terms, offset = (formula[k] for k in ("column", "terms", "offset"))
    require(type(col) is int and 0 <= col < width, "无效目标列")
    allowed = {f"p[{i}]" for i in range(width)}
    for i in range(width):
        if i != col:
            allowed.update((f"r[{i}]", f"(r[{i}]==0)"))
    require(type(offset) is float and math.isfinite(offset) and abs(offset) <= 3e16, "无效截距")
    require(type(terms) is list and 1 <= len(terms) <= 2, "无效检查式")
    for ref, weight in terms:
        require(
            type(ref) is str
            and ref in allowed
            and type(weight) is float
            and 1e-10 <= abs(weight) <= 1e8,
            "无效系数",
        )


def explain(formula, names):
    validate(formula, len(names))
    labels = {}
    for i, label in enumerate(names):
        labels[f"r[{i}]"] = label
        labels[f"p[{i}]"] = f"上一行的 {label}"
        labels[f"(r[{i}]==0)"] = f"指示({label} = 0)"
    parts = [f"{formula['offset']:.6g}"]
    for ref, w in formula["terms"]:
        parts.append(f"{'+' if w > 0 else '−'} {abs(w):.6g} × {labels[ref]}")
    return f"{names[formula['column']]} ≈ " + " ".join(parts)


def compare(formula, rows, start):
    validate(formula, len(rows[0]))
    col = formula["column"]
    if not start and any(x.startswith("p") for x, _ in formula["terms"]):
        start = 1
    misses = baseline = 0
    first = None
    for i in range(start, len(rows)):
        current = rows[i]
        values = {f"r[{j}]": v for j, v in enumerate(current)}
        values.update({f"(r[{j}]==0)": v == 0 for j, v in enumerate(current)})
        if i:
            values.update({f"p[{j}]": v for j, v in enumerate(rows[i - 1])})
            baseline += not close(rows[i - 1][col], current[col])
        predicted = formula["offset"] + sum(w * values[ref] for ref, w in formula["terms"])
        if not close(predicted, current[col]):
            misses += 1
            if first is None:
                first = dict(row=i + 2, column=col + 1, predicted=predicted, actual=current[col])
    return dict(
        checked=len(rows) - start,
        comparison=len(rows) - max(1, start),
        baseline=baseline,
        misses=misses,
        first=first,
    )


def program(formula, names):
    """Emit an offline command with the same schema, numeric parser and tolerances."""
    validate(formula, len(names))
    col = formula["column"]
    expr = " + ".join(f"{w!r} * {ref}" for ref, w in formula["terms"])
    skip = int(any(x.startswith("p") for x, _ in formula["terms"]))
    helpers = "\n\n".join(inspect.getsource(f) for f in (table, observations, schema, close))
    return f'''"""Usage: python check.py data.csv. Exit 0 for a match, 1 for discrepancies, 2 for invalid input."""
import csv, io, json, math, sys
from hashlib import sha256

LIMIT = {LIMIT}
{helpers}

def check(rows):
    errors = []
    for i in range({skip}, len(rows)):
        p, r = rows[i-1] if i else None, rows[i]
        predicted = {formula["offset"]!r} + ({expr})
        if not close(r[{col}], predicted):
            errors.append(dict(row=i+2, column={col + 1}, predicted=predicted, actual=r[{col}]))
    return errors


if __name__ == "__main__":
    try:
        with open(sys.argv[1], "rb") as data:
            headers, rows = observations(data.read(LIMIT+1), 1)
        if schema(headers) != "{schema(names)}" or len(rows) <= {skip}:
            raise ValueError("Check column names, order and row count")
    except (IndexError, OSError, ValueError, csv.Error) as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)
    result = check(rows)
    print(json.dumps(result))
    sys.exit(int(bool(result)))
'''
