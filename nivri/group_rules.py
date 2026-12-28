"""A bounded search over row, group and scalar operations. No target-specific templates."""

import operator
from fractions import Fraction as F
from functools import lru_cache
from itertools import product
from statistics import median

from .store import require

FOLDS = {
    "sum": "合计",
    "mean": "平均",
    "low": "最小",
    "high": "最大",
    "span": "极差",
    "median": "中位数",
}
OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv}
LIMIT = 1024
INVALID = "分组规则超出允许的范围。"


@lru_cache(maxsize=8)
def space(width, percent=False):
    """An ordered finite grammar. Canonicalize known exact identities, never equal samples."""
    require(type(width) is int and 1 <= width <= 4 and type(percent) is bool, INVALID)
    result = []
    if not percent:
        result.append(("count",))
        result.extend(("single", fold, i) for fold in FOLDS for i in range(width))
    for i, j in product(range(width), repeat=2):
        if i == j:
            continue
        for op in ("/",) if percent else OPS:
            if op in ("+", "*") and j < i:
                continue
            for fold in FOLDS:
                # span(a-b) == span(b-a). Linear folds commute with + and -.
                if not (op == "-" and fold == "span" and j < i):
                    result.append(("row", fold, i, op, j))
                if fold in ("sum", "mean") and op in ("+", "-"):
                    continue
                if fold == "mean" and op == "/":
                    continue
                result.append(("group", fold, i, op, j))
    for i, j in product(range(width), repeat=2):
        if i != j:
            if not percent:
                result.append(("weighted", i, j))
            result.append(("rest", i, j))
    require(len(result) <= LIMIT, INVALID)
    return tuple(result)


def cost(rule):
    return 1 if rule[0] in ("single", "count") else 2 if rule[0] in ("row", "group") else 3


def reduce_group(name, x):
    if name == "sum":
        return sum(x)
    if name == "mean":
        return sum(x) / len(x)
    if name == "low":
        return min(x)
    if name == "high":
        return max(x)
    if name == "span":
        return max(x) - min(x)
    if name == "median":
        return median(x)
    raise ValueError(INVALID)


def calculate(rule, rows, percent):
    """First evaluator. Undefined expressions never justify dropping a measurement."""
    kind = rule[0]
    if kind == "count":
        return F(len(rows))
    if kind == "single":
        return reduce_group(rule[1], tuple(row[rule[2]] for row in rows))
    factor = 100 if percent else 1
    try:
        if kind in ("weighted", "rest"):
            a, b = rule[1:]
            if kind == "weighted":
                return sum(r[a] * r[b] for r in rows) / sum(r[b] for r in rows)
            return factor * sum(r[a] - r[b] for r in rows) / sum(r[a] for r in rows)
        _, fold, a, op, b = rule
        combine = OPS[op]
        if kind == "row":
            return factor * reduce_group(fold, tuple(combine(r[a], r[b]) for r in rows))
        require(kind == "group", INVALID)
        return factor * combine(
            reduce_group(fold, tuple(r[a] for r in rows)), reduce_group(fold, tuple(r[b] for r in rows))
        )
    except ZeroDivisionError:
        return None


def wording(rule, fields, percent):
    suffix = " × 100" if percent else ""
    kind = rule[0]
    if kind == "count":
        return "每组记录数"
    if kind == "single":
        return f"{fields[rule[2]]}的{FOLDS[rule[1]]}"
    if kind in ("weighted", "rest"):
        a, b = (fields[i] for i in rule[1:])
        if kind == "weighted":
            return f"合计({a} × {b}) ÷ 合计({b})"
        return f"合计({a} − {b}) ÷ 合计({a})" + suffix
    _, name, i, op, j = rule
    a, b = fields[i], fields[j]
    op = {"*": "×", "/": "÷", "-": "−"}.get(op, op)
    fold = FOLDS[name]
    if kind == "row":
        return f"逐行算 {a} {op} {b}，再取{fold}" + suffix
    return f"({fold}({a}) {op} {fold}({b}))" + suffix


def prompts(width):
    """Small positive integer rows with different relative weights and orderings."""
    for n in (1, 2, 3, 4, 5):
        for seed in range(64):
            yield tuple(
                tuple(
                    F(
                        1
                        + (
                            (i + 1) * (j + 2 + seed % 7)
                            + (j * 7 + seed * 5 + i * seed + seed // 3 * j * j) % 17
                        )
                        % 19
                    )
                    for j in range(width)
                )
                for i in range(n)
            )


def contrast(candidates, fields, percent, avoid=()):
    for rows in prompts(len(fields)):
        if tuple(sorted(rows)) in avoid:
            continue
        sample = {}
        for rule in candidates:
            value = calculate(rule, rows, percent)
            if value is None:
                continue
            sample.setdefault(value, rule)
            if len(sample) == 2:
                return dict(
                    rows=[list(map(str, r)) for r in rows],
                    options=[
                        dict(value=str(v), rule=list(r), label=wording(r, fields, percent))
                        for v, r in sample.items()
                    ],
                )
    return None


def learn(development, fields, percent):
    """Refine using only distinguishing developer cases, never acceptance inputs or labels."""
    require(len(development) >= 3 and all(c.value is not None for c in development), INVALID)
    pool = space(len(fields), percent)
    if len(set(c.value for c in development)) < 2:
        return dict(state="constant", history=[], count=len(pool), remaining=0)
    ordered = sorted(development, key=lambda c: (len(c.rows), c.lines[0]))
    examined = ordered[:2]
    rest = ordered[2:]
    history = []
    for item in examined:
        pool = [r for r in pool if calculate(r, item.rows, percent) == item.value]
    while pool:
        best = cost(pool[0])
        short = [r for r in pool if cost(r) == best]
        current = short[0]
        row = dict(
            rule=list(current),
            cost=best,
            matched=len(pool),
            tied=len(short),
            seen=[c.name for c in examined],
        )
        history.append(row)
        counterexample = None
        for item in rest:
            if any(calculate(r, item.rows, percent) != item.value for r in short):
                counterexample = item
                break
        if counterexample is None:
            if len(short) > 1:
                avoid = {tuple(sorted(c.rows)) for c in development}
                return dict(
                    state="ambiguous",
                    history=history,
                    count=len(space(len(fields), percent)),
                    remaining=len(short),
                    question=contrast(short, fields, percent, avoid),
                )
            return dict(
                state="chosen",
                history=history,
                count=len(space(len(fields), percent)),
                remaining=1,
                rule=list(current),
            )
        item = counterexample
        failed = next(r for r in short if calculate(r, item.rows, percent) != item.value)
        result = calculate(failed, item.rows, percent)
        row.update(
            rule=list(failed),
            counter=dict(
                group=item.name,
                lines=list(item.lines),
                predicted=str(result) if result is not None else None,
                reference=str(item.value),
            ),
        )
        rest.remove(item)
        examined.append(item)
        pool = [r for r in pool if calculate(r, item.rows, percent) == item.value]
    return dict(
        state="unexplained", history=history, count=len(space(len(fields), percent)), remaining=0
    )
