"""A bounded analytical team. All delivery decisions can be replayed without inference."""

import json
from dataclasses import replace
from pathlib import Path

from . import bpsk, lab_flow, mission_flow, source_revisions
from . import project_policy as policy
from . import table_methods as memory
from . import table_plan as plan
from . import table_replay as tools
from .mission_flow import Halt, _object
from .store import digest, encode, require


def choices(values):
    return {"type": "string", "enum": list(values)}


def start(s, p, seats, goal, table, share, limit):
    require(type(share) is bool, "请确认方法借用范围。")
    source = plan.prepare(goal, table)
    require(
        limit >= len(source.questions) + 3, "本次上限不足以覆盖规划、每个指标、独立核数和最终复核。"
    )
    methods, experience = memory.history(s, p, source, seats, share, verified)
    return dict(
        local_seats=seats,
        flow=plan.VERSION,
        delivery="table",
        table=table,
        share=share,
        methods=methods,
        experience=experience,
    )


def planning(ctx, source):
    options = list(source.questions)
    goal_list = "\n".join(f"{q} {plan.describe(*item)}" for q, item in source.questions.items())
    schema = _object(first=choices(options), method=choices(tools.METHODS))
    for _ in range(2):
        reply = ctx.ask(
            ctx.run["lead"],
            "指标规划",
            "决定先做哪个指标以及推荐的计算方法。first 填一项指标编号，method 选逐项或排序。只输出 JSON。",
            goal_list,
            schema,
            0,
            [],
            len(options) + 2,
        )
        try:
            draft = lab_flow.decode(reply, schema)
            graph, bindings = plan.build(source, draft["first"])
            return graph, bindings, draft, reply["id"]
        except ValueError:
            ctx.emit("invalid", source=reply["id"], stage="指标规划")
    raise Halt("bad_plan")


def choose(ctx, role, source, q, recommended, instruction, part, parents, reserve):
    node, action = source.questions[q]
    schema = _object(operation=choices(tools.ACTIONS), method=choices(tools.METHODS))
    reply = ctx.ask(
        role,
        "选择算法",
        "为指定指标选择运算与计算工具。operation 填目标运算，method 选逐项或排序。趋势只能逐项。输出 JSON。",
        f"{q} {tools.title(node)}，目标运算为{action}。规划建议{recommended}。\n" + instruction,
        schema,
        part,
        parents,
        reserve,
        assignment="只处理本次分配到的一个指标。",
    )
    return reply, schema


def inspect(ctx, source, question, report, stamp, parents, reserve):
    node, _ = source.questions[question]
    values = plan.certify(source, node)
    a, b = values[0], values[-1]
    x, y = a.numerator * b.denominator, b.numerator * a.denominator
    expected = "相等" if a == b else str(max(x, y))
    numeric = _object(larger=choices([*sorted({str(x), str(y)}), "相等"]))
    # Freeze the audit observation before revealing the report. A bad comparison is
    # a veto: it is never retried or salvaged by an affirmative final ballot.
    witness = ctx.ask(
        ctx.run["reviewer"],
        "盲核分子",
        "比较两个十进制整数。只输出 JSON。",
        f"A = {x}，B = {y}。",
        numeric,
        0,
        parents,
        reserve + 1,
        assignment="将两个数中较大的那个数填入 larger，二者相等则填相等。",
    )
    try:
        require(lab_flow.decode(witness, numeric)["larger"] == expected, "比较不符")
    except ValueError:
        ctx.emit("invalid", stage="盲核分子", source=witness["id"])
        raise Halt("table_review") from None
    material = (
        report + f"\n独立抽查 {plan.describe(*source.questions[question])} 的逐行输入。"
        f"统一分母后，首行分子 {a.numerator * b.denominator}，末行分子 {b.numerator * a.denominator}。\n"
        + "\n".join(f"{q} {plan.describe(*item)}" for q, item in source.questions.items())
    )
    schema = _object(
        verdict=choices(["通过", "返工", "证据不足"]),
        target=choices(source.questions),
    )
    reply = ctx.ask(
        ctx.run["reviewer"],
        "核对数据",
        "独立复核各项指标是否满足原目标，确认报告中的公式、方法和说明。"
        "verdict 选通过、返工或证据不足，target 填核查或需要修改的指标编号。只输出 JSON。",
        material,
        schema,
        0,
        [*parents, witness["id"]],
        reserve,
    )
    try:
        decision = lab_flow.decode(reply, schema)
    except ValueError:
        ctx.emit("invalid", stage="核对数据", source=reply["id"])
        raise Halt("table_review") from None
    if decision["verdict"] == "证据不足":
        raise Halt("uncertain")
    ctx.emit(
        "inspection",
        review=reply["id"],
        witness=witness["id"],
        stamp=stamp,
        reason=f"{question} 首末行数值核对一致。复核重点为 {decision['target']}。",
        **decision,
    )
    return reply["id"], decision


def package(run, report, results, source):
    ordered = [results[q] for q in source.questions]
    return {
        **(
            {
                "origin.json": encode(
                    dict(
                        run["citation"],
                        input_hash=digest(run["table"]),
                        previous_run=run.get("previous_run")
                        or run.get("prior_calculation", {}).get("id"),
                        previous_stamp=run.get("previous_stamp"),
                        **(
                            {"prior_calculation": run["prior_calculation"]}
                            if "prior_calculation" in run
                            else {}
                        ),
                    )
                )
            }
            if run.get("citation")
            else {}
        ),
        "input.csv": run["table"],
        "report.md": report,
        "evidence.json": encode(dict(goal=run["goal"], results=ordered)),
        "reproduce.py": Path(tools.__file__).read_text(encoding="utf8").replace("\r\n", "\n"),
    }


def record(ctx, step, data, part, parents, receipt, actor):
    ctx.emit("checked", part=part, receipt=receipt, parents=parents, sha256=digest(data))
    return policy.Evidence(
        str(receipt),
        data.encode(),
        actor,
        tuple(map(str, parents)),
        tuple((check, "pass") for check in step.rule.checks),
    )


def execute(ctx):
    run = ctx.run
    require(
        run["flow"] == plan.VERSION and run["delivery"] == "table" and not run["subscription"],
        "只支持当前版本的本机表格项目。",
    )
    source = plan.prepare(run["goal"], run["table"])
    graph, bindings, scheme, planning_id = planning(ctx, source)
    team = plan.assign(graph, run)
    who = {key: int(m.key) for key, m in team.owners}
    indices = {step.key: i + 1 for i, step in enumerate(graph.steps)}
    steps = {step.key: step for step in graph.steps}
    tasks = [
        dict(
            index=indices[s.key],
            key=s.key,
            task=s.instruction,
            role=who.get(s.key, 0),
            after=[indices[k] for k in s.after],
        )
        for s in graph.steps
    ]
    ctx.emit("plan", source=planning_id, tasks=tasks)
    scope = digest(
        [
            run[k]
            for k in (
                "flow",
                "id",
                "project_id",
                "goal",
                "table",
                "limit",
                "local_seats",
                "methods",
                "experience",
                "share",
                "lead",
                "reviewer",
            )
        ]
        + [planning_id]
    )
    if run.get("citation"):
        scope = digest([scope, run["citation"], run.get("previous_run"), run.get("previous_stamp")])
    evidence = {}
    for step in graph.steps:
        if step.key not in bindings:
            continue
        values = plan.certify(source, bindings[step.key])
        data = encode(list(map(str, values)))
        parents = [int(evidence[p].receipt) for p in step.after]
        receipt = ctx.emit(
            "vector", part=indices[step.key], count=len(values), parents=parents, sha256=digest(data)
        )
        evidence[step.key] = record(
            ctx, step, data, indices[step.key], parents, receipt, "tool:" + step.kind
        )
    results = {}
    replaced = set()
    feedback = {}
    last = planning_id
    returns = 0
    checked = set()
    finish = steps["summary"]
    order = finish.after
    while True:
        root = None
        for q in order:
            if q in results:
                continue
            step = steps[q]
            parents = [int(evidence[p].receipt) for p in step.after]
            reply, schema = choose(
                ctx,
                who[q],
                source,
                q,
                scheme["method"],
                feedback.get(q, ""),
                indices[q],
                list(dict.fromkeys([planning_id, *parents, last])),
                len(order) - len(results) + 1,
            )
            last = receipt = reply["id"]
            actor = str(who[q])
            choice = None
            try:
                choice = lab_flow.decode(reply, schema)
                result = plan.verify(source, q, choice["operation"], choice["method"])
            except ValueError as exc:
                fix = (
                    memory.challenge(source, q, choice, run["methods"])
                    if choice and q not in feedback
                    else None
                )
                if not fix:
                    failure = str(exc)
                    root = q
                    break
                # Preserve the bad answer, keep the capability off this member's record.
                replaced.add(q)
                step = replace(step, rule=replace(step.rule, capability=None))
                graph = replace(
                    graph, steps=tuple(step if item.key == q else item for item in graph.steps)
                )
                team = replace(team, owners=tuple((k, m) for k, m in team.owners if k != q))
                steps[q] = step
                result = fix
                actor = "tool:" + step.kind
                receipt = ctx.emit(
                    "method_repair",
                    part=indices[q],
                    source=last,
                    method=fix["method"],
                    operation=fix["operation"],
                    reason=str(exc),
                )
            results[q] = result
            evidence[q] = record(ctx, step, encode(result), indices[q], parents, receipt, actor)
        if not root:
            report = plan.report(source, results)
            files = package(run, report, results, source)
            hashes = bpsk.inventory(files)
            if digest(hashes) in checked:
                raise Halt("stalled")
            checked.add(digest(hashes))
            parents = [int(evidence[q].receipt) for q in order]
            draft = ctx.emit("table_report", parents=parents, files=hashes)
            evidence["summary"] = record(
                ctx, finish, report, indices["summary"], parents, draft, "tool:" + finish.kind
            )
            binding = digest([scope, hashes])
            stamp = policy.manifest(graph, team, binding, evidence)
            last, decision = inspect(ctx, source, scheme["first"], report, stamp, [*parents, draft], 0)
            if decision["verdict"] == "通过":
                policy.authorize(
                    graph,
                    team,
                    binding,
                    evidence,
                    reviewer=str(run["reviewer"]),
                    stamp=stamp,
                    verdict="pass",
                )
                require(not ctx.history, "存在未核对回件")
                owners = {}
                for q, m in team.owners:
                    skills = owners.setdefault(m.key, [])
                    if steps[q].rule.capability not in skills:
                        skills.append(steps[q].rule.capability)
                return dict(
                    stamp=stamp,
                    hashes=hashes,
                    owners=owners,
                    draft=draft,
                    review=last,
                    recipes=memory.recipes(source, results, replaced),
                ), files
            root = decision["target"]
            if root in replaced:
                raise Halt("rejected")
            failure = "审校要求重新核验这一项。请选取独立于上次的计算方法。"
        if returns >= mission_flow.MAX_REWORK:
            raise Halt("rejected")
        affected = policy.invalidate(graph, graph, {root})
        for key in affected:
            evidence.pop(key, None)
            results.pop(key, None)
        feedback[root] = failure
        ctx.emit(
            "return",
            part=indices[root],
            affected=sorted(indices[k] for k in affected),
            reason=failure,
            source=last,
        )
        returns += 1


def replay(run, events, end):
    artifact, files = execute(lab_flow.Session(run, events))
    require(artifact == end["artifact"], "表格项目依据或成果已改变。")
    return artifact, files


def verified(s, run, end):
    if run.get("citation"):
        source_revisions.match(s, run)
    events = list(s.get("mission_event", str(run["id"])))
    artifact, files = replay(run, events, end)
    results = json.loads(files["evidence.json"])["results"]
    findings = [
        dict(formula=r["formula"], operation=r["operation"], result=plan.show(r), method=r["method"])
        for r in results
    ]
    return dict(
        artifact,
        text=files["report.md"],
        archive=bpsk.package(files),
        findings=findings,
        rows=len(results[0]["series"]),
    )
