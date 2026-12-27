"""An arithmetic tool can report only what the reviewer actually requested."""

from fractions import Fraction

from . import group_contrast
from . import group_lab as lab
from . import group_panel as panel
from .group_data import BAD
from .group_rules import calculate
from .store import digest, require


def choose(ctx, sheet, program, team, sealed):
    """A wrong first choice gets one chance to request a different computation."""
    first = team["critic"]
    if first["rule"] == list(program.rule):
        return first
    if team.get("contrasts"):
        return group_contrast.select(
            ctx, sheet, program, team, [sealed, first["receipt"]], reviewer=True
        )
    code = panel.expression(program)
    return panel.propose(
        ctx,
        sheet,
        first["role"],
        5,
        [sealed, first["receipt"]],
        f"请按冻结版程序 {program.proof[:12]} 另选计算器算法。\n{code}\n",
        calculator=True,
    )


def run(ctx, sheet, program, test, team, sealed):
    choice = choose(ctx, sheet, program, team, sealed)
    independent = choice["receipt"] == team["critic"]["receipt"]
    require(choice["role"] == ctx.run["reviewer"], BAD)
    info = dict(
        role=choice["role"],
        selection=choice["receipt"],
        independent=independent,
        formula=choice["formula"],
        rule=choice["rule"],
        proof=program.proof,
        input=test["input"],
        matches=False,
    )
    if not choice["rule"]:
        return dict(info, state="declined"), choice["receipt"]
    rule = tuple(choice["rule"])
    # Check the selected algorithm independently of the one chosen for delivery.
    method = lab.make(rule, sheet.header)
    require(method.proof == choice["proof"] and method.name == choice["formula"], BAD)
    payload = dict(
        tool="group_arithmetic/1",
        role=choice["role"],
        choice=choice["receipt"],
        operator=method.proof,
        subject=program.proof,
        inputs=digest(test["input"]),
    )
    request = ctx.emit("group_math_request", parents=[sealed, choice["receipt"]], **payload)
    inputs = tuple(tuple(Fraction(x) for x in row) for row in test["input"])
    answer = calculate(rule, inputs, sheet.percent)
    value = str(answer) if answer is not None else None
    receipt = ctx.emit(
        "group_math_result", parents=[request], request=request, binding=digest(payload), value=value
    )
    state = "matched"
    if rule != program.rule:
        state = "different"
    elif value is None or value != test["expected"]:
        state = "inconsistent"
    return dict(
        info, state=state, request=request, receipt=receipt, value=value, matches=state == "matched"
    ), receipt


def explanation(calculation):
    label = "首答已指定" if calculation["independent"] else "看过源码后重新选择"
    return (
        f"复核人{label}「{calculation['formula']}」用于试算，选择回件 #{calculation['selection']}。"
        f"本机计算器请求 #{calculation['request']}，返回 #{calculation['receipt']}，结果 {calculation['value']}。"
        "成员核对的是独立计算器和生成程序的结果，不能据此认定独立心算能力。"
    )
