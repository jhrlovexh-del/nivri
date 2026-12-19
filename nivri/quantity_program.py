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


def validate(rows, labels, *, measure=False):
    if type(measure) is not bool:
        raise ValueError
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
        if not all(number(x, 0 if measure else 1) for x in key[1:]) or key in seen:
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
    if type(guard) is list:
        match = c == guard[1]
        return v if match == (guard[0] == "C=") else None
    return v if {"=": v == c, "<=": v <= c, ">=": v >= c, "!=": v != c}[guard] else None


def cost(expr):
    if isinstance(expr, str):
        return 0
    return 1 + cost(expr[1]) + cost(expr[2])


def conditions(rows, col, width, measure):
    if width == 2:
        return [""]
    options = ["", "=", "<=", ">=", "!="]
    if measure:
        # Only observed constants separating valid and rejected rows are eligible.
        keep = [r for r in rows if r[col] is not None]
        yes = {r[2] for r in keep}
        no = {r[2] for r in rows if r[col] is None}
        if len({tuple(r[:2]) for r in keep}) >= 2 and no and yes.isdisjoint(no):
            if len(yes) == 1:
                options.append(["C=", next(iter(yes))])
            if len(no) == 1:
                options.append(["C!=", next(iter(no))])
    return options


def shortest(rows, col, width, measure=False):
    guards = conditions(rows, col, width, measure)
    # A comparison against an independently measured coordinate costs one operation.
    best = None
    matches = []
    for expr in programs():
        base = cost(expr)
        if best is not None and base > best:
            break
        for guard in guards:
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


def infer(rows, *, measure=False):
    width = validate(rows, 2, measure=measure)
    if len(rows) < 3 or not any(r[-1] is not None for r in rows):
        raise ValueError
    old, new = shortest(rows, -2, width, measure), shortest(rows, -1, width, measure)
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
    if measure:
        axes = [range(17), range(9)]
        if width == 3:
            # A learned value may be far outside the small default search region.
            extras = {p[1][1] for p in new + old[:1] if type(p[1]) is list}
            axes.append(sorted(set(range(9)) | extras))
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


def valid_guard(guard, width, measure):
    if guard == "":
        return True
    if width != 3:
        return False
    if type(guard) is str:
        return guard in ("=", "<=", ">=", "!=")
    return (
        measure
        and type(guard) is list
        and len(guard) == 2
        and guard[0] in ("C=", "C!=")
        and number(guard[1])
    )


def predict(program, rows, *, measure=False):
    width = validate(rows, 0, measure=measure)
    if (
        type(program) is not list
        or len(program) != 2
        or program[0] not in list(programs())
        or not valid_guard(program[1], width, measure)
    ):
        raise ValueError
    return [run(program, row) for row in rows]


def main():
    def restrict(event, args):
        if event == "open" or event.startswith(("socket.", "subprocess.", "ctypes.", "os.", "winreg.")):
            raise PermissionError

    sys.addaudithook(restrict)
    request = json.loads(sys.stdin.buffer.read(16385))
    if type(request) is not dict:
        raise ValueError
    measure = request.pop("measure", False)
    if type(measure) is not bool:
        raise ValueError
    if set(request) == {"learn"}:
        result = infer(request["learn"], measure=measure)
    elif set(request) == {"program", "inputs"}:
        result = predict(request["program"], request["inputs"], measure=measure)
    else:
        raise ValueError
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
