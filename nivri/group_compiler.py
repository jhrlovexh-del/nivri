"""Turn an accepted expression into inspectable, standalone Python. Never eval or exec."""

from importlib.resources import files

from . import group_rules as rules
from . import group_runtime
from .store import require

PAIR = {"+": "add", "-": "difference", "*": "multiply", "/": "divide"}
FOLD = {"mean": "mean", "sum": "sum", "median": "median", "span": "span", "high": "max", "low": "min"}


def expression(rule, width, percent):
    rule = tuple(rule)
    require(rule in rules.space(width, percent), rules.INVALID)
    kind = rule[0]
    if kind == "count":
        return "size(c0)"
    if kind == "single":
        return f"{FOLD[rule[1]]}(c{rule[2]})"
    if kind == "weighted":
        a, b = rule[1:]
        return f"sum(multiply(c{a}, c{b})) / sum(c{b})"
    if kind == "rest":
        a, b = rule[1:]
        body = f"sum(difference(c{a}, c{b})) / sum(c{a})"
    else:
        _, name, a, op, b = rule
        f = FOLD[name]
        if kind == "group":
            body = f"{f}(c{a}) {op} {f}(c{b})"
        else:
            body = f"{f}({PAIR[op]}(c{a}, c{b}))"
    return f"100 * ({body})" if percent else body


def render(header, rule, checks):
    formula = expression(rule, len(header) - 2, "%" in header[-1])
    source = files("nivri").joinpath("group_runner.py").read_text(encoding="utf-8")
    body = [f"    c{i} = [row[{i}] for row in rows]" for i in range(len(header) - 2)]
    body.append("    return " + formula)
    sections = {
        "generated header": "HEADER = " + repr(tuple(header)),
        "generated selfcheck": "EXAMPLES = " + repr(tuple(checks)),
        "generated formula": "\n".join(body),
    }
    output = []
    for line in source.splitlines():
        flag = line.partition("# ")[2]
        if flag in sections:
            line = sections.pop(flag)
        output.append(line)
    require(not sections, rules.INVALID)
    return group_runtime.complete("\n".join(output) + "\n", formula)
