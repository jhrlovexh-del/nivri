"""Infer small, inspectable review questions. No data-driven eval or filesystem access."""

import ast
from dataclasses import dataclass
from itertools import combinations, combinations_with_replacement
from operator import add, mul

from .store import digest

VERSION = "review-relations-1"
OPS = {"add": (ast.Add, add), "mul": (ast.Mult, mul)}


@dataclass(frozen=True, order=True)
class Term:
    op: str
    keys: tuple[str, ...]

    def value(self, row):
        if self.op == "field":
            return row[self.keys[0]]
        if self.op == "length":
            return len(row[self.keys[0]])
        return OPS[self.op][1](*(row[k] for k in self.keys))

    def node(self):
        args = [
            ast.Subscript(ast.Name("row", ast.Load()), ast.Constant(k), ast.Load()) for k in self.keys
        ]
        if self.op == "field":
            return args[0]
        if self.op == "length":
            return ast.Call(ast.Name("len", ast.Load()), args, [])
        return ast.BinOp(args[0], OPS[self.op][0](), args[1])

    def label(self):
        if self.op == "length":
            return f"字符数({self.keys[0]})"
        return (" + " if self.op == "add" else " × ").join(self.keys)


def _terms(schema):
    numbers = []
    for key, kind in sorted(schema.items()):
        if kind == "int":
            numbers.append(key)
            yield Term("field", (key,))
        elif kind == "text":
            yield Term("length", (key,))
    for keys in combinations_with_replacement(numbers, 2):
        for op in OPS:
            yield Term(op, keys)


def _predicates(schema, good, bad):
    # Group by observed behaviour before comparing expressions. Constant columns
    # cannot establish a relationship. Each side must use different inputs.
    groups = {}
    for term in _terms(schema):
        values = tuple(term.value(row) for row in good)
        if len(set(values)) > 1:
            groups.setdefault(values, []).append(term)
    for group in groups.values():
        for x, y in combinations(group, 2):
            if not set(x.keys).isdisjoint(y.keys):
                continue
            separates = frozenset(i for i, row in enumerate(bad) if x.value(row) != y.value(row))
            if separates:
                yield x, y, separates


def _source(rules):
    checks = [ast.Compare(a.node(), [ast.Eq()], [b.node()]) for a, b in rules]
    body = checks[0] if len(checks) == 1 else ast.BoolOp(ast.And(), checks)
    function = ast.FunctionDef(
        name="consistent",
        args=ast.arguments(
            posonlyargs=[],
            args=[ast.arg(arg="row")],
            kwonlyargs=[],
            kw_defaults=[],
            defaults=[],
            vararg=None,
            kwarg=None,
        ),
        body=[ast.Return(body)],
        decorator_list=[],
        returns=None,
    )
    return ast.unparse(ast.fix_missing_locations(function))


def propose(schema, good, bad, current=None):
    """A bounded search over relations, never a factual verdict or a grading rule."""
    if len(good) < 2 or not bad:
        return dict(status="insufficient")
    if any(
        type(row[k]) is not int or row[k].bit_length() > 128
        for row in [*good, *bad, *([] if current is None else [current])]
        for k, kind in schema.items()
        if kind == "int"
    ):
        return dict(status="unsupported")
    remaining = set(range(len(bad)))
    rules = []
    candidates = list(_predicates(schema, good, bad))
    while remaining:
        choices = [
            ((-len(new), len(x.keys) + len(y.keys)), x, y, new)
            for x, y, failures in candidates
            if (new := remaining.intersection(failures))
        ]
        if not choices:
            return dict(status="unexplained")
        best = min(cost for cost, *_ in choices)
        ties = [(x, y, new) for cost, x, y, new in choices if cost == best]
        if len(ties) > 1:
            # Choosing by the withheld answer leaks it into synthesis.
            return dict(status="ambiguous", alternatives=len(ties))
        x, y, covered = ties[0]
        rules.append((x, y))
        remaining.difference_update(covered)
    source = _source(rules)
    program = digest([VERSION, schema, source])
    if current is None:
        return dict(
            status="candidate",
            program_id=program,
            check="，".join(f"{x.label()} = {y.label()}" for x, y in rules),
        )
    failed = [i for i, (x, y) in enumerate(rules, 1) if x.value(current) != y.value(current)]
    return dict(
        status="challenge" if failed else "consistent",
        code=source,
        program_id=program,
        failed_rules=failed,
    )
