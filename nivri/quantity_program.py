"""Finite arithmetic synthesis. No user expressions, files, plugins or generated Python."""

import itertools
import json
import sys

BOUND = 10**9
INVALID = -1
OPS = ("+", "-", "*", "//", "exact", "min", "max")


def programs():
    # Distinct leaves, at most two binary operators. Keep both orders where meaningful.
    atoms = ("A", "B", "1")
    yield from atoms
    for size in (2, 3):
        for a, b, *tail in itertools.permutations(atoms, size):
            for op in OPS:
                if a > b and op in ("+", "*", "min", "max"):
                    continue
                pair = [op, a, b]
                if not tail:
                    yield pair
                else:
                    for outer in OPS:
                        yield [outer, pair, tail[0]]
                        if outer in ("-", "//", "exact"):
                            yield [outer, tail[0], pair]


def compute(tree, a, b):
    if isinstance(tree, str):
        return {"A": a, "B": b, "1": 1}[tree]
    op, left, right = tree
    x, y = compute(left, a, b), compute(right, a, b)
    if INVALID in (x, y):
        return INVALID
    if x is None or y is None:
        return None
    if op in ("exact", "//"):
        if not y:
            return INVALID
        if op == "exact" and x % y:
            return None
        return x // y
    result = {"+": x + y, "-": x - y, "*": x * y, "min": min(x, y), "max": max(x, y)}[op]
    return result if 0 <= result <= BOUND else INVALID


def number(x, low=0):
    return type(x) is int and low <= x <= BOUND


def validate(rows, labels):
    if type(rows) is not list or not 1 <= len(rows) <= 48 or type(rows[0]) is not list:
        raise ValueError
    width = len(rows[0]) - labels
    if width not in (2, 3):
        raise ValueError
    seen = set()
    for r in rows:
        if type(r) is not list or len(r) != width + labels or not number(r[0]):
            raise ValueError
        key = tuple(r[:width])
        if not all(number(x, 1) for x in key[1:]) or key in seen:
            raise ValueError
        if not all(x is None or number(x) for x in r[width:]):
            raise ValueError
        seen.add(key)
    return width


def run(program, row):
    expr, guard = program
    v = compute(expr, row[0], row[1])
    if v is None or v == INVALID or not guard:
        return v
    c = row[2]
    return v if {"=": v == c, "<=": v <= c, ">=": v >= c, "!=": v != c}[guard] else None


def cost(expr):
    if isinstance(expr, str):
        return 0
    return 1 + cost(expr[1]) + cost(expr[2])


def shortest(rows, col, width):
    # A comparison against an independently measured coordinate costs one operation.
    best = None
    matches = []
    for expr in programs():
        base = cost(expr)
        if best is not None and base > best:
            break
        for guard in ("", "=", "<=", ">=", "!=") if width == 3 else ("",):
            size = base + bool(guard)
            if best is not None and size > best:
                continue
            p = [expr, guard]
            if all(run(p, r) == r[col] for r in rows):
                if size != best:
                    matches = []
                matches.append(p)
                best = size
    return matches


def infer(rows):
    width = validate(rows, 2)
    if len(rows) < 3 or not any(r[-1] is not None for r in rows):
        raise ValueError
    old, new = shortest(rows, -2, width), shortest(rows, -1, width)
    report = dict(
        mistakes=[i for i, row in enumerate(rows) if row[-2] != row[-1]],
        baseline=old[0] if old else None,
        candidate=new[0] if new else None,
        alternatives=len(new),
        old_alternatives=len(old),
        width=width,
    )
    if not new:
        return dict(report, state="unexplained")
    covered = {tuple(r[:-2]) for r in rows}
    # Small synthetic inputs only. Users must decide whether a probe is feasible.
    axes = [range(17), range(1, 9)] if width == 2 else [range(17), range(2, 9), range(1, 9)]
    probes = sorted(itertools.product(*axes), key=lambda p: (sum(p), p))
    for pool, key in [(new[1:], "ambiguous"), (old[:1], "frozen")]:
        if not pool:
            continue
        for point in probes:
            if point in covered:
                continue
            target = run(new[0], point)
            if target == INVALID:
                continue
            for rival in pool:
                other = run(rival, point)
                if other not in (INVALID, target):
                    return dict(report, state=key, probe=[*point, other, target], rival=rival)
    return dict(report, state="frozen" if report["mistakes"] else "unchanged")


def predict(program, rows):
    width = validate(rows, 0)
    if (
        type(program) is not list
        or len(program) != 2
        or program[0] not in list(programs())
        or program[1] not in (("", "=", "<=", ">=", "!=") if width == 3 else ("",))
    ):
        raise ValueError
    return [run(program, row) for row in rows]


def main():
    def restrict(event, args):
        if event == "open" or event.startswith(("socket.", "subprocess.", "ctypes.", "os.", "winreg.")):
            raise PermissionError

    sys.addaudithook(restrict)
    request = json.loads(sys.stdin.buffer.read(16385))
    if type(request) is not dict or len(request) not in (1, 2):
        raise ValueError
    if set(request) == {"learn"}:
        result = infer(request["learn"])
    elif set(request) == {"program", "inputs"}:
        result = predict(request["program"], request["inputs"])
    else:
        raise ValueError
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
