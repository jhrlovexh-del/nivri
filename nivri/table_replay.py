"""Portable, offline table workbench. The shipped file reads only the adjacent CSV/JSON."""

import csv
import io
import json
import re
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from statistics import median

NUM = re.compile(r"[+-]?(?:[0-9]{1,12}(?:\.[0-9]{1,10})?|\.[0-9]{1,10})(?:[eE][+-]?[0-9]{1,2})?")
NAME = re.compile(r"[A-Za-z_\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff]{0,23}")
LABEL = re.compile(r"[A-Za-z0-9_\u4e00-\u9fff][A-Za-z0-9_.\-\u4e00-\u9fff]{0,29}")
ACTIONS = {
    "最大值": ("最大值", "最高值", "最高", "最多", "最长", "最大", "峰值"),
    "最小值": ("最小值", "最低值", "最低", "最少", "最短", "最小"),
    "合计": ("合计", "总和", "求和", "总计"),
    "平均值": ("算术平均值", "平均值", "均值", "平均"),
    "中位数": ("中位数", "中位值"),
    "极差": ("极差",),
    "趋势": ("变化趋势", "趋势", "走势"),
}
METHODS = ("逐项", "排序")
ALIASES = {alias: key for key, variants in ACTIONS.items() for alias in variants}
OPS = {"+": "加", "-": "减", "*": "乘", "/": "除", "abs": "绝对值", "col": "取列"}


def need(ok, why):
    if not ok:
        raise ValueError(why)


def number(raw):
    need(bool(NUM.fullmatch(raw)), "数据需为有限数字，不能缺测或含未说明的单位。")
    value = Fraction(raw)
    need(abs(value) <= 10**15 and value.denominator <= 10**14, "数值超出精确复算范围。")
    return value


def sheet(text):
    need(type(text) is str and 0 < len(text) <= 6000, "请提供 6000 字符以内的 CSV 表格。")
    try:
        rows = list(csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""), strict=True))
    except csv.Error:
        raise ValueError("CSV 引号或分隔符有误。") from None
    need(
        3 <= len(rows) <= 129 and 1 <= len(rows[0]) <= 12,
        "请提供 1 至 12 列、2 至 128 行数据和一行表头。",
    )
    names = [n.strip() for n in rows[0]]
    need(
        all(NAME.fullmatch(n) for n in names) and len(set(names)) == len(names),
        "表头须唯一，使用中文、字母、数字和下划线，首位不能是数字。",
    )
    body = [[x.strip() for x in row] for row in rows[1:]]
    for i, row in enumerate(body, 2):
        need(len(row) == len(names) and all(row), f"第 {i} 行缺值或列数不符，未删行。")
    first = [row[0] for row in body]
    identifiers = not any(NUM.fullmatch(x) for x in first) or names[0].lower() in {
        "编号",
        "id",
        "站点",
        "名称",
        "序号",
        "设备",
        "批次",
        "地点",
        "地区",
    }
    if identifiers:
        need(
            len(names) > 1
            and all(
                LABEL.fullmatch(v) and v.lower() not in {"nan", "inf", "null", "na", "none", "infinity"}
                for v in first
            )
            and len(set(first)) == len(body),
            "首列标识需唯一且简短，不可含公式。请补充标识或明确分组。",
        )
    offset = int(identifiers)
    labels = first if identifiers else [str(i + 1) for i in range(len(body))]
    cols = {n: [number(r[i]) for r in body] for i, n in enumerate(names) if i >= offset}
    return (names[0] if identifiers else "行号"), labels, cols


def expression(text, cols):
    # A closed grammar. No Python execution, names, literals, attributes, paths or calls.
    field = "|".join(re.escape(s) for s in sorted(cols, key=len, reverse=True))
    token = re.compile(rf"(?:{field}|[()+*/-])")
    absolute = len(text) > 2 and text[0] == text[-1] == "|"
    text = text[1:-1] if absolute else text
    parts = token.findall(text)
    need("".join(parts) == text and 0 < len(parts) <= 25, "公式只能由已有数值列、加减乘除和括号组成。")
    at = 0

    def parse(level):
        nonlocal at
        if level < 2:
            result = parse(level + 1)
            while at < len(parts) and parts[at] in ("+-", "*/")[level]:
                op = parts[at]
                at += 1
                right = parse(level + 1)
                result = (op, result, right)
            return result
        need(at < len(parts), "缺少运算输入。")
        current = parts[at]
        at += 1
        if current == "(":
            result = parse(0)
            need(at < len(parts) and parts[at] == ")", "括号不配对。")
            at += 1
            return result
        need(current in cols, "只能使用已提供的数值列。")
        return ("col", current)

    node = parse(0)
    need(at == len(parts), "不能省略运算符或使用未识别的括号。")
    return ("abs", node) if absolute else node


def title(node):
    if node[0] == "col":
        return node[1]
    if node[0] == "abs":
        return "|" + title(node[1]) + "|"
    return "(" + title(node[1]) + node[0] + title(node[2]) + ")"


def goals(text, label, cols):
    need(type(text) is str and 0 < len(text) <= 600, "请简要说明要计算的列和指标。")
    text = (
        re.sub(r"[ \t]+", "", text.strip().rstrip("。."))
        .replace("÷", "/")
        .replace("×", "*")
        .replace("−", "-")
    )
    need(
        not re.search(r"别跑|不要|暂停|只问|举例|先别|例如|比如|[?？]", text),
        "暂缓、提问或举例不会运行表格。",
    )
    # Resolve whole column names before interpreting natural-language action words.
    prefix = re.compile(
        r"^(?:并且|并|请|帮我|给我|计算出|计算|分析|求出|求|找出|找|比较|统计|给出|查看|列出|核对|确定|和|再)+"
    )
    matcher = re.compile("|".join(sorted(ALIASES, key=len, reverse=True)))
    result = []
    for clause in re.split("[,，;；\n]+", text):
        clause = prefix.sub("", clause)
        if clause.endswith("的" + label):
            clause = clause[: -(len(label) + 1)]
        options = []
        for match in matcher.finditer(clause):
            left = clause[: match.start()].removesuffix("的")
            if not left:
                continue
            right = clause[match.start() :]
            actions = re.split(r"(?:和|及|与|、|并求|以及)", right)
            if not all(a in ALIASES for a in actions):
                continue
            try:
                node = expression(left, cols)
            except ValueError:
                continue
            options.append((node, [ALIASES[a] for a in actions]))
        need(
            len(options) == 1,
            "请明确每项的列、公式和运算，例如“求收入/成本的最大值，求时延的平均值和中位数”。未执行未识别的条件。",
        )
        node, actions = options[0]
        result.extend((node, action) for action in actions)
    need(1 <= len(result) <= 6 and len(set(result)) == len(result), "一次可指定 1 至 6 个不同指标。")
    return result


def combine(op, values):
    if op == "abs":
        return [abs(x) for x in values[0]]
    out = []
    for i, (x, y) in enumerate(zip(*values, strict=True), 2):
        if op == "/":
            need(y != 0, f"第 {i} 行分母为零，请核对原始表格。")
            v = x / y
        elif op == "*":
            v = x * y
        elif op == "+":
            v = x + y
        else:
            need(op == "-", "未知列运算")
            v = x - y
        need(abs(v) <= 10**30 and v.denominator <= 10**32, "表达式结果超出复算精度。")
        out.append(v)
    return out


def series(node, cols, memo):
    if node not in memo:
        if node[0] == "col":
            memo[node] = cols[node[1]]
        else:
            memo[node] = combine(node[0], [series(child, cols, memo) for child in node[1:]])
    return memo[node]


def reduce_values(values, labels, op, method):
    need(method in METHODS and op in ACTIONS, "未知分析工具。")
    need(op != "趋势" or method == "逐项", "趋势必须按原表顺序核对。")
    ordered = sorted(values) if method == "排序" else values
    locations = []
    if op in {"最小值", "最大值"}:
        value = (
            (min if op == "最小值" else max)(ordered)
            if method == "逐项"
            else ordered[0 if op == "最小值" else -1]
        )
        locations = [name for name, v in zip(labels, values, strict=True) if v == value]
    elif op == "合计":
        value = sum(ordered)
    elif op == "平均值":
        value = sum(ordered) / len(ordered)
    elif op == "中位数":
        value = median(ordered)
    elif op == "极差":
        value = max(ordered) - min(ordered) if method == "逐项" else ordered[-1] - ordered[0]
    else:
        changes = [(b > a) - (b < a) for a, b in pairwise(values)]
        value = "/".join(str(changes.count(k)) for k in [1, 0, -1])
    return dict(exact=str(value), labels=locations)


def reproduce(folder):
    label, ids, columns = sheet((folder / "input.csv").read_text(encoding="utf-8"))
    receipt = json.loads((folder / "evidence.json").read_text(encoding="utf-8"))
    items = goals(receipt["goal"], label, columns)
    memo = {}
    for (node, op), row in zip(items, receipt["results"], strict=True):
        need(row["formula"] == title(node) and row["operation"] == op, "目标与记录不一致")
        measured = series(node, columns, memo)
        need(row["series"] == list(map(str, measured)), "表内数据发生变化")
        value = reduce_values(measured, ids, op, row["method"])
        need(value == row["value"], "结果复算不符")
        print(row["formula"], op, value["exact"], *value["labels"])
    print("复算完成", len(items))


if __name__ == "__main__":
    reproduce(Path(__file__).resolve().parent)
