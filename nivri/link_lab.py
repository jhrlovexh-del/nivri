"""Induce a read-only composite key from unordered, differently encoded evidence.

Programs contain column names, constrained operations and training commitments.
No input supplies Python, file names, destinations or actions.
"""

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from fractions import Fraction


def _require(ok):
    if not ok:
        raise ValueError("证据不足、数据格式有误或对应关系不唯一")


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def stamp(value):
    return _sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def _columns(rows, partial=False):
    _require(type(rows) is list and 1 <= len(rows) <= 256 and type(rows[0]) is dict)
    names = sorted(rows[0])
    _require(
        1 <= len(names) <= 16 and all(re.fullmatch("[a-zA-Z_][a-zA-Z_0-9]{0,39}", k) for k in names)
    )
    for row in rows:
        _require(type(row) is dict and sorted(row) == names)
        for value in row.values():
            if partial and value is None:
                continue
            _require(
                (type(value) is str and value.strip() and len(value) <= 65536)
                or (type(value) is int and abs(value) <= 10**14)
            )
    _require(
        all(len({type(row[name]) for row in rows if row[name] is not None}) <= 1 for name in names)
    )
    return names


def _apply(expr, value):
    if expr == ["copy"]:
        return value
    if expr == ["sha256"]:
        _require(type(value) is str)
        return _sha(value)
    if expr == ["json", "sha256"]:
        return stamp(value)
    _require(type(expr) is list and len(expr) == 3 and expr[0] == "scale" and type(value) is int)
    top, bottom = expr[1:]
    _require(all(type(n) is int and 0 < n <= 10**9 for n in (top, bottom)))
    _require(value * top % bottom == 0)
    return value * top // bottom


def _expressions(values, targets):
    yield ["copy"]
    if type(targets[0]) is str:
        yield ["json", "sha256"]
        if type(values[0]) is str:
            yield ["sha256"]
    elif type(values[0]) is int:
        # Learn the exact conversion factor from a scale-invariant ordering.
        # A positive scale preserves ranks even if rows were shuffled.
        x = max(values, key=abs)
        if x:
            factor = Fraction(max(targets, key=abs), x)
            if 0 < factor != 1 and max(factor.numerator, factor.denominator) <= 10**9:
                yield ["scale", factor.numerator, factor.denominator]


def _fit(source, targets, allowed):
    options = []
    expected = Counter(targets)
    _require(len(expected) >= 3)
    for name, values in source.items():
        for expr in _expressions(values, targets):
            if allowed is not None and expr not in allowed:
                continue
            try:
                output = Counter(_apply(expr, v) for v in values)
            except ValueError:
                continue
            if output == expected:
                options.append([name, expr])
    _require(len(options) == 1)
    return options[0]


def _validate(plan):
    _require(type(plan) is dict and set(plan) == {"id", "rules", "seen", "parent", "schema"})
    _require(plan["id"] == stamp({k: v for k, v in plan.items() if k != "id"}))
    _require(type(plan["rules"]) is dict and 1 <= len(plan["rules"]) <= 16)
    _require(type(plan["seen"]) is list and len(plan["seen"]) <= 17408)
    _require(all(type(v) is str and re.fullmatch(r"[a-f0-9]{64}", v) for v in plan["seen"]))
    _require(plan["parent"] is None or re.fullmatch(r"[a-f0-9]{64}", plan["parent"]))
    _require(type(plan["schema"]) is list and len(plan["schema"]) == 2)


def _identity(rows):
    # Do not accept a training column of row identifiers again under another name.
    values = {
        stamp(v)
        for name in rows[0]
        if len({r[name] for r in rows}) == len(rows)
        for v in (r[name] for r in rows)
    }

    return values or {_row_id(row) for row in rows}


def _row_id(row):
    return stamp(sorted(stamp(v) for v in row.values()))


def _overlap(seen, rows):
    for row in rows:
        values = [stamp(v) for v in row.values()]
        _require(stamp(sorted(values)) not in seen and seen.isdisjoint(values))


def discover(observed, records, parent=None):
    """Infer every witness. Ambiguous or unexplained targets stop discovery."""
    a, b = _columns(observed), _columns(records)
    _require(len(observed) == len(records) >= 3)
    allowed = None
    seen = set()
    if parent is not None:
        _validate(parent)
        allowed = [expr for _, expr in parent["rules"].values()]
        seen.update(parent["seen"])
        _overlap(seen, observed)
        _overlap(seen, records)
    source = {name: [r[name] for r in observed] for name in a}
    rules = {name: _fit(source, [r[name] for r in records], allowed) for name in b}
    seen.update(_identity(observed))
    seen.update(_identity(records))
    plan = dict(rules=rules, schema=[a, b], seen=sorted(seen), parent=parent["id"] if parent else None)
    plan["id"] = stamp(plan)
    result = _match(plan, observed, records, training=True)
    _require(None not in result["links"] and not result["unused"])
    return plan


def _keys(plan, observed, records, training=False, partial=False):
    _validate(plan)
    a, b = _columns(observed, partial), _columns(records, partial)
    _require(plan["schema"] == [a, b] and sorted(plan["rules"]) == b)
    if not training:
        seen = set(plan["seen"])
        _overlap(seen, observed)
        _overlap(seen, records)
    rules = [plan["rules"][name] for name in b]
    _require(all(type(r) is list and len(r) == 2 and r[0] in a for r in rules))
    expected = [
        tuple(
            None if partial and row[name] is None else _apply(expr, row[name]) for name, expr in rules
        )
        for row in observed
    ]
    actual = [tuple(row[name] for name in b) for row in records]
    return expected, actual, b


def check(plan, observed, records, policy=None):
    if policy is None:
        return _match(plan, observed, records, training=False)
    if __package__:
        from .witnesses import examine
    else:
        from pathlib import Path

        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from witnesses import examine
    keys = _keys(plan, observed, records, partial=True)
    result = examine(plan, policy, keys, observed)
    result["policy"] = stamp([plan["id"], policy])
    return result


def _match(plan, observed, records, *, training):
    expected, actual, names = _keys(plan, observed, records, training)
    positions = defaultdict(list)
    for i, key in enumerate(actual):
        positions[key].append(i)
    count = Counter(expected)
    links = []
    issues = []
    for key in expected:
        hits = positions.get(key, [])
        if len(hits) > 1 or count[key] > 1:
            links.append(None)
            issues.append(["ambiguous"])
        elif hits:
            links.append(hits[0])
            issues.append([])
        else:
            links.append(None)
            # Give a field-level hypothesis only when the nearest record is unique.
            diffs = [[name for name, x, y in zip(names, key, other) if x != y] for other in actual]
            size = min(map(len, diffs))
            closest = [diff for diff in diffs if len(diff) == size]
            issues.append(closest[0] if len(closest) == 1 else ["unmatched"])
    used = set(links)
    return dict(
        conflicts=[
            dict(
                observed=[i for i, k in enumerate(expected) if k == key], records=positions.get(key, [])
            )
            for key in dict.fromkeys(expected)
            if count[key] > 1 or len(positions.get(key, [])) > 1
        ],
        links=links,
        issues=issues,
        unused=[i for i in range(len(records)) if i not in used],
    )


def worker():
    raw = sys.stdin.buffer.read(4_000_001)
    _require(len(raw) <= 4_000_000)
    data = json.loads(raw.decode())
    _require(set(data) in ({"plan", "observed", "records"}, {"plan", "observed", "records", "policy"}))
    result = check(**data)
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    try:
        worker()
    except (KeyError, ValueError, TypeError, RecursionError, OverflowError):
        sys.exit(2)
