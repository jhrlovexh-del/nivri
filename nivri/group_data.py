"""Freeze groups before opening a single value to the program synthesizer."""

import csv
import io
import re
from dataclasses import dataclass
from fractions import Fraction

from . import table_replay
from .store import digest, require

VERSION = "group-tool/1"
REUSE = "group-use/1"
LOAN = "group-transfer/1"
LIBRARY = "library-transfer/1"
TEAM_VERSION = "group-team/1"
ASSISTED = "group-team/2"
TRIALS = "group-team/3"
CONTRAST = "group-team/4"
DISCOVERY_V1 = "group-team/5"
DISCOVERY_V2 = "group-team/6"
DISCOVERY_V3 = "group-team/7"
DISCOVERY = "group-team/8"
PUBLIC = "public-tool/1"
INFERRED = (DISCOVERY_V1, DISCOVERY_V2, DISCOVERY_V3, DISCOVERY, PUBLIC)
TESTED = (TRIALS, *INFERRED)
AIDED = (ASSISTED, CONTRAST)
TRIAL_BUDGET = 4
TEAM_VERSIONS = (TEAM_VERSION, ASSISTED, TRIALS, CONTRAST, *INFERRED)
BUDGET = 5
WITH_TOOL = 6
START = r"(?:请|麻烦)?(?:帮我|给我|帮忙)?"
TEAM = r"(?:让|由|组织|安排)?(?:两名本机成员|本机团队|本机两名成员)(?:一起|共同|协作)?"
MISSING = "请在项目中提供分组样例，或在目标下一行贴 CSV。首列分组，末列是目标值，中间放 1 至 4 列数字。"
STALE = "分组目标、原始样例或程序版本已变，请重新预览。"
BAD = "无法核实分组工具的程序、留出结果或回执，已停止交付。"
TITLE = "从样例开发分组工具"
NUMERIC = re.compile(
    r"(?:[+-]?(?:[0-9]{1,12}(?:\.[0-9]{1,10})?|\.[0-9]{1,10})|[+-]?[0-9]{1,12}/[1-9][0-9]{0,11})"
)
FIELD = r"[A-Za-z_\u4e00-\u9fff][A-Za-z0-9_\u4e00-\u9fff]{0,23}"
TARGET = FIELD + r"(?:%|\(%\))?"
SAMPLE = r"(?:根据|从|利用|用|参考)(?:本次|当前|这些|已有|下面的?)?(?:项目中?的?)?(?:分组)?(?:样例|示例|样本|例子)(?:中|来)?[，,]?"
CREATE = r"(?:写|编写|做|创建|生成|开发|研制)(?:出)?(?:一[个份段款])?(?:可复用的?)?"
TOOL = r"(?:Python)?(?:小)?(?:工具|程序|脚本)"
SUBJECT = r"(?:(?:本项目|这个项目|当前项目|项目|这张|这个|当前|所附|下面|这份)的?)?(?:分组)?(?:表格?|数据|样例|样本|示例)(?:中|里)?的?"
FIND = r"(?:找出|发现|推导出?|归纳出?|总结出?|分析出?|弄清楚?)"
REUSABLE = r"(?:一[个份款段])?(?:(?:(?:以后|今后)(?:也|还)?(?:可以|能|可)(?:继续|重复|反复)?用|可(?:重复使用|反复使用|复用|复算)|能(?:复用|反复用|重复用|复算))的?)?"
DISCOVER = re.compile(
    START + rf"(?:{TEAM})?(?:(?:从|根据|用|利用){SUBJECT}[，,]?)?"
    rf"(?:{FIND}(?:{SUBJECT})?|把{SUBJECT})(?:分组)?(?:计算|统计)?(?:规律|公式|规则|方法)"
    rf"[，,。]?(?:并且?|再|然后)?(?:把它|将它)?(?:做成|写成|变成|生成|做出|写出|开发出?){REUSABLE}{TOOL}[。.!！]?",
    re.I,
)
PURPOSE = rf"按({FIELD})(?:分组)?(?:来)?(?:计算|求出|统计|汇总)({TARGET})"
BORROW = r"(?:使用|用|借用|核验|验证)(?:已授权|已分享|借入)(?:的)?(?:分组)?方法[，,]?"
USAGE = "可写「请根据项目样例，生成按测点计算有效速率的 Python 工具」。目标中的两列要和表头一致。"


def input_fingerprint(rows):
    return digest(sorted([list(map(str, row)) for row in rows]))


@dataclass(frozen=True)
class Case:
    name: str
    rows: tuple[tuple[Fraction, ...], ...]
    value: Fraction | None
    lines: tuple[int, ...]

    def fingerprint(self):
        return input_fingerprint(self.rows)


@dataclass(frozen=True)
class Sheet:
    header: tuple[str, ...]
    development: tuple[Case, ...]
    reserved: tuple[Case, ...]
    pending: tuple[Case, ...]

    @property
    def fields(self):
        return self.header[1:-1]

    @property
    def percent(self):
        return "%" in self.header[-1]


def discovering(text):
    return DISCOVER.fullmatch(re.sub(r"\s+", "", text)) is not None


def requested(text):
    return (
        discovering(text)
        or borrowing(text)
        or bool(re.search(r"样例|示例|样本|例子", text) and re.search(TOOL, text, re.I))
    )


def borrowing(text):
    return bool(re.match(START + BORROW, re.sub(r"\s+", "", text)))


def teamed(text):
    return discovering(text) or bool(re.match(START + TEAM, re.sub(r"\s+", "", text)))


def _labels(row):
    return tuple(s.strip().replace("（", "(").replace("）", ")") for s in row)


def header(table):
    require(type(table) is str and 0 < len(table) <= 6000, MISSING)
    try:
        header = next(csv.reader(io.StringIO(table.removeprefix("\ufeff"), newline=""), strict=True))
    except (csv.Error, StopIteration):
        raise ValueError(MISSING) from None
    require(3 <= len(header) <= 6, MISSING)
    return _labels(header)


def inferred_columns(table):
    names = header(table)
    return names[0], names[-1]


def instruction(text, table=None):
    if discovering(text):
        return inferred_columns(table) if table is not None else (None, None)
    command = re.sub(r"\s+", "", text).replace("（", "(").replace("）", ")")
    start = START + (TEAM if teamed(text) else "")
    end = r"[。.!！]?"
    if borrowing(text):
        found = re.fullmatch(START + BORROW + PURPOSE + end, command)
        require(found, "请只写一项核验目标，例如「请用已授权方法，按区域计算上界」。")
        key, target = found.groups()
        return key.removesuffix("分组"), target
    # A literal column can itself end in 分组 or contain the operation name.
    # A comma separates the complete key from the verb without stripping it.
    literal = re.fullmatch(
        start + rf"{SAMPLE}{CREATE}按({FIELD})[，,]计算({TARGET})的{TOOL}" + end, command, re.I
    )
    if literal:
        return literal.groups()
    for pattern in (
        rf"{SAMPLE}{CREATE}{PURPOSE}的{TOOL}",
        rf"{SAMPLE}{CREATE}{TOOL}[，,]?(?:用于|来)?{PURPOSE}",
        rf"{SAMPLE}{PURPOSE}[，,]?(?:并)?{CREATE}{TOOL}",
        rf"{CREATE}{TOOL}[，,]?{SAMPLE}{PURPOSE}",
    ):
        matched = re.fullmatch(start + pattern + end, command, re.I)
        if matched:
            key, target = matched.groups()
            return key.removesuffix("分组"), target
    raise ValueError(USAGE)


def number(raw, line):
    require(NUMERIC.fullmatch(raw), f"第 {line} 行数字不完整。可填有限小数或分数，单位写在列名中。")
    return Fraction(raw)


def read(text, key, target, *, inputs_only=False):
    require(type(text) is str and 0 < len(text) <= 6000, MISSING)
    try:
        rows = list(csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""), strict=True))
    except csv.Error:
        raise ValueError("分组样例的 CSV 引号或分隔符有误。") from None
    if inputs_only:
        require(
            2 <= len(rows) <= 129 and 2 <= len(rows[0]) <= 5,
            "请提供分组列和一至四个输入列，至多 128 行数据，不含目标列。",
        )
        rows[0].append(target)
        for row in rows[1:]:
            row.append("")
    else:
        require(2 <= len(rows) <= 129 and 3 <= len(rows[0]) <= 6, MISSING)
    names = _labels(rows[0])
    if key is target is None and not inputs_only:
        key, target = inferred_columns(text)
    require(names[0] == key and names[-1] == target, "请核对首列分组名与末列目标名。" + USAGE)
    require(
        len({s.casefold() for s in names}) == len(names)
        and all(re.fullmatch(FIELD, s) for s in names[:-1])
        and re.fullmatch(TARGET, names[-1]),
        "请使用不同的简短表头。目标列表示百分数时可加 (%)。",
    )
    require("%" not in target or len(names) >= 4, "归纳百分比需要至少两列数值作比较。")
    groups = {}
    labels = {}
    for i, src in enumerate(rows[1:], 2):
        row = [v.strip() for v in src]
        require(
            len(row) == len(names)
            and table_replay.LABEL.fullmatch(row[0])
            and not any("\n" in s or "\r" in s for s in src),
            f"第 {i} 行组名或列数有误，未跳过。",
        )
        name = row[0]
        r = tuple(number(raw, i) for raw in row[1:-1])
        groups.setdefault(name, []).append((i, r))
        require(len(groups[name]) <= 32 and len(groups) <= 32, "一次最多 32 组，每组至多 32 条记录。")
        if row[-1]:
            label = number(row[-1], i)
            require(labels.setdefault(name, label) == label, f"{name} 组参考值不一致，请更正。")
    seen = set()
    training = []
    pending = []
    for name, g in groups.items():
        case = Case(name, tuple(r for _, r in g), labels.get(name), tuple(n for n, _ in g))
        if case.value is None:
            pending.append(case)
            continue
        fp = case.fingerprint()
        require(fp not in seen, "有改名或换序的相同组。请用不同的有答案样例核对。")
        seen.add(fp)
        training.append(case)
    if inputs_only:
        require(not training and pending, BAD)
        return Sheet(names, (), (), tuple(pending))
    require(len(training) >= 5, "至少需要 5 个不同的有答案组，每组末列填一次。最后两组用于留出核对。")
    return Sheet(names, tuple(training[:-2]), tuple(training[-2:]), tuple(pending))
