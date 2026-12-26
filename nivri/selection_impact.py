"""Compare two sets of observations, never two generated summaries."""

from collections import defaultdict

from . import selection_data as data
from .store import require


def _cells(task):
    # The same option can have multiple measurements, even by one source.
    groups = defaultdict(list)
    for cell in task.facts.values():
        key = cell["option"], cell["source"], cell["name"]
        groups[key].append(cell["raw"] + cell["unit"] if cell["value"] is not None else cell["raw"])
    return {key: sorted(values) for key, values in groups.items()}


def _change(left, right):
    return [
        dict(
            row=name + " · " + source,
            column=metric,
            before="、".join(left.get(key, ())) or None,
            after="、".join(right.get(key, ())) or None,
        )
        for key in dict.fromkeys([*left, *right])
        if left.get(key) != right.get(key)
        for name, source, metric in [key]
    ]


def _summary(answer):
    decision = answer["decision"]
    if decision in ("并列", "待补证") and answer["shortlist"]:
        decision += "，已具备条件的首选为" + "、".join(sorted(answer["shortlist"]))
    for name, fields in sorted(answer["issues"].items()):
        decision += "，需核对" + name + "的" + "、".join(sorted(fields))
    return decision


def _condition(task, answer, option):
    if option not in task.options:
        return "无此候选"
    failures = answer["why"].get(option)
    if failures:
        fields = sorted(task.facts[key]["name"] for key in failures)
        return "未满足 " + "、".join(
            name + " " + task.limits[name][0] + " " + task.limits[name][2] for name in fields
        )
    if option in answer["uncertain"]:
        return "缺值或冲突，核对" + "、".join(sorted(answer["uncertain"][option]))
    if option in answer["shortlist"]:
        return "并列首选" if len(answer["shortlist"]) > 1 else "合格首选"
    # Equal measurements have the same rank regardless of file order.
    value, _ = data.observation(task, option, task.rank)
    ahead = sum(
        data.observation(task, other, task.rank)[0] * task.direction > value * task.direction
        for other in (*answer["shortlist"], *answer["reserve"])
    )
    return f"合格候补，排名第 {ahead + 1}"


def compare(run, table):
    before = data.prepare(run["goal"], run["table"])
    after = data.prepare(run["goal"], table)
    require(
        {k: data.scale(v)[0] for k, v in before.units.items()}
        == {k: data.scale(v)[0] for k, v in after.units.items()},
        "指标或量纲已变，请重新指定选型目标。",
    )
    left, right = data.certified(before), data.certified(after)
    cells = _change(_cells(before), _cells(after))
    changes = []

    def add(formula, a, b, touched):
        changes.append(dict(formula=formula, before=a, after=b, changed=a != b, inputs_changed=touched))

    used = {*before.limits, before.rank}
    relevant = [row for row in cells if row["column"] in used]
    add("选型结论", _summary(left), _summary(right), bool(relevant))
    for option in dict.fromkeys([*before.options, *after.options]):
        a = _condition(before, left, option)
        b = _condition(after, right, option)
        touched = any(row["row"].startswith(option + " · ") for row in relevant)
        if touched or a != b:
            add(option + " · 资格与排序", a, b, touched)
    return changes, cells
