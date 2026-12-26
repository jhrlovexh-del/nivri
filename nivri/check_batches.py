"""Transfer a learned arithmetic relation only to explicit, non-overlapping quantities."""

import csv
import io
import json
import re
import subprocess
from fractions import Fraction

from . import check_program as cp
from . import check_search as search
from .store import digest, require

UNITS = {"毫秒": 1, "秒": 1000, "分钟": 60000, "件": 1}
TERMS = ("大于", "不少于", "小于", "不超过")
SCHEMAS = {
    "合格件数": (
        "件",
        ("批次", "总件数", "未送检", "送检不合格"),
        "已送检的每件均有结论，未送检与送检不合格不能重叠。",
    ),
    "可用时长": (
        "毫秒",
        ("场次", "总时长", "未接通", "接通后中断"),
        "一个时段恰分为未接通、接通后中断、可用三类时间。",
    ),
    "非调用时长": (
        "毫秒",
        ("任务", "总时长", "执行串行调用", "复核串行调用", "误差上限"),
        "执行、复核均为串行计时，不重叠。误差上限须包含总时长与两段计时的全部误差。",
    ),
}
NUMBER = r"(?:0|[1-9][0-9]{0,11})(?:\.[0-9]{1,8})?"
UNIT = r"(?:毫秒|秒|分钟|件)"
GOAL = re.compile(
    r"(?:请)?(?:逐行)?(?:核对|检查|判断)\s*(合格件数|可用时长|非调用时长)\s*是否\s*"
    rf"(?:达标|(大于|不少于|小于|不超过)\s*({NUMBER})\s*({UNIT}))[。？?]?"
)
FORMAT = "请逐行核对名称、数量、单位和扣减范围。需要同一量纲、完整数据及互斥的扣减。"
TITLE = "请说明要核对的量、比较方向和门槛。未给门槛时可写「核对合格件数是否达标」。"


def quantity(raw, unit, base):
    require(unit in UNITS and (unit == "件") == (base == "件"), FORMAT)
    require(re.fullmatch(NUMBER, raw), FORMAT)
    value = Fraction(raw) * UNITS[unit]
    require(
        value.denominator == 1 and value <= cp.MAX,
        "件数必须是整数。时长须能精确换算成整毫秒。数值不能超过一万亿。",
    )
    return value.numerator


def prepare(goal, table):
    require(isinstance(goal, str) and len(goal) <= 160, TITLE)
    parsed = GOAL.fullmatch(goal.strip())
    require(parsed, TITLE)
    title, relation, raw, threshold_unit = parsed.groups()
    unit, names, condition = SCHEMAS[title]
    cutoff = quantity(raw, threshold_unit, unit) if raw else None
    op = TERMS.index(relation) if relation else 1
    require(isinstance(table, str) and 0 < len(table) <= 6000, FORMAT)
    try:
        records = [
            [v.strip() for v in row]
            for row in csv.reader(io.StringIO(table.strip().lstrip("\ufeff")), strict=True)
        ]
    except csv.Error as exc:
        raise ValueError(FORMAT) from exc
    require(
        2 <= len(records) <= 49 and len(records[0]) == len(names) and records[0][0] == names[0], FORMAT
    )
    units = []
    for label, col in zip(names[1:], records[0][1:], strict=True):
        match = re.fullmatch(
            re.escape(label) + rf"\(({UNIT})\)", col.replace("（", "(").replace("）", ")")
        )
        require(match, FORMAT)
        units.append(match[1])
    rows = []
    seen = set()
    for index, row in enumerate(records[1:], 2):
        require(len(row) == len(names), f"第 {index} 行字段数不符。")
        name = row[0]
        require(
            re.fullmatch(r"[a-zA-Z0-9\u4e00-\u9fff][a-zA-Z0-9\u4e00-\u9fff._-]{0,35}", name)
            and name.casefold() not in seen,
            "第一列用不重复的中英文或数字短名称。",
        )
        seen.add(name.casefold())
        total, first, second, *error = [
            quantity(v, u, unit) for v, u in zip(row[1:], units, strict=True)
        ]
        radius = error[0] if error else 0
        require(
            first + second <= total and total + radius <= cp.MAX,
            f"第 {index} 行扣减超过总量或超出范围。",
        )
        rows.append(dict(name=name, total=total, first=first, second=second, radius=radius))
    return dict(
        title=title,
        condition=condition,
        unit=unit,
        columns=list(names),
        op=op,
        cutoff=cutoff,
        rows=rows,
    )


def select(code):
    """Try every learned expression on conservation boundaries before inspecting live results."""
    cp.validate_program(code)
    candidates = {}
    for i, terms in enumerate(code["value"]):
        probes = [(7, 0, 0, 7), (9, 9, 0, 0), (11, 0, 11, 0), (0, 0, 0, 0)]
        if all(cp.amount(terms, [i, x, y, z]) == wanted for x, y, z, wanted in probes):
            candidates.setdefault(tuple(terms), i)
    return next(iter(candidates.values())) if len(candidates) == 1 else None


def decision(x, k, op):
    if k is None:
        return 2
    return int((k < x, not k > x, k > x, not k < x)[op])


def reference(plan):
    # Count the part outside the two disjoint intervals. Do not access the learned coefficients.
    outputs = []
    for r in plan["rows"]:
        start = r["first"]
        end = r["total"] - r["second"]
        center = end - start
        radius = r["radius"]
        outputs.extend(
            [
                [x, decision(x, plan["cutoff"], plan["op"])]
                for x in (max(0, center - radius), center, center + radius)
            ]
        )
    return outputs


def run(plan, code, index):
    inputs = []
    for item in plan["rows"]:
        a, b, c, d = [item[k] for k in ("total", "first", "second", "radius")]
        inputs.extend(
            [index, v, b, c, plan["op"], plan["cutoff"]] for v in (max(b + c, a - d), a, a + d)
        )
    return search.isolate(dict(op="run", program=code, rows=inputs))


def failure_reason(error, fallback):
    """Only a typed cause can support an environment diagnosis. Drop payload and stderr."""
    seen = set()
    while error is not None and id(error) not in seen and len(seen) < 8:
        seen.add(id(error))
        if isinstance(error, (subprocess.TimeoutExpired, TimeoutError)):
            return "timeout"
        if isinstance(error, (subprocess.SubprocessError, OSError)):
            return "worker"
        if isinstance(error, (json.JSONDecodeError, UnicodeError)):
            return "invalid_output"
        error = error.__cause__
    return fallback


def comparable(actual, expected):
    return (
        type(actual) is list
        and len(actual) == len(expected)
        and all(
            type(row) is list
            and len(row) == 2
            and all(type(n) is int for n in row)
            and row[0] >= 0
            and row[1] in (0, 1, 2)
            for row in actual
        )
    )


def measure(plan, code=None):
    expected = reference(plan)
    answers = expected
    mode = "direct"
    reason = None
    if code is not None:
        try:
            index = select(code)
            if index is None:
                mode, reason = "reverted", "unsupported"
            else:
                actual = run(plan, code, index)
                if not comparable(actual, expected):
                    mode, reason = "reverted", "invalid_output"
                elif digest(actual) == digest(expected):
                    answers, mode = actual, "checked"
                else:
                    mode, reason = "reverted", "disagreement"
        except (
            ValueError,
            KeyError,
            TypeError,
            ArithmeticError,
            IndexError,
            RecursionError,
            subprocess.SubprocessError,
            OSError,
        ) as exc:
            mode, reason = "reverted", failure_reason(exc, "execution")
    rows = []
    for n, source in enumerate(plan["rows"]):
        low, middle, high = answers[n * 3 : n * 3 + 3]
        split = low[1] != high[1]
        why = "no_threshold" if plan["cutoff"] is None else "uncertain" if split else "consistent"
        rows.append(
            dict(
                source,
                value=middle[0],
                low=low[0],
                high=high[0],
                why=why,
                decision=search.LABEL[2 if split else middle[1]],
            )
        )
    return dict(
        rows=rows,
        mode=mode,
        reason=reason,
        calls=0,
        comparison=TERMS[plan["op"]] if plan["cutoff"] is not None else None,
        cutoff=plan["cutoff"],
        unit=plan["unit"],
        condition=plan["condition"],
        title=plan["title"],
        columns=plan["columns"],
    )
