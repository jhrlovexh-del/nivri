"""Independent interpreter for the emitted arithmetic subset. Reads data, never imports the candidate."""

import ast
import json
import sys
from decimal import Decimal


def calc(expr, env):
    if type(expr) is ast.Constant and type(expr.value) in (int, float):
        return Decimal(str(expr.value))
    if isinstance(expr, ast.Subscript) and isinstance(expr.value, ast.Name):
        return env[expr.value.id][expr.slice.value]
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.USub):
        return -calc(expr.operand, env)
    if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and isinstance(expr.ops[0], ast.Eq):
        return Decimal(calc(expr.left, env) == calc(expr.comparators[0], env))
    if isinstance(expr, ast.BinOp):
        a, b = calc(expr.left, env), calc(expr.right, env)
        if isinstance(expr.op, ast.Add):
            return a + b
        if isinstance(expr.op, ast.Mult):
            return a * b
    raise ValueError("unsupported expression")


def verify(source, rows, start, target):
    fn = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "check")
    expr = next(
        n.value
        for n in ast.walk(fn)
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id == "predicted"
    )
    data = [[Decimal(str(v)) for v in row] for row in rows]
    errors = []
    blind = 0
    for i in range(start, len(data)):
        expected = data[i][target]
        actual = calc(expr, dict(r=data[i], p=data[i - 1] if i else None))
        tolerance = max(Decimal("1e-8"), max(abs(actual), abs(expected)) * Decimal("1e-9"))
        if abs(actual - expected) > tolerance:
            errors.append(i + 2)
        if i and abs(expected - data[i - 1][target]) > tolerance:
            blind += 1
    return dict(checked=len(data) - start, errors=errors, baseline=blind)


if __name__ == "__main__":
    print(json.dumps(verify(**json.load(sys.stdin))))
