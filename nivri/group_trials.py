"""Test design belongs to the members. The declared computation comes from the goal."""

from fractions import Fraction as F

from . import group_data as data
from . import group_discovery as discovery
from . import group_examples as examples
from . import group_lab as lab
from . import group_named as named
from . import group_panel as panel
from . import group_rules as rules
from . import mission_flow, public_tool
from .store import digest, require

BLIND = "独立设计测试"
REVISE = "补充不同反例"
REVIEW = "对照程序复核"
REASONS = {
    "group_trial_missing": "两份独立测试尚未收齐。未将暂缓或无效回件当成测试。",
    "group_trial_same": "两次测试仍不能区分两种不同错误，未开启留出。",
    "group_trial_rejected": "复核人退回或暂缓，未开启留出。",
    "group_trial_incorrect": "复核选择的实现或计算结果不符合明确要求，未开启留出。",
    "group_trial_conflict": "复核人给出了通过意见，但逐项判断与开发组不一致或不完整。留出组未开启。",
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


def propose(ctx, role, sheet, program, parents, part, avoid=None, *, rivals=None, parallel=False):
    if rivals is None:
        options = [
            name for name, rule in examples.FAULTS.items() if rule != program.rule and name != avoid
        ]
        note = f"目标指定的运算是{program.name}。\n" + panel.dataset(sheet)
    else:
        options = [name for name in rivals if name != avoid]
        note = discovery.task(sheet, {name: rivals[name] for name in options})
    form = mission_flow._object(
        fault=panel.CHOICE([*options, panel.HOLD]), shape=panel.CHOICE([*examples.SHAPES, panel.HOLD])
    )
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
        2 if parallel else 4 - part,
        assignment="为待核算法独立设计一项能揭露错误的测试。"
        if rivals is not None
        else "为指定计算工具独立设计一项能揭露错误的测试。",
    )
    answer = panel.parse(reply, form)
    record = dict(role=role, receipt=reply["id"])
    if not answer or panel.HOLD in answer.values():
        return dict(record, reason=panel.HOLD if answer else panel.INVALID)
    if rivals is not None:
        record.update(rivals[answer["fault"]])
    return dict(record, **answer)


def review(ctx, sheet, program, first, sealed):
    alternate = examples.alternate(first)
    rival = rules.wording(alternate, sheet.fields, sheet.percent)
    # Ordering depends only on the sealed material. Both traces have the same format.
    public = ctx.run["flow"] == data.PUBLIC
    name = rules.wording(program.rule, sheet.fields, sheet.percent) if public else program.name
    choices = [(name, first["value"]), (rival, first["altered"])]
    order = digest([program.rule, first["input"]]) if public else program.proof
    if int(order[-1], 16) % 2:
        choices.reverse()
    options = dict(zip(("甲", "乙"), choices, strict=True))
    expected = next(k for k, v in options.items() if v[1] == first["value"])
    rows = tuple(tuple(map(F, row)) for row in first["input"])
    results = {first["value"], first["altered"]}
    inferred = ctx.run["flow"] in data.INFERRED
    for rule in rules.space(len(sheet.fields), sheet.percent) if inferred else examples.FAULTS.values():
        result = rules.calculate(rule, rows, sheet.percent) if inferred else named.oracle(rule, rows)
        if result is not None:
            results.add(str(result))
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
    instruction = "对照目标，选择唯一符合要求的实现。choice 填甲或乙，value 填它算得的结果。确认符合要求时 verdict 填通过，否则退回或暂缓。只回 JSON。"
    evidence = {}
    quoted = ctx.run["flow"] == data.DISCOVERY
    separate = quoted or ctx.run["flow"] == data.DISCOVERY_V3
    if separate or ctx.run["flow"] == data.DISCOVERY_V2:
        packet, comparison = discovery.paired(
            first, sheet, program, alternate, options, separate=separate
        )
        evidence["comparison"] = comparison
        instruction = (
            "独立复核两个算法。先看哪项在所有开发组都相符，且差距为 0。"
            "choice 填该项的甲或乙，value 照抄同一项的自检读数，不填开发读数。"
            "只有这一项符合要求时 verdict 填通过，否则退回或暂缓。只回 JSON。"
        )
    elif inferred:
        packet = discovery.review_case(first, sheet, expected, options)
        instruction = "找出开发读数与原表参考值相同的一项。choice 填甲或乙，value 填该项的自检读数。核对正确时 verdict 填通过，否则退回或暂缓。只回 JSON。"
    if separate:
        form = mission_flow._object(
            a_fit=panel.CHOICE(["相符", "不符", panel.HOLD]),
            b_fit=panel.CHOICE(["相符", "不符", panel.HOLD]),
            **form["properties"],
        )
        instruction = (
            "分别核对甲和乙。全部组吻合且差距为零填相符，否则填不符，不确定填暂缓。"
            "a_fit 判断甲，b_fit 判断乙。choice 选唯一相符的一项，value 填所选项的自检读数。"
            "确认无误时 verdict 填通过，有疑问就退回或暂缓。只回 JSON。"
        )
    if quoted:
        fields = form["properties"]
        records = [
            discovery.citation(key, name, comparison[key]["development"], reading)
            for key, (name, reading) in options.items()
        ]
        form = mission_flow._object(
            a_fit=fields["a_fit"],
            b_fit=fields["b_fit"],
            record=panel.CHOICE([*records, panel.HOLD]),
            verdict=fields["verdict"],
        )
        instruction = (
            "分别核对甲和乙。全部组吻合且差距为零填相符，否则填不符，不确定填暂缓。"
            "a_fit 判断甲，b_fit 判断乙。record 原样引用唯一相符的整行计算记录，保留算法、开发读数和自检读数。"
            "确认无误时 verdict 填通过，有疑问就退回或暂缓。只回 JSON。"
        )
    reply = ctx.ask(
        ctx.run["reviewer"],
        REVIEW,
        instruction,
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
    if quoted:
        # Only a literal, schema-checked quotation can supply these values.
        # Never infer the reading from the chosen label, judgments or expected result.
        record = evidence["record"] = answer.get("record")
        if record and record != panel.HOLD:
            label = record.partition("　")[0]
            value = record.rpartition("　自检读数 ")[2]
    if separate:
        evidence.update(discovery.individual_checks(evidence["comparison"], answer))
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
        accepted=verdict == "通过"
        and label == expected
        and value == first["value"]
        and not evidence.get("disputed"),
        **evidence,
    )


def paragraphs(t, calls):
    review = t["review"]
    lines = [f"算法来自明确目标。Nivri 合成实现，本机成员设计测试并复核。共 {calls} 次本机模型请求。"]
    if t.get("inferred"):
        lines[0] = (
            f"程序从开发样例筛选唯一最简候选。本机成员选择两种误用并核对结果。共 {calls} 次本机模型请求。"
        )
    if t.get("public"):
        lines[0] = (
            f"Nivri 在本机筛选唯一最简候选。两名 ChatGPT 成员选择两种误用并核对结果。共 {calls} 次订阅请求。成员只收到开发数字对照和自检材料，留出与待算由本机核验。"
        )
    for index, item in enumerate(t["examples"], 4):
        if w := item.get("witness"):
            lines.append(
                f"开发组 {w['group']}　输入 {panel.records(w['rows'])}，原表参考 {w['expected']}。误用「{item['fault']}」得 {w['wrong']}。"
            )
        lines.append(
            f"自检 g{index}　席位 {item['role']}，回件 #{item['receipt']} 选「{item['shape']}」。输入 {panel.records(item['input'])}，应得 {item['value']}。误用「{item['fault']}」会得 {item['altered']}。"
        )
    if t["revision"]:
        lines.append(
            f"返工　{t['reason']}。返工前的两份首答为 #{t['author']['receipt']} 和 #{t['critic']['receipt']}。"
        )
    if comparison := review.get("comparison"):
        lines.append(
            "本机独立复算　"
            + "；".join(
                f"{label}的开发读数 {item['development']}，与参考值相差 {item['delta']}，全部开发组中 {item['matched']}/{item['total']} 组相符"
                for label, item in comparison.items()
            )
            + "。复核人看到两边的复算结果，不计作独立心算。"
        )
    if record := review.get("record"):
        lines.append(f"复核人签认的原始记录　{record}")
    if judgments := review.get("judgments"):
        lines.append(
            f"逐项判断　复核人认为甲{judgments['甲']}，乙{judgments['乙']}。两项均与开发组复算一致。"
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


def inspect(ctx, sheet, program, study, t, root, *, rivals=None):
    run = ctx.run
    original, actual = sheet, program
    if run["flow"] == data.PUBLIC:
        sheet = public_tool.project(original)
        program = lab.make(actual.rule, sheet.header)
        t.update(public=True)
    if run["flow"] in (data.DISCOVERY, data.TRIALS):

        def design(child, part):
            role = run["lead"] if part == 1 else run["reviewer"]
            return propose(child, role, sheet, program, [root], part, rivals=rivals, parallel=True)

        a, b = ctx.independent_tests(BLIND, design)
    else:
        a = propose(ctx, run["lead"], sheet, program, [root], 1, rivals=rivals)
        b = propose(ctx, run["reviewer"], sheet, program, [root], 2, rivals=rivals)
    t.update(author=a, critic=b)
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
            ctx, which["role"], sheet, program, [event], 3, other["fault"], rivals=rivals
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
    if t.get("public"):
        public_tool.independent(original, t["examples"])
    frozen = examples.compile_checked(actual, t["examples"])
    from . import group_challenge

    if "challenge" in run:
        group_challenge.independent(original, frozen)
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
            else "trial_conflict"
            if status == "通过" and verdict.get("disputed")
            else "trial_incorrect"
            if status == "通过"
            else "trial_rejected"
        )
        return stop(study, reason, parents)
    study = group_challenge.judge(run, original, study, frozen)
    body = (
        lab.bundle(
            study,
            frozen,
            run["id"],
            review=paragraphs(t, ctx.calls),
            subscription=t.get("public", False),
        )
        if study["state"] == "passed"
        else None
    )
    return study, body, parents


def execute(ctx, sheet):
    run = ctx.run
    rule = named.check(sheet)
    inferred = run["flow"] in data.INFERRED
    require(inferred or rule and run["flow"] == data.TRIALS, data.BAD)
    graph = plan(run["lead"], run["reviewer"])
    if inferred:
        graph[0]["job"] = "识别列与分组，筛选开发组的唯一最简算法"
        graph[5]["job"] = "核对开发参考与自检结果，独立选择实现"
    root = ctx.emit("group_plan", parents=[], input_hash=digest(run), graph=graph)
    study, program = lab.train(sheet)
    if not program:
        return study, None, [root]
    t = dict(graph=graph, revision=None, examples=[], review=None)
    rivals = None
    if inferred:
        discovery.validate(sheet, program)
        visible = public_tool.project(sheet) if run["flow"] == data.PUBLIC else sheet
        rivals = discovery.rivals(visible, program)
        require(len(rivals) >= 2, data.BAD)
        t.update(inferred=True)
        root = ctx.emit("group_hypothesis", parents=[root], proof=program.proof, options=digest(rivals))
    else:
        require(rule == program.rule, data.BAD)
    study, body, parents = inspect(ctx, sheet, program, study, t, root, rivals=rivals)
    return dict(study, trials=t), body, parents
