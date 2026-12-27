"""A bounded choice problem. Conditions and source rows remain addressable after deliberation."""

import csv
import io
import operator
import re
from dataclasses import dataclass
from fractions import Fraction

from . import action_intent, selection_ruling
from .store import require

VERSION = "material-selection/1"
UNITS = {
    "毫秒": ("time", 1),
    "秒": ("time", 1000),
    "分钟": ("time", 60000),
    "小时": ("time", 3600000),
    "天": ("time", 86400000),
    "周": ("time", 604800000),
    "B": ("bytes", 1),
    "KB": ("bytes", 1000),
    "MB": ("bytes", 10**6),
    "GB": ("bytes", 10**9),
    "Hz": ("hertz", 1),
    "kHz": ("hertz", 1000),
    "MHz": ("hertz", 1000000),
    "GHz": ("hertz", 10**9),
}
RELATIONS = {
    "不超过": "<=",
    "至多": "<=",
    "不高于": "<=",
    "不大于": "<=",
    "最多": "<=",
    "小于": "<",
    "低于": "<",
    "少于": "<",
    "不少于": ">=",
    "不低于": ">=",
    "至少": ">=",
    "不小于": ">=",
    "大于": ">",
    "超过": ">",
    "高于": ">",
    "多于": ">",
    "等于": "=",
    "<=": "<=",
    ">=": ">=",
    "=": "=",
    "<": "<",
    ">": ">",
    "≤": "<=",
    "≥": ">=",
}
OP = {"<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge, "=": operator.eq}
RANK = {"最高": 1, "最大": 1, "最多": 1, "最短": -1, "最低": -1, "最少": -1, "最小": -1}
NUMBER = r"(?:0|[1-9][0-9]{0,9})(?:\.[0-9]{1,6})?"
UNIT = r"[a-zA-Z\u4e00-\u9fff%]{1,8}"
ID = r"[a-zA-Z\u4e00-\u9fff0-9][a-zA-Z\u4e00-\u9fff0-9_.-]{0,19}"
MISSING = "?"
OUTCOMES = ("并列", "均不满足", "待补证")
FORMAT = "需要两至八个方案和来源。首两列为方案、来源，其后逐列写量名和括号内单位。缺值填 ?。"
INSTRUCTION = "请明确要选出的方案。先写含单位的约束，最后指定一个最高或最低指标。"
LIMIT = 3200


@dataclass(frozen=True)
class Problem:
    goal: str
    names: list
    units: dict
    limits: dict
    rank: str
    direction: int
    preference: str | None
    options: list
    facts: dict
    material: str


def scale(unit):
    return UNITS.get(unit, (unit, 1))


def numeric(raw, unit):
    require(re.fullmatch(NUMBER, raw) is not None, FORMAT)
    value = Fraction(raw)
    require(unit != "%" or value <= 100, "百分率必须在零到一百之间。")
    return value * scale(unit)[1]


def labels(raw):
    require(isinstance(raw, str) and 0 < len(raw) <= LIMIT, FORMAT)
    try:
        records = [
            [s.strip() for s in row]
            for row in csv.reader(io.StringIO(raw.strip().lstrip("\ufeff")), strict=True)
        ]
    except csv.Error as e:
        raise ValueError(FORMAT) from e
    require(
        3 <= len(records) <= 17 and records[0][:2] == ["方案", "来源"] and 3 <= len(records[0]) <= 8,
        FORMAT,
    )
    units = {}
    for title in records[0][2:]:
        name = re.fullmatch(rf"({ID})\(({UNIT})\)", title.replace("（", "(").replace("）", ")"))
        require(name and name[1] not in units and name[1] not in ("方案", "来源"), FORMAT)
        units[name[1]] = name[2]
    facts = {}
    options = []
    printed = [",".join(records[0])]
    for index, row in enumerate(records[1:], 1):
        require(len(row) == len(units) + 2 and all(re.fullmatch(ID, x) for x in row[:2]), FORMAT)
        code, source = row[:2]
        require(code not in OUTCOMES, FORMAT)
        if code not in options:
            require(code.casefold() not in {k.casefold() for k in options}, FORMAT)
            options.append(code)
        printed.append(f"R{index} " + ",".join(row))
        for j, ((field, unit), cell) in enumerate(zip(units.items(), row[2:], strict=True), 1):
            value = None if cell == MISSING else numeric(cell, unit)
            facts[f"R{index}C{j}"] = dict(
                option=code, source=source, name=field, value=value, raw=cell, unit=unit
            )
    require(2 <= len(options) <= 8, FORMAT)
    return units, options, facts, "\n".join(printed)


def statement(text, units, options):
    intent = action_intent.inspect(text)
    require(intent.kind == "specified", intent.reason)
    require(not re.search(r"[0-9]\s+[0-9]", text), INSTRUCTION)
    _, phrase = selection_ruling.split(text)
    phrase = phrase.rstrip("。！")
    preference = None
    if initial := re.search(rf"[，,。；;](?:初选|原选|倾向)({ID})$", phrase):
        preference = initial[1]
        require(preference in options, "初选不在本次方案表中。")
        phrase = phrase[: initial.start()]
    phrase = re.sub(r"^(?:请)?(?:帮我)?(?:从这些方案中|从中)?", "", phrase)
    verb = r"(?:筛选出|选出|选择|推荐|找出|挑选|挑出)"
    if goal := re.fullmatch(verb + r"(.+?)(?:的)?方案", phrase):
        text = goal[1]
    else:
        goal = re.fullmatch(r"在(.+?)(?:的)?条件下[，,]?" + verb + r"(.+?)(?:的)?方案", phrase)
        require(goal, INSTRUCTION)
        text = goal[1] + "、" + goal[2]
    clauses = re.split(r"(?:[，,、](?:并且|且)?|并且|且|同时)", text)
    require(1 <= len(clauses) <= 5, INSTRUCTION)
    ranks = [(f, d) for f in units for word, d in RANK.items() if clauses[-1] == f + word]
    require(len(ranks) == 1, INSTRUCTION)
    limits = {}
    for clause in clauses[:-1]:
        matches = []
        for f, u in units.items():
            for word, op in RELATIONS.items():
                if match := re.fullmatch(re.escape(f + word) + rf"({NUMBER})({UNIT})", clause):
                    require(scale(u)[0] == scale(match[2])[0], "单位不一致，未执行。")
                    matches.append((f, op, numeric(match[1], match[2]), match[1] + match[2]))
        require(len(matches) == 1 and matches[0][0] not in limits, INSTRUCTION)
        name, op, k, spelling = matches[0]
        limits[name] = (op, k, spelling)
    return limits, *ranks[0], preference


def prepare(goal, raw):
    units, options, facts, material = labels(raw)
    limits, rank, sign, preferred = statement(goal, units, options)
    return Problem(goal, list(units), units, limits, rank, sign, preferred, options, facts, material)


def by_cell(task, option, name):
    return {k: v for k, v in task.facts.items() if v["option"] == option and v["name"] == name}


def observation(task, option, name):
    entries = by_cell(task, option, name)
    known = {v["value"] for v in entries.values()} - {None}
    if len(known) != 1:
        return None, None
    value = known.pop()
    return value, next(k for k, v in entries.items() if v["value"] == value)


def judge(t):
    missing = {}
    why = {}
    ranking = {}
    uncertain = {}
    feasible = []
    for name in t.options:
        failed = []
        missing[name] = []
        for field, (relation, threshold, _) in t.limits.items():
            value, key = observation(t, name, field)
            if value is None:
                missing[name].append(field)
            elif not OP[relation](value, threshold):
                failed.append(key)
        if failed:
            why[name] = failed
            continue
        merit, key = observation(t, name, t.rank)
        if merit is None:
            if t.rank not in missing[name]:
                missing[name].append(t.rank)
        else:
            ranking[name] = merit * t.direction
        if missing[name]:
            uncertain[name] = missing[name]
        else:
            feasible.append(name)
    ordered = sorted(feasible, key=ranking.get, reverse=True)
    best = ranking[ordered[0]] if ordered else None
    top = [k for k in ordered if ranking[k] == best]
    issues = {
        k: v for k, v in uncertain.items() if best is None or k not in ranking or ranking[k] >= best
    }
    choice = "待补证" if issues else "均不满足" if not top else "并列" if len(top) > 1 else top[0]
    return dict(
        decision=choice,
        shortlist=top,
        reserve=ordered[len(top) :],
        issues=issues,
        why=why,
        uncertain=uncertain,
        disqualified=list(why),
        sources=len({f["source"].casefold() for f in t.facts.values()}),
    )


def independently(t):
    # Check every contender directly against every other one. No rankings from the first pass.
    decisions = {}
    absent = {}
    values = {}
    for candidate in t.options:
        axes = {}
        for row in t.facts.values():
            if row["option"] == candidate and row["value"] is not None:
                axes.setdefault(row["name"], set()).add(row["value"])
        known = {k: next(iter(xs)) for k, xs in axes.items() if len(xs) == 1}
        limits = []
        for name, (op, bar, _) in t.limits.items():
            if name not in known:
                continue
            diff = known[name] - bar
            limits.append(
                {"<": diff < 0, ">": diff > 0, "<=": not diff > 0, ">=": not diff < 0, "=": diff == 0}[
                    op
                ]
            )
        if False in limits:
            continue
        needed = [k for k in dict.fromkeys([*t.limits, t.rank]) if k not in known]
        if needed:
            absent[candidate] = needed
        if t.rank in known:
            values[candidate] = known[t.rank]
        decisions[candidate] = not needed

    def dominates(a, b):
        if b not in values or not decisions[a]:
            return False
        return values[a] > values[b] if t.direction == 1 else values[a] < values[b]

    frontier = [c for c in decisions if not any(dominates(other, c) for other in decisions)]
    unresolved = {c: absent[c] for c in frontier if c in absent}
    picks = [c for c in frontier if c not in absent]
    return picks, unresolved


def certified(task):
    answer = judge(task)
    require(
        independently(task) == (answer["shortlist"], answer["issues"]),
        "两种核算没有得到相同的候选和补证范围。",
    )
    return answer
