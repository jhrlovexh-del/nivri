"""Typed table goals. Host-owned operators only, with separate row-wise certification."""

import operator
import re
from dataclasses import dataclass
from fractions import Fraction
from statistics import mean

from . import project_policy as policy
from . import table_replay as tools
from .store import digest, encode, require

VERSION = "local-table-1"
OUTPUT = {"report.md": "markdown"}
TARGET = {"report.md": "summary"}


@dataclass(frozen=True)
class Source:
    label: str
    labels: list
    columns: dict
    questions: dict
    vectors: dict


def check_names(goal, label, columns, items):
    """Force each overlapping header to be read as a complete operand, then compare parses.

    A command word may be part of a column (e.g. 计算值 vs 值). Never pick a
    different valid measurement merely because the verb parser consumed it.
    """
    compact = re.sub(r"[ \t]+", "", goal)
    for name in columns:
        if not any(other != name and other in name for other in columns):
            continue
        for found in re.finditer(re.escape(name), compact):
            explicit = compact[: found.start()] + "(" + name + ")" + compact[found.end() :]
            try:
                other = tools.goals(explicit, label, columns)
            except ValueError:
                continue
            require(other == items, "指令与列名存在歧义。请把要计算的完整列名放入括号。")


def prepare(goal, table):
    label, labels, columns = tools.sheet(table)
    items = tools.goals(goal, label, columns)
    check_names(goal, label, columns, items)
    memo = {}
    for node, _ in items:
        tools.series(node, columns, memo)
    require(len(memo) <= 24, "需要的列运算太多，请缩小本次问题。")
    return Source(label, labels, columns, {f"q{i}": q for i, q in enumerate(items, 1)}, memo)


def capability(action):
    if action == "趋势":
        return "sequence"
    if action in {"最大值", "最小值", "极差"}:
        return "rank"
    return "summary"


def family(node, action):
    # Repeated operands are distinguished from two independent columns.
    variables = {}

    def anonymize(tree):
        if tree[0] == "col":
            return variables.setdefault(tree[1], len(variables))
        return [tree[0], *[anonymize(part) for part in tree[1:]]]

    return digest([VERSION, action, anonymize(node)])


def describe(node, action):
    return f"{tools.title(node)} 的{action}"


def build(source, first):
    require(first in source.questions, "未声明的优先问题")
    kinds, steps, keys, bindings = {}, {}, {}, {}

    def add(key, kind, deps, instruction, role, output, checks):
        types = tuple(kinds[steps[d]["kind"]].output for d in deps)
        rule = policy.Rule(types, output, role, checks, VERSION)
        require(kinds.setdefault(kind, rule) == rule, "工具输入类型冲突")
        steps[key] = dict(key=key, kind=kind, after=list(deps), instruction=instruction)

    def column(node):
        if node in keys:
            return keys[node]
        op = node[0]
        deps = [] if op == "col" else list(dict.fromkeys(column(child) for child in node[1:]))
        name = {
            "col": "select",
            "+": "plus",
            "-": "minus",
            "*": "multiply",
            "/": "ratio",
            "abs": "absolute",
        }[op]
        key = f"v{len(keys) + 1}"
        keys[node] = key
        bindings[key] = node
        add(
            key,
            name + str(len(deps)),
            deps,
            tools.OPS[op] + " " + tools.title(node),
            None,
            "values",
            ("rows", "exact"),
        )
        return key

    ordered = [first, *[q for q in source.questions if q != first]]
    for q in ordered:
        node, op = source.questions[q]
        key = column(node)
        skill = capability(op)
        add(
            q,
            "measure_" + skill,
            [key],
            "计算 " + describe(node, op),
            skill,
            "finding",
            ("operation", "recalculate", "ties"),
        )
    add(
        "summary",
        "render",
        ordered,
        "核对所有指标并生成复跑包",
        None,
        "markdown",
        ("coverage", "values"),
    )
    plan = policy.compile_plan(encode({"steps": list(steps.values())}), kinds, OUTPUT, TARGET, limit=31)
    return plan, bindings


def assign(plan, run):
    members = [
        policy.Member(
            str(s["role"]),
            s["model"].casefold(),
            str(s["port"]),
            frozenset({"review"} if s["role"] == run["reviewer"] else {"sequence", "rank", "summary"}),
            frozenset(run["experience"].get(str(s["role"]), [])),
        )
        for s in run["local_seats"]
    ]
    selected = policy.choose_team(plan, members, {str(run["lead"])})
    require(selected.reviewer.key == str(run["reviewer"]), "独立审校成员发生变化。")
    return selected


def reference(source, node, row):
    # Separate row interpreter. Never reads a cached vector or the model's aggregation.
    op = node[0]
    if op == "col":
        return source.columns[node[1]][row]
    left = reference(source, node[1], row)
    if op == "abs":
        return abs(left)
    right = reference(source, node[2], row)
    return {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv}[op](
        left, right
    )


def certify(source, node):
    independent = [reference(source, node, i) for i in range(len(source.labels))]
    require(independent == source.vectors[node], "原始数据逐行复算不一致。")
    return independent


def expected(values, labels, op):
    """Independent rule, including all tied locations in source order."""
    lo, hi = min(values), max(values)
    places = []
    if op in {"最大值", "最小值"}:
        answer = hi if op == "最大值" else lo
        places = [labels[i] for i in range(len(values)) if values[i] == answer]
    elif op == "趋势":
        counts = [0, 0, 0]
        for i in range(1, len(values)):
            current, previous = values[i], values[i - 1]
            counts[0 if current > previous else 1 if current == previous else 2] += 1
        answer = "/".join(map(str, counts))
    elif op == "中位数":
        ordered = sorted(values)
        answer = (ordered[len(values) // 2] + ordered[(len(values) - 1) // 2]) / 2
    elif op == "合计":
        answer = mean(values) * len(values)
    elif op == "平均值":
        answer = mean(values)
    else:
        require(op == "极差", "不支持的核验运算。")
        answer = hi - lo
    return dict(exact=str(answer), labels=places)


def verify(source, q, op, method):
    node, requested = source.questions[q]
    require(op == requested, f"本项需要{requested}，已退回错误的运算选择。")
    result = tools.reduce_values(source.vectors[node], source.labels, op, method)
    values = certify(source, node)
    require(result == expected(values, source.labels, requested), "独立复算不一致。")
    return dict(
        formula=tools.title(node),
        operation=op,
        method=method,
        series=list(map(str, values)),
        value=result,
    )


def show(row):
    value = row["value"]
    if row["operation"] == "趋势":
        up, equal, down = value["exact"].split("/")
        return f"按原表顺序，上升 {up} 段，持平 {equal} 段，下降 {down} 段"
    exact = Fraction(value["exact"])
    shown = str(exact.numerator) if exact.denominator == 1 else f"{float(exact):.8g}（精确值 {exact}）"
    if value["labels"]:
        shown += "，" + "、".join(value["labels"])
        if len(value["labels"]) > 1:
            shown += " 并列"
    return shown


def report(source, results):
    require(set(results) == set(source.questions), "待交付的指标不全。")
    out = ["# 表格分析", "", f"共 {len(source.labels)} 行，使用{source.label}定位。", ""]
    for q, (node, op) in source.questions.items():
        row = results[q]
        require(row == verify(source, q, op, row["method"]), "指标与当前依据不一致。")
        out.extend([f"## {describe(node, op)}", "", show(row), ""])
    out.append("各指标先逐行计算，再按目标汇总。均值按行等权计算，趋势按输入顺序统计。")
    out.append("未做单位换算或因果推断。包内 evidence.json 保存精确值。")
    out.append("在解压目录运行 python -I -B reproduce.py 可离线复算。")
    return "\n".join(out) + "\n"
