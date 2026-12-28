"""Show each mistaken member one independently reproduced counterexample."""

from . import group_checker as checker
from . import group_lab as lab
from . import group_panel as panel
from . import group_rules as rules
from . import mission_flow
from .group_data import BAD
from .store import digest, require


def _example(team, reviewer):
    initial = team["critic" if reviewer else "author"]
    errors = initial["errors"]
    if reviewer:
        used = team["contrasts"][0]["group"]
        return next((e for e in errors if e["group"] != used), errors[0])
    challenge = team["challenge"]
    if challenge and challenge["confirmed"]:
        return next(e for e in errors if e["group"] == challenge["group"])
    return errors[0]


def _reading(method, rows, percent):
    value = rules.calculate(method.rule, rows, percent)
    actual = checker.predict(checker.parse(method.source, method.header), rows)
    require(actual == value, BAD)
    return str(value) if value is not None else "无定义"


def select(ctx, sheet, program, team, parents, *, reviewer=False):
    first = team["critic" if reviewer else "author"]
    role = first["role"]
    require(role == ctx.run["reviewer" if reviewer else "lead"], BAD)
    error = _example(team, reviewer)
    group = error["group"]
    case = sheet.development[int(group[1:]) - 1]
    inputs = [list(map(str, row)) for row in case.rows]
    original = lab.make(first["rule"], sheet.header)
    require(first["proof"] == original.proof and first["formula"] == original.name, BAD)
    expected = str(case.value)
    payload = dict(
        tool="group_compare/1",
        role=role,
        choice=first["receipt"],
        group=group,
        inputs=digest(inputs),
        original=original.proof,
        candidate=program.proof,
        expected=expected,
    )
    request = ctx.emit("group_compare_request", parents=parents, **payload)
    wrong = _reading(original, case.rows, sheet.percent)
    right = _reading(program, case.rows, sheet.percent)
    require(wrong == error["value"] and wrong != right and right == expected == error["expected"], BAD)
    # Order by evidence, not correctness. Never put a preferred option in the schema.
    methods = sorted((original, program), key=lambda p: digest([group, inputs, p.proof]))
    menu = {p.name: p for p in methods}
    require(len(menu) == 2 and panel.HOLD not in menu, BAD)
    values = {original.name: wrong, program.name: right}
    readings = [dict(formula=k, value=values[k]) for k in menu]
    receipt = ctx.emit(
        "group_compare_result",
        parents=[request],
        request=request,
        binding=digest(payload),
        readings=readings,
    )
    packet = [
        f"{group}　按 {', '.join(sheet.fields)} 排列　{panel.records(case.rows)}",
        f"原表参考值　{expected}",
        *(f"{k}　算得 {values[k]}" for k in menu),
    ]
    if reviewer:
        packet.append(f"冻结程序 {program.proof[:12]}　{panel.expression(program)}")
    schema = mission_flow._object(algorithm=panel.CHOICE([*menu, panel.HOLD]))
    reply = ctx.ask(
        role,
        "试算申请" if reviewer else panel.REVISE,
        "对照原表参考值，选出计算结果与参考值相同的算法。无法判断可暂缓。仅回复含 algorithm 的 JSON。",
        "\n".join(packet),
        schema,
        5 if reviewer else 4,
        [receipt],
        1 if reviewer else 2,
        assignment="为冻结程序选择独立试算算法。" if reviewer else "根据开发反例重新选择算法。",
    )
    selected = panel.parse(reply, schema).get("algorithm")
    method = menu.get(selected)
    answer = dict(
        receipt=reply["id"],
        role=role,
        formula=panel.HOLD if selected == panel.HOLD else panel.INVALID,
        rule=None,
        errors=[],
    )
    if method:
        answer.update(
            formula=method.name,
            rule=list(method.rule),
            proof=method.proof,
            errors=first["errors"] if method is original else [],
        )
    team["contrasts"].append(
        dict(
            request=request,
            receipt=receipt,
            role=role,
            group=group,
            inputs=inputs,
            expected=expected,
            readings=readings,
            choice=first["receipt"],
            selection=answer["receipt"],
            selected=answer["formula"],
            matched=method is program,
        )
    )
    return answer


def describe(entry):
    pair = "，".join(f"{item['formula']} 算得 {item['value']}" for item in entry["readings"])
    return (
        f"程序对照 #{entry['request']} → #{entry['receipt']}　席位 {entry['role']}，"
        f"首答 #{entry['choice']}。开发组 {entry['group']}　{panel.records(entry['inputs'])}，"
        f"参考值 {entry['expected']}。{pair}。改选 #{entry['selection']}　{entry['selected']}。"
    )
