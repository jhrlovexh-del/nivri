"""Explicit single-column operations are requirements, not guesses by a worker."""

from fractions import Fraction as F
from statistics import mean, median

from . import group_rules as rules
from .store import require

TERMS = {
    "sum": ("合计", "总和", "求和"),
    "mean": ("平均", "平均值", "均值"),
    "median": ("中位", "中位数"),
    "low": ("最低", "最小", "最小值"),
    "high": ("最高", "最大", "最大值"),
    "span": ("极差", "峰峰值"),
}
UNITS = (
    "ms",
    "us",
    "ns",
    "s",
    "mW",
    "W",
    "mV",
    "V",
    "mA",
    "A",
    "kWh",
    "km",
    "cm",
    "mm",
    "m",
    "kg",
    "g",
    "kHz",
    "MHz",
    "Hz",
    "KB",
    "MB",
    "GB",
)
REFERENCE = {
    "mean": mean,
    "median": median,
    "high": max,
    "low": min,
    "sum": sum,
    "span": lambda row: max(row) - min(row),
}


def declared(sheet):
    if sheet.percent or len(sheet.fields) != 1:
        return None
    field = sheet.fields[0]
    target = sheet.header[-1]

    def split(label):
        for unit in sorted(UNITS, key=len, reverse=True):
            if label.endswith(unit):
                stem = label.removesuffix(unit).removesuffix("_")
                if stem and any("\u4e00" <= c <= "\u9fff" for c in stem):
                    return stem, unit
        return label, None

    stem, original = split(field)
    subject, requested = split(target)
    names = {field, stem}
    picked = set()
    for operation, terms in TERMS.items():
        for word in terms:
            if (
                target == word
                or subject == word
                or any(
                    form in (word + name, name + word, name + "的" + word)
                    for name in names
                    for form in (target, subject)
                )
            ):
                require(
                    not requested or requested == original,
                    "原始列与目标列的单位不相符，不能直接计算。请先核实单位。",
                )
                picked.add(operation)
    if len(picked) == 1:
        return ("single", picked.pop(), 0)
    return None


def oracle(rule, rows):
    """A separate standard-library calculation over a single column."""
    if rule == ("count",):
        return F(len(rows))
    return F(REFERENCE[rule[1]]([row[0] for row in rows]))


def check(sheet):
    rule = declared(sheet)
    if not rule:
        return None
    formula = rules.wording(rule, sheet.fields, False)
    for group in sheet.development:
        actual = oracle(rule, group.rows)
        positions = "、".join(map(str, group.lines))
        require(
            actual == group.value,
            f"目标明确要求{formula}。第 {positions} 行算得 {actual}，参考值为 {group.value}。请核对目标、原始行或单位。未开启留出组。",
        )
    return rule
