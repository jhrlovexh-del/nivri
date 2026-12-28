"""Standalone interpreter and learner for a bounded vector-and-comparison language.

No file names, imports from the project, model replies or dynamically generated Python.
Indices into the unlabelled pool are the only observation requests returned by this process.
"""

import itertools
import json
import operator
import sys

LIMIT = 16
MAX = 10**12
SIGNS = (operator.gt, operator.ge, operator.lt, operator.le)


def need(condition):
    if not condition:
        raise ValueError("invalid check instruction")


def number(x, maximum=MAX, minimum=0):
    return type(x) is int and minimum <= x <= maximum


def validate(records, size, limit):
    need(type(records) is list and len(records) <= limit)
    for r in records:
        need(type(r) is list and len(r) == size and number(r[0], 5) and all(number(x) for x in r[1:4]))
        if size >= 6:
            need(number(r[4], 3) and (r[5] is None or number(r[5])))
        if size == 8:
            need(number(r[6]) and number(r[7], 2))


def validate_program(code):
    need(type(code) is dict and set(code) == {"value", "direction", "missing"})
    need(type(code["value"]) is list and len(code["value"]) == 6)
    for row in code["value"]:
        need(
            type(row) is list and len(row) == 4 and any(row[:3]) and all(number(x, 1, -1) for x in row)
        )
    d = code["direction"]
    need(type(d) is list and len(d) == 4 and all(number(x, 3) for x in d))
    need(number(code["missing"], 2))


def amount(terms, row):
    return terms[0] * row[1] + terms[1] * row[2] + terms[2] * row[3] + terms[3]


def run(code, rows):
    validate_program(code)
    validate(rows, 6, 192)
    result = []
    for row in rows:
        x = amount(code["value"][row[0]], row)
        need(number(x))
        index, k = row[4:]
        decision = code["missing"] if k is None else int(SIGNS[code["direction"][index]](x, k))
        result.append([x, decision])
    return result


def expressions(observations, pool):
    # Eliminate a structurally absent input only if both data sets leave it at zero.
    axes = [
        (-1, 0, 1) if not observations or any(r[i] for r in observations + pool) else (0,)
        for i in (1, 2, 3)
    ]
    options = [
        t
        for t in itertools.product(*axes, (-1, 0, 1))
        if any(t[:3]) and all(amount(t, r) == r[6] for r in observations)
    ]
    return sorted(options, key=lambda t: (sum(map(abs, t)), t))


def distinguish(candidates, inputs, predict):
    """A greedy separating set. Each choice separates the largest remaining set of pairs."""
    pairs = set(itertools.combinations(range(len(candidates)), 2))
    columns = []
    for q in inputs:
        outputs = [predict(c, q) for c in candidates]
        hits = {(a, b) for a, b in pairs if outputs[a] != outputs[b]}
        if hits:
            columns.append((q, hits))
    picks = []
    while pairs and columns and len(picks) < LIMIT:
        probe, found = max(columns, key=lambda x: len(x[1] & pairs))
        if not (found & pairs):
            break
        picks.append(probe)
        pairs -= found
    return picks


def fit(rows, pool):
    validate(rows, 8, 512)
    validate(pool, 4, 144)
    need(rows)
    value = []
    direction = []
    asks = []
    for kind in range(6):
        seeds = [r for r in rows if r[0] == kind]
        indices = [i for i, r in enumerate(pool) if r[0] == kind]
        alternatives = expressions(seeds, [pool[i] for i in indices])
        value.append(alternatives)
        if len(alternatives) > 1:
            for j in distinguish(alternatives, indices, lambda terms, i: amount(terms, pool[i])):
                asks.append(["value", kind, j])
    for op in range(4):
        known = [r for r in rows if r[4] == op and r[5] is not None]
        options = [
            j for j, compare in enumerate(SIGNS) if all(int(compare(r[6], r[5])) == r[7] for r in known)
        ]
        direction.append(options)
        if len(options) > 1:
            for delta in distinguish(options, [0, -1, 1], lambda j, d: SIGNS[j](1, 1 + d)):
                asks.append(["boundary", op, delta])
    missing = [j for j in (0, 1, 2) if all(row[7] == j for row in rows if row[5] is None)]
    if len(missing) > 1:
        asks.append(["unknown", 0, None])
    counts = [len(v) for v in value + direction] + [len(missing)]
    program = None
    if not all(counts):
        state = "conflict"
        asks = []
    elif max(counts) > 1:
        state = "ambiguous"
    else:
        state = "unique"
        program = dict(
            value=[list(v[0]) for v in value], direction=[v[0] for v in direction], missing=missing[0]
        )
        for i in range(0, len(rows), 192):
            block = rows[i : i + 192]
            need(run(program, [r[:6] for r in block]) == [r[6:] for r in block])
    return dict(state=state, counts=counts, ask=asks[:LIMIT], program=program)


def main():
    data = json.loads(sys.stdin.buffer.read(65537))
    need(type(data) is dict)
    if set(data) == {"op", "rows", "pool"} and data["op"] == "fit":
        reply = fit(data["rows"], data["pool"])
    else:
        need(set(data) == {"op", "program", "rows"} and data["op"] == "run")
        reply = run(data["program"], data["rows"])
    sys.stdout.buffer.write(json.dumps(reply, separators=(",", ":")).encode())


if __name__ == "__main__":
    main()
