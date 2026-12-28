"""Probe coupled failures and synthesize a second check from past observations."""

import math
from itertools import combinations


def _solve(matrix):
    # Solve a small system with partial pivoting. Decline nearly dependent histories.
    width = len(matrix)
    scale = max(abs(x) for row in matrix for x in row)
    for k in range(width):
        pick = max(range(k, width), key=lambda i: abs(matrix[i][k]))
        matrix[k], matrix[pick] = matrix[pick], matrix[k]
        pivot = matrix[k][k]
        if abs(pivot) <= max(1e-12, scale * 1e-9):
            return None
        matrix[k] = [x / pivot for x in matrix[k]]
        for i in range(width):
            if k != i:
                factor = matrix[i][k]
                matrix[i] = [x - factor * z for x, z in zip(matrix[i], matrix[k], strict=True)]
    return [row[-1] for row in matrix]


def _law(rows, column, contrast):
    # Estimate a recurrence of increments. The first values and slope may vary by run.
    values = [row[column] for row in rows]
    if values[0] is None:
        return
    steps = [b - a for a, b in zip(values, values[1:])]
    for order in range(1, 5):
        window = [steps[i - order : i + 1] for i in range(order, 2 * order)]
        weights = _solve(window)
        if not weights or any(not abs(w) <= 1000 for w in weights):
            continue

        def fits(batch):
            for i in range(order + 1, len(batch)):
                expected = batch[i - 1][column] + sum(
                    weight * (batch[j + 1][column] - batch[j][column])
                    for j, weight in enumerate(weights, i - order - 1)
                )
                if not math.isclose(expected, batch[i][column], abs_tol=1e-8, rel_tol=1e-9):
                    return False
            return True

        if fits(rows) and (contrast is None or fits(contrast)):
            return dict(column=column, weights=weights)
    return None


def coupled(rows, columns, evaluate):
    # Challenge the final observation, always preserving the same clean prefix.
    labels = []
    cases = []
    for a, b in combinations(sorted(columns), 2):
        for shift in (1, -1):
            changed = rows[-1].copy()
            changed[a] += 1
            changed[b] += shift
            labels.append([a, b, shift])
            cases.extend([*rows[-6:-1], changed])
    if not labels:
        return labels, []
    outputs = evaluate(cases)[4::6]
    return labels, [label for label, result in zip(labels, outputs, strict=True) if not result]


def alternatives(rows, misses, contrast):
    candidates = {}
    for col in sorted({c for m in misses for c in m[:2]}):
        law = _law(rows, col, contrast)
        if not law:
            excluded = {v for m in misses if col in m[:2] for v in m[:2]}
            law = _product(rows, col, contrast, excluded)
        if law:
            candidates[col] = law
    selected = []
    remaining = misses
    while candidates and remaining:
        col = max(candidates, key=lambda c: sum(c in m[:2] for m in remaining))
        if not any(col in m[:2] for m in remaining):
            break
        selected.append(candidates.pop(col))
        remaining = [m for m in remaining if col not in m[:2]]
    return selected


def emit(laws):
    lines = []
    for law in laws:
        i = law["column"]
        if "product" in law:
            a, b = law["product"]
            expression = f"p[{i}]+{law['offset']!r}+{law['slope']!r}*(r[{a}]*r[{b}])"
            lines.extend(
                [
                    f"    if not math.isclose(r[{i}],{expression},abs_tol=1e-8,rel_tol=1e-9):",
                    f"        if {i} not in errors: errors.append({i})",
                ]
            )
            continue
        weights = law["weights"]
        terms = [
            f"{w!r}*(rows[k-{lag}][{i}]-rows[k-{lag + 1}][{i}])"
            for lag, w in enumerate(reversed(weights), 1)
        ]
        expression = f"p[{i}] + (" + " + ".join(terms) + ")"
        lines.extend(
            [
                f"    if k>{len(weights)} and not math.isclose(r[{i}],{expression},abs_tol=1e-8,rel_tol=1e-9):",
                f"        if {i} not in errors: errors.append({i})",
            ]
        )
    return lines


def _product(rows, column, contrast, excluded):
    # Seek an independent explanation of the increment using two contemporaneous signals.
    if rows[0][column] is None:
        return

    def delta(batch):
        return [r[column] - p[column] for p, r in zip(batch, batch[1:])]

    y = delta(rows)
    n = len(y) * 2 // 3
    mean_y = math.fsum(y[:n]) / n
    if all(math.isclose(v, mean_y, abs_tol=1e-8, rel_tol=1e-9) for v in y[:n]):
        return
    for a, b in combinations([i for i in range(len(rows[0])) if i not in excluded], 2):
        x = [row[a] * row[b] for row in rows[1 : n + 1]]
        mean = math.fsum(x) / n
        denom = math.fsum((v - mean) ** 2 for v in x)
        if denom < 1e-12:
            continue
        slope = math.fsum((v - mean) * (u - mean_y) for v, u in zip(x, y[:n], strict=True)) / denom
        offset = mean_y - slope * mean
        if not 1e-10 <= abs(slope) <= 1e8:
            continue

        def matches(batch):
            return all(
                math.isclose(
                    row[column],
                    prev[column] + offset + slope * (row[a] * row[b]),
                    abs_tol=1e-8,
                    rel_tol=1e-9,
                )
                for prev, row in zip(batch, batch[1:])
            )

        if matches(rows) and (contrast is None or matches(contrast)):
            return dict(column=column, product=[a, b], slope=slope, offset=offset)
