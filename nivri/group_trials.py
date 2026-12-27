"""Test design belongs to the members. The declared computation comes from the goal."""

from fractions import Fraction as F

from . import group_data as data
from . import group_examples as examples
from . import group_lab as lab
from . import group_named as named
from . import group_panel as panel
from . import group_rules as rules
from . import mission_flow
from .store import digest, require

BLIND = "独立设计测试"
REVISE = "补充不同反例"
REVIEW = "对照程序复核"
REASONS = {
    "group_trial_missing": "两份独立测试尚未收齐。未将暂缓或无效回件当成测试。",
    "group_trial_same": "两次测试仍不能区分两种不同错误，未开启留出。",
    "group_trial_rejected": "复核人退回或暂缓，未开启留出。",
    "group_trial_incorrect": "复核选择的实现或计算结果不符合明确要求，未开启留出。",
    "group_trial_unsigned": "没有可核对的复核意见，未开启留出。",
}


def plan(lead, reviewer):
    return [
        dict(job="核对目标操作与开发组", role=None, after=[]),
        dict(job="独立选择易错算法和输入形态", role=lead, after=[1]),
        dict(job="独立选择另一项检查", role=reviewer, after=[1]),
        dict(job="检查区分力，按需重做一项", role=None, after=[2, 3]),
        dict(job="编译两份自检，冻结交付程序", role=None, after=[4]),
        dict(job="对照计算结果，选择实现并判断", role=reviewer, after=[5]),
        dict(job="核算留出和待算组", role=None, after=[6]),
    ]


def propose(ctx, role, sheet, program, parents, part, avoid=None):
    options = [name for name, rule in examples.FAULTS.items() if rule != program.rule and name != avoid]
    form = mission_flow._object(
        fault=panel.CHOICE([*options, panel.HOLD]), shape=panel.CHOICE([*examples.SHAPES, panel.HOLD])
    )
    note = f"目标指定的运算是{program.name}。\n" + panel.dataset(sheet)
    if avoid:
        note += f"\n已有一组可揭露「{avoid}」的反例。另选一种不同错误，不得重复。"
    note += (
        "\n要揭露的错误算法　" + "、".join(options) + "\n可用的测试形态　" + "、".join(examples.SHAPES)
    )
    reply = ctx.ask(
        role,
        REVISE if avoid else BLIND,
        "你负责设计测试。fault 选一种可能被误用的错误算法，shape 选一组测试数据的形态。系统将按你的选择执行对照。可暂缓。只回 JSON。",
        note,
        form,
        part,
        parents,
        4 - part,
        assignment="为指定计算工具独立设计一项能揭露错误的测试。",
    )
    answer = panel.parse(reply, form)
    record = dict(role=role, receipt=reply["id"])
    if not answer or panel.HOLD in answer.values():
        return dict(record, reason=panel.HOLD if answer else panel.INVALID)
    return dict(record, **answer)


def review(ctx, sheet, program, first, sealed):
    alternate = examples.FAULTS[first["fault"]]
    rival = rules.wording(alternate, sheet.fields, False)
    # Ordering depends only on the sealed material. Both traces have the same format.
    choices = [(program.name, first["value"]), (rival, first["altered"])]
    if int(program.proof[-1], 16) % 2:
        choices.reverse()
    options = dict(zip(("甲", "乙"), choices, strict=True))
    expected = next(k for k, v in options.items() if v[1] == first["value"])
    rows = tuple(tuple(map(F, row)) for row in first["input"])
    results = {first["value"], first["altered"]}
    for rule in examples.FAULTS.values():
        results.add(str(named.oracle(rule, rows)))
        if len(results) >= 4:
            break
    form = mission_flow._object(
        choice=panel.CHOICE(["甲", "乙", panel.HOLD]),
        value=panel.CHOICE([*sorted(results, key=F), panel.HOLD]),
        verdict=panel.CHOICE(["通过", "退回", panel.HOLD]),
    )
    traces = "\n".join(f"{key}　{name}　算得 {value}" for key, (name, value) in options.items())
    packet = (
        f"委托要求　按{sheet.header[0]}计算{sheet.header[-1]}。\n"
        f"程序 {program.proof[:12]} 与另一份计算式在主笔设计的输入上得到以下结果。\n"
        f"{sheet.fields[0]}原始读数　" + panel.records(first["input"]) + "\n" + traces
    )
    reply = ctx.ask(
        ctx.run["reviewer"],
        REVIEW,
        "对照目标，选择唯一符合要求的实现。choice 填甲或乙，value 填它算得的结果。确认符合要求时 verdict 填通过，否则退回或暂缓。只回 JSON。",
        packet,
        form,
        4,
        [sealed],
        0,
        assignment="复核两份计算记录，只认可符合委托要求的一份。",
    )
    answer = panel.parse(reply, form)
    label = answer.get("choice")
    value = answer.get("value")
    verdict = answer.get("verdict", panel.INVALID)
    return dict(
        receipt=reply["id"],
        role=reply["role"],
        proof=program.proof,
        choice=label,
        value=value,
        verdict=verdict,
        expected=expected,
        result=first["value"],
        traces=options,
        accepted=verdict == "通过" and label == expected and value == first["value"],
    )


def paragraphs(t, calls):
    review = t["review"]
    lines = [f"算法来自明确目标。Nivri 合成实现，本机成员设计测试并复核。共 {calls} 次本机模型请求。"]
    for index, item in enumerate(t["examples"], 4):
        lines.append(
            f"自检 g{index}　席位 {item['role']}，回件 #{item['receipt']} 选「{item['shape']}」。输入 {panel.records(item['input'])}，应得 {item['value']}。误用「{item['fault']}」会得 {item['altered']}。"
        )
    if t["revision"]:
        lines.append(
            f"返工　{t['reason']}。返工前的两份首答为 #{t['author']['receipt']} 和 #{t['critic']['receipt']}。"
        )
    lines.append(
        f"复核　回件 #{review['receipt']} 选择{review['choice']}，结果 {review['value']}，意见「{review['verdict']}」。复核人在两份无答案标注的记录中选择，数值来自工具。"
    )
    lines.append(
        "两份自检只覆盖本次明确选择的错误。留出组来自同一张表，不能证明适用于不同单位或其他项目。"
    )
    return "\n\n".join(lines)


def stop(study, reason, parents):
    return dict(study, state=reason, message=REASONS["group_" + reason]), None, parents


def inspect(ctx, sheet, program, study, t, root):
    run = ctx.run
    a = t["author"] = propose(ctx, run["lead"], sheet, program, [root], 1)
    b = t["critic"] = propose(ctx, run["reviewer"], sheet, program, [root], 2)
    parents = [a["receipt"], b["receipt"]]
    if any(not note.get("fault") for note in (a, b)):
        return stop(study, "trial_missing", parents)
    critic = examples.design(b, sheet, program)
    primary = examples.design(a, sheet, program, critic)
    if not primary or not critic:
        which = a if not primary else b
        other = b if which is a else a
        t["reason"] = (
            "两份首答针对同一种错误" if a["fault"] == b["fault"] else "首次测试未能区分两份实现"
        )
        event = ctx.emit("group_return", parents=parents, reason=t["reason"], role=which["role"])
        revised = t["revision"] = propose(
            ctx, which["role"], sheet, program, [event], 3, other["fault"]
        )
        parents = [revised["receipt"]]
        if not revised.get("fault"):
            return stop(study, "trial_missing", parents)
        if which is a:
            primary = examples.design(revised, sheet, program, critic)
        else:
            critic = examples.design(revised, sheet, program, primary)
    if not primary or not critic:
        return stop(study, "trial_same", parents)
    t["examples"] = [primary, critic]
    checks = []
    for item in t["examples"]:
        sent = ctx.emit(
            "group_case_request",
            role=item["role"],
            parents=[item["receipt"]],
            operator=item["fault"],
            shape=item["shape"],
        )
        checks.append(ctx.emit("group_case_result", parents=[sent], request=sent, result=digest(item)))
    frozen = examples.compile_checked(program, t["examples"])
    study = dict(study, proof=frozen.proof)
    sealed = ctx.emit(
        "group_freeze", parents=checks, proof=frozen.proof, challenge=digest(t["examples"])
    )
    verdict = t["review"] = review(ctx, sheet, frozen, primary, sealed)
    parents = [verdict["receipt"]]
    if not verdict["accepted"]:
        status = verdict["verdict"]
        reason = (
            "trial_unsigned"
            if status == panel.INVALID
            else "trial_incorrect"
            if status == "通过"
            else "trial_rejected"
        )
        return stop(study, reason, parents)
    study = lab.judge(sheet, study, frozen)
    body = (
        lab.bundle(study, frozen, run["id"], review=paragraphs(t, ctx.calls))
        if study["state"] == "passed"
        else None
    )
    return study, body, parents


def execute(ctx, sheet):
    run = ctx.run
    rule = named.check(sheet)
    require(rule and run["flow"] == data.TRIALS, data.BAD)
    graph = plan(run["lead"], run["reviewer"])
    root = ctx.emit("group_plan", parents=[], input_hash=digest(run), graph=graph)
    study, program = lab.train(sheet)
    if not program:
        return study, None, [root]
    require(rule == program.rule, data.BAD)
    t = dict(graph=graph, revision=None, examples=[], review=None)
    study, body, parents = inspect(ctx, sheet, program, study, t, root)
    return dict(study, trials=t), body, parents
