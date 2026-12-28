"""Independent checker for the generated source. No access to the search operators."""

import ast
from fractions import Fraction as F

from .group_data import BAD
from .store import require

SYMBOL = {ast.Mult: "multiply", ast.Add: "add", ast.Sub: "difference", ast.Div: "divide"}


def binary(name, x, y):
    require(type(x) is F and type(y) is F, BAD)
    if name == "divide":
        return F(x.numerator * y.denominator, x.denominator * y.numerator)
    if name == "multiply":
        return F(x.numerator * y.numerator, x.denominator * y.denominator)
    if name == "difference":
        return x + (-y)
    require(name == "add", BAD)
    return x + y


def fold(name, values):
    require(type(values) is list and values and all(type(x) is F for x in values), BAD)
    if name == "size":
        return F(len(values))
    if name in ("sum", "mean"):
        total = F(0)
        for value in values:
            total += value
        return total if name == "sum" else total / F(len(values))
    ordered = sorted(values)
    if name == "max":
        return ordered[-1]
    if name == "min":
        return ordered[0]
    if name == "span":
        return ordered[-1] - ordered[0]
    require(name == "median", BAD)
    i = len(values) // 2
    return (ordered[(len(values) - 1) // 2] + ordered[i]) / 2


def value(node, cols):
    if isinstance(node, ast.Constant):
        require(type(node.value) is int and node.value == 100, BAD)
        return F(100)
    if isinstance(node, ast.Name):
        require(node.id in cols, BAD)
        return cols[node.id]
    if isinstance(node, ast.BinOp):
        name = SYMBOL.get(type(node.op))
        return binary(name, value(node.left, cols), value(node.right, cols))
    require(isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords, BAD)
    fn = node.func.id
    args = [value(arg, cols) for arg in node.args]
    if len(args) == 1:
        return fold(fn, args[0])
    require(len(args) == 2 and all(type(a) is list for a in args), BAD)
    return [binary(fn, x, y) for x, y in zip(*args, strict=True)]


def parse(source, header):
    """Only inspect the fixed input header and measure() expression, never run the module."""
    require(type(source) is str and len(source) < 24000, BAD)
    try:
        tree = ast.parse(source)
    except SyntaxError:
        raise ValueError(BAD) from None
    defs = [s for s in tree.body if isinstance(s, ast.FunctionDef) and s.name == "measure"]
    names = [
        s.value
        for s in tree.body
        if isinstance(s, ast.Assign)
        and len(s.targets) == 1
        and isinstance(s.targets[0], ast.Name)
        and s.targets[0].id == "HEADER"
    ]
    require(len(defs) == len(names) == 1 and isinstance(names[0], ast.Tuple), BAD)
    require(
        len(names[0].elts) == len(header)
        and all(
            isinstance(t, ast.Constant) and t.value == label
            for t, label in zip(names[0].elts, header, strict=True)
        ),
        BAD,
    )
    code = defs[0].body
    require(len(code) == len(header) - 1 and isinstance(code[-1], ast.Return), BAD)
    for i, stmt in enumerate(code[:-1]):
        assign = ast.parse(f"c{i} = [row[{i}] for row in rows]").body[0]
        require(ast.dump(stmt) == ast.dump(assign), BAD)
    expr = code[-1].value
    require(expr is not None and len(list(ast.walk(expr))) <= 45, BAD)
    return expr


def predict(expr, rows):
    cols = {f"c{j}": list(seq) for j, seq in enumerate(zip(*rows, strict=True))}
    try:
        result = value(expr, cols)
    except ZeroDivisionError:
        return None
    require(type(result) is F, BAD)
    return result
