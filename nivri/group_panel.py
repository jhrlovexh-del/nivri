"""Independent local proposals and executable objections. No case names or reserved targets."""

import ast
from fractions import Fraction
from itertools import islice

from . import group_checker as checker
from . import group_lab as lab
from . import group_rules as rules
from . import mission_flow, selection_panel
from .group_data import BAD
from .store import require

BLIND = "算法独答"
CHALLENGE = "开发反例"
REVISE = "算法返工"
REVIEW = "程序复核"
HOLD = "暂缓"
NONE = "未发现"
INVALID = "无有效回件"
CHOICE = selection_panel.choices


def parse(reply, schema):
    if reply.get("finish") == "length":
        return {}
    return selection_panel.parse(reply["text"], schema)


def forms(fields, percent):
    """Enumerate structures independently of examples and the system's chosen algorithm."""
    menu = {}
    for rule in rules.space(len(fields), percent):
        columns = [i for i in rule if type(i) is int]
        if len(fields) == 1:
            key = (rules.wording(rule, fields, percent),)
        else:
            names = [""] * len(fields)
            for index, name in zip(columns, ("X", "Y"), strict=False):
                names[index] = name
            key = (rules.wording(rule, names, percent), *(fields[i] for i in columns))
        require(key not in menu, BAD)
        menu[key] = rule
    selectors = {"algorithm": CHOICE([*(entry[0] for entry in menu), HOLD])}
    if len(fields) > 1:
        selectors.update(left=CHOICE([*fields, "—"]), right=CHOICE([*fields, "—"]))
    return menu, mission_flow._object(**selectors)


def records(rows):
    return "  ".join("(" + ",".join(map(str, row)) + ")" for row in rows)


def dataset(sheet):
    packet = [f"每行按 {', '.join(sheet.fields)} 排列。箭头右侧为每组的 {sheet.header[-1]} 。"]
    for i, c in enumerate(sheet.development, 1):
        packet.append(f"G{i}  {records(c.rows)} → {c.value}")
    return "\n".join(packet)


def inspect(sheet, rule):
    program = lab.make(rule, sheet.header)
    code = checker.parse(program.source, program.header)
    errors = []
    for i, case in enumerate(sheet.development, 1):
        actual = checker.predict(code, case.rows)
        if actual != case.value:
            errors.append(
                dict(
                    group=f"G{i}",
                    value="无定义" if actual is None else str(actual),
                    expected=str(case.value),
                    size=len(case.rows),
                )
            )
    return program, sorted(errors, key=lambda e: e["size"])


def propose(ctx, sheet, role, part, parents, feedback=""):
    menu, schema = forms(sheet.fields, sheet.percent)
    instruction = "独立归纳所有样例的共同算法，选择能逐组得出正确结果的最简单算法。"
    if feedback:
        instruction = "根据复查意见重新推导算法。保证每一组都符合。"
    if len(sheet.fields) > 1:
        instruction += "left 填 X 对应列名，right 填 Y 对应列名。无该变量填—。"
    choices = "、".join(schema["properties"]["algorithm"]["enum"])
    reply = ctx.ask(
        role,
        REVISE if feedback else BLIND,
        instruction + " algorithm 选算法或暂缓。只回一个 JSON。",
        dataset(sheet) + "\n" + feedback + "可选算法　" + choices,
        schema,
        part,
        parents,
        1 if feedback else 5 - part,
        assignment="根据数字推导 " + sheet.header[-1] + " 的计算方法。",
    )
    answer = parse(reply, schema)
    identity = dict(receipt=reply["id"], role=role)
    key = tuple(
        answer[k]
        for k in schema["properties"]
        if k in answer and (k == "algorithm" or answer[k] != "—")
    )
    # Never collapse an omitted left operand into a right operand.
    invalid_order = answer.get("left") == "—" and answer.get("right") != "—"
    rule = None if invalid_order else menu.get(key)
    if not rule:
        return dict(
            identity, formula=HOLD if answer.get("algorithm") == HOLD else INVALID, rule=None, errors=[]
        )
    program, errors = inspect(sheet, rule)
    return dict(identity, formula=program.name, rule=list(rule), proof=program.proof, errors=errors)


def challenge(ctx, sheet, author, critic):
    if not author["rule"]:
        return None
    labels = [f"G{i + 1}" for i in range(len(sheet.development))]
    values = {str(case.value) for case in sheet.development} | {e["value"] for e in author["errors"]}
    schema = mission_flow._object(
        group=CHOICE([*labels, NONE, HOLD]), value=CHOICE([*sorted(values), NONE, HOLD])
    )
    reply = ctx.ask(
        critic["role"],
        CHALLENGE,
        "核对主笔算法。指出一个与样例不符的 group 并把该算法算出的结果填入 value。全都符合时两项都写未发现。可暂缓。只回 JSON。",
        dataset(sheet) + "\n主笔原稿　" + author["formula"],
        schema,
        3,
        [author["receipt"], critic["receipt"]],
        2,
        assignment="从开发组寻找能推翻原稿的反例。",
    )
    answer = parse(reply, schema)
    group = answer.get("group", INVALID)
    value = answer.get("value")
    hit = next((e for e in author["errors"] if group == e["group"] and value == e["value"]), None)
    if hit:
        status = "指出有效反例"
    elif group in (HOLD, INVALID) or value == HOLD:
        status = "没有作出判断"
    elif group == value == NONE:
        status = "漏掉反例" if author["errors"] else "开发组均符合"
    else:
        status = "组号或计算不符"
    return dict(
        receipt=reply["id"],
        role=reply["role"],
        group=group,
        value=value,
        status=status,
        confirmed=bool(hit),
    )


def correction(author, critic):
    if author["errors"]:
        error = author["errors"][0]
        note = f"原稿 {author['formula']} 在 {error['group']} 算得 {error['value']}，应为 {error['expected']}。"
    elif not author["rule"]:
        note = "原稿没有可复现的算法。"
    else:
        note = "原稿虽符合样例，仍有复杂度更低的解释。"
    if critic["rule"]:
        note += "独立提案为 " + critic["formula"] + "。请自行核实。"
    return note + "\n"


def probe(sheet, program, proposals):
    """Choose a fresh input with several distinct outcomes, ranked by prior disagreement."""
    code = checker.parse(program.source, program.header)
    avoid = {tuple(sorted(c.rows)) for c in (*sheet.development, *sheet.reserved, *sheet.pending)}
    avoid.update(tuple(sorted(rows)) for rows, _ in program.checks)
    pool = rules.space(len(sheet.fields), sheet.percent)
    rivals = [
        tuple(p["rule"]) for p in proposals if p and p["rule"] and tuple(p["rule"]) != program.rule
    ]
    for rows in islice(rules.prompts(len(sheet.fields)), 128, None):
        if tuple(sorted(rows)) in avoid:
            continue
        actual = checker.predict(code, rows)
        if actual is None:
            continue
        require(actual == rules.calculate(program.rule, rows, sheet.percent), BAD)
        if rivals and rules.calculate(rivals[0], rows, sheet.percent) == actual:
            continue
        candidates = {str(actual)}
        for rule in [*rivals, *pool]:
            value = rules.calculate(rule, rows, sheet.percent)
            if value is not None:
                candidates.add(str(value))
            if len(candidates) == 4:
                break
        if len(candidates) >= 3:
            return dict(
                input=[list(map(str, r)) for r in rows],
                choices=sorted(candidates, key=Fraction),
                expected=str(actual),
            )
    raise ValueError(BAD)


def review(ctx, sheet, program, test, parent):
    schema = mission_flow._object(
        value=CHOICE([*test["choices"], HOLD]), verdict=CHOICE(["通过", "退回", HOLD])
    )
    expression = "return " + ast.get_source_segment(
        program.source, checker.parse(program.source, program.header)
    )
    columns = "，".join(f"c{i} 为 {field}" for i, field in enumerate(sheet.fields))
    material = (
        dataset(sheet)
        + f"\n待审程序 {program.proof[:12]}\n{columns}。\n{expression}\n算法　{program.name}。\n另算一组输入　"
        + records(test["input"])
        + "\n结果候选　"
        + "、".join(test["choices"])
    )
    reply = ctx.ask(
        ctx.run["reviewer"],
        REVIEW,
        "独立执行待审程序的计算。value 只填另算一组输入的计算结果。程序满足开发样例和目标才可给通过，否则退回。无法确认可暂缓。只回 JSON。",
        material,
        schema,
        5,
        [parent],
        0,
        assignment="独立复核程序并算出新输入的结果。",
    )
    answer = parse(reply, schema)
    value = answer.get("value")
    verdict = answer.get("verdict", INVALID)
    return dict(
        receipt=reply["id"],
        role=reply["role"],
        proof=program.proof,
        verdict=verdict,
        value=value,
        accepted=verdict == "通过" and value == test["expected"],
        **test,
    )
