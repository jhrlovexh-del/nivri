"""Same evidence before reveal, then addressable questions. Only controlled facts cross seats."""

from . import mission_flow, selection_constraints, selection_ruling
from . import selection_data as data
from . import selection_memory as memory
from . import selection_remedies as remedies
from . import selection_witnesses as witnesses
from .store import digest, encode, require

INITIAL = "选型独答"
QUERY = "选型追问"
ANSWER = "选型答复"
REWORK = "选型返工"
REVIEW = "选型复核"
FIELDS = ("pick", "cell", "value")
ANGLES = ("约束", "排序", "来源", "缺值")
VERDICTS = ("通过", "退回", "暂缓")
INTRO = (
    "你单独提出本次建议。pick 写首选名称，出现并列、缺件或全部未达标时选对应项。"
    "选一条支撑建议的材料。cell 写 R行号C指标号，value 原样抄写该单元格的数值或问号。只输出 JSON。"
)


def choices(items):
    return dict(type="string", enum=list(dict.fromkeys(items)))


def schema(task, stage):
    cells = choices(task.facts)
    if stage == QUERY:
        return mission_flow._object(angle=choices(ANGLES), cell=cells)
    values = choices(f["raw"] for f in task.facts.values())
    fields = dict(pick=choices([*task.options, *data.OUTCOMES]), cell=cells, value=values)
    if stage == REVIEW:
        fields["verdict"] = choices(VERDICTS)
    if stage == ANSWER:
        fields["askedValue"] = values
    return mission_flow._object(**fields)


def material(task):
    columns = "，".join(f"C{i} 为 {field}" for i, field in enumerate(task.names, 1))
    return task.material + "\n指标从方案和来源之后开始。" + columns + "。问号为未提供。"


def parse(raw, form):
    try:
        answer = mission_flow._decode(raw)
        fields = form["properties"]
        require(
            set(answer) == set(fields) and all(answer[k] in fields[k]["enum"] for k in fields),
            "invalid",
        )
        return answer
    except (ValueError, TypeError, KeyError):
        return {}


def quote(task, key):
    row = task.facts[key]
    value = row["raw"] + row["unit"] if row["value"] is not None else "缺值"
    return f"{key} {row['option']} · {row['source']} · {row['name']} {value}"


def assessment(task, truth, reply, answer):
    record = dict(
        checksum=digest(reply["text"]),
        id=reply["id"],
        role=reply["role"],
        stage=reply["stage"],
        answer=answer,
        position=False,
        accurate=False,
        grounded=False,
        early=False,
    )
    if not answer:
        return dict(record, problem="原件不符合本次约定，保留但不采纳。")
    cell, pick = answer["cell"], answer["pick"]
    fact = task.facts[cell]
    name = fact["option"]
    axis = fact["name"]
    accurate = fact["raw"] == answer["value"]
    position = pick == truth["decision"]
    exclusion = cell in truth["why"].get(name, [])
    need = axis in truth["issues"].get(name, [])
    rank = axis == task.rank and name in truth["shortlist"] and fact["value"] is not None
    edge = axis in task.limits and name in truth["shortlist"] and fact["value"] is not None
    support = (
        need
        if pick == "待补证"
        else exclusion
        if pick == "均不满足"
        else rank
        if pick == "并列"
        else (rank or edge or exclusion)
    )
    grounded = accurate and position and support
    early = bool(
        reply["stage"] == INITIAL
        and task.preference
        and task.preference != pick
        and name == task.preference
        and exclusion
        and grounded
    )
    record.update(
        position=position,
        accurate=accurate,
        grounded=grounded,
        early=early,
        reference=quote(task, cell),
    )
    if not accurate:
        problem = "引用值和原件不同，请核对 " + quote(task, cell)
    elif not position and pick in truth["why"]:
        problem = "该选项触及硬条件，请核对 " + quote(task, truth["why"][pick][0])
    elif not position and truth["issues"]:
        problem = "不能跳过影响首选的缺件或冲突，请核对 " + encode(truth["issues"])
    elif not position:
        problem = "请检查全部硬条件及可能并列的其他候选。"
    elif not support:
        problem = "所引单元格不能支持当前建议。"
    else:
        problem = ""
    return dict(record, problem=problem)


def summary(entry):
    # No prose, personal name, arbitrary field, token usage or hidden answer key is relayed.
    return encode({k: entry["answer"].get(k) for k in FIELDS})


def interview(
    ctx,
    task,
    truth,
    role,
    stage,
    part,
    parents,
    other=None,
    question=None,
    feedback=None,
    screen=None,
    correction=None,
    counterexample=None,
    challenge=None,
):
    prompt = INTRO
    facts = material(task)
    if stage == QUERY:
        prompt = (
            "向另一份建议提出一个可核实的问题。angle 选约束、排序、来源或缺值，"
            "cell 选希望对方重新核对的单元格，使用 R行号C指标号。只输出 JSON。"
        )
        facts += "\n待询问建议 " + summary(other)
    elif stage == ANSWER:
        prompt += "另用 askedValue 原样回答询问中的单元格。可以维持或修改建议。"
        facts += "\n原建议 " + summary(other) + "\n需回答 " + question["text"]
    elif stage == REWORK:
        prompt += "根据原始材料纠正未通过复核的建议。"
        facts += "\n待修订 " + summary(other) + "\n核对意见 " + feedback
    elif stage == REVIEW:
        prompt += "请独立复核另一位的最终建议和所引数据。verdict 填通过、退回或暂缓。"
        facts += "\n对方最终建议 " + summary(other)
    form = schema(task, stage)
    linked = ctx.run.get("ruling") == selection_ruling.VERSION and stage in (REWORK, REVIEW)
    anchored = linked and ctx.run.get("witness") == witnesses.VERSION
    gaps = witnesses.gaps(task) if anchored else None
    if screen:
        require(linked, selection_constraints.BAD)
        prompt, extra, form = selection_constraints.prepare(
            task, screen, reviewing=stage == REVIEW, other=other, gaps=gaps
        )
        facts += extra
    elif linked:
        options = form["properties"]["pick"]["enum"]
        if anchored and not gaps:
            options = [v for v in options if v != "待补证"]
        prompt, extra, form = selection_ruling.prepare(
            task, options, reviewing=stage == REVIEW, other=other
        )
        facts += extra
    if gaps:
        facts += "\n有缺值或冲突的单元格 " + " ".join(gaps) + "。待补证必须引用其中足以影响决策的原件。"
    if correction:
        require(anchored and correction["role"] == role, witnesses.BAD)
        prompt, facts, form = witnesses.prepare(task, correction, prompt, facts, form)
    reserve = 1 if stage != REVIEW else 0
    if counterexample:
        require(stage in (QUERY, ANSWER), memory.STALE)
        facts += "\n" + memory.clue(counterexample)
    if challenge and challenge["evidence"]:
        require(stage == REVIEW and challenge["draft"] == other["id"], remedies.BAD)
        facts += "\n复核前的原件对照\n" + "\n".join(row["text"] for row in challenge["evidence"])
        prompt += "若原件对照能推翻末稿，请退回并独立选择有依据的方案。"
    reply = ctx.ask(role, stage, prompt, facts, form, part, parents, reserve)
    answer = parse(reply["text"], form)
    amendment = answer.pop("correction", None)
    if screen:
        answer = selection_constraints.normalize(answer)
    elif linked:
        answer = selection_ruling.normalize(answer)
    # Include metering in the delivery seal, never in the participants' messages.
    meter = {}
    if "pairing" in ctx.run:
        from .selection_pairing import capture

        meter["meter"] = capture(reply)
    if stage == QUERY:
        question_text = ""
        if answer:
            cell = answer["cell"]
            question_text = f"请从{answer['angle']}角度核对 {cell} 的原值，它是否影响你的建议？"
        return dict(
            checksum=digest(reply["text"]),
            role=role,
            id=reply["id"],
            target=other["role"],
            about=other["id"],
            answer=answer,
            text=question_text,
            **meter,
        )
    info = assessment(task, truth, reply, answer)
    info.update(meter)
    if correction:
        info["amendment"] = witnesses.amend(correction, role, amendment)
    if anchored and answer.get("pick") == "待补证":
        issue = gaps.get(answer["cell"])
        if issue:
            info["gap"] = issue
        else:
            info.update(grounded=False, problem="所引原件没有对应的缺值或冲突。")
    if linked and stage == REVIEW:
        info["reviewed"] = other["id"]
    if screen:
        info["assisted"] = screen["proof"]
    if stage == ANSWER:
        field = task.facts[question["answer"]["cell"]]
        info.update(
            challenge=question["id"],
            addressed=answer.get("askedValue") == field["raw"],
            changed=answer.get("pick") != other["answer"].get("pick")
            if answer and other["answer"]
            else None,
        )
    return info


def paired_event(ctx, stage, rows):
    identifiers = [r["id"] for r in rows]
    return ctx.emit(
        "selection_reveal",
        stage=stage,
        parents=identifiers,
        responses=identifiers,
        checksum=digest(rows),
    )


def discuss(ctx, task, truth, root):
    # If no option meets the hard constraints, spend no calls inventing a recommendation.
    if truth["decision"] == "均不满足":
        return dict(
            first=[],
            questions=[],
            responses=[],
            revision=None,
            review=None,
            approved=False,
            early=[],
            unanswered=0,
            reason="infeasible",
            calls=0,
        ), root
    lead, critic = ctx.run["lead"], ctx.run["reviewer"]
    seats = (lead, critic)
    first = [interview(ctx, task, truth, n, INITIAL, i + 1, [root]) for i, n in enumerate(seats)]
    revealed = paired_event(ctx, INITIAL, first)
    check = None
    counterexample = None
    if "crosscheck" in ctx.run:
        check = memory.assess(ctx.run["crosscheck"], task, truth, first)
        revealed = ctx.emit("selection_recurrence", parents=[revealed], review=check)
        check = dict(check, receipt=revealed)
        if check["given"]:
            counterexample = check
    needs_cross = (
        not all(x["grounded"] for x in first)
        or bool(truth["issues"])
        or any(x["early"] for x in first)
        or bool(task.preference and task.preference != truth["decision"])
    )
    last = list(first)
    queries = []
    responses = []
    if needs_cross:
        queries = [
            interview(
                ctx,
                task,
                truth,
                n,
                QUERY,
                i + 1,
                [revealed, first[1 - i]["id"]],
                other=first[1 - i],
                counterexample=counterexample,
            )
            for i, n in enumerate(seats)
        ]
        opened = paired_event(ctx, QUERY, queries)
        for i, who in enumerate(seats):
            incoming = queries[1 - i]
            if not all(q["answer"] for q in queries):
                continue
            result = interview(
                ctx,
                task,
                truth,
                who,
                ANSWER,
                i + 1,
                [opened, incoming["id"], first[i]["id"]],
                other=first[i],
                question=incoming,
                counterexample=counterexample,
            )
            responses.append(result)
            last[i] = result
        revealed = paired_event(ctx, ANSWER, responses)
    checks = []
    lookup = None
    if "witness" in ctx.run and responses:
        checks = witnesses.compare(task, queries, responses)
        if checks:
            lookup = ctx.emit("selection_lookup", parents=[revealed], checks=checks)
            revealed = lookup
    corrections = {c["role"]: c for c in checks if c["can_correct"]}
    candidate = last[0]
    revision = None
    screen = None
    receipt = None
    if not candidate["grounded"] or lead in corrections:
        if "screen" in ctx.run:
            screen = selection_constraints.check(task, truth, candidate)
            if screen:
                receipt = ctx.emit(
                    "selection_constraints", parents=[candidate["id"], revealed], sheet=screen
                )
        issue = candidate["problem"] or "建议的依据与被问的原值是两项检查，请核对自己的答复。"
        feedback = ctx.emit(
            "selection_return",
            parents=[candidate["id"], receipt or revealed],
            issue=issue,
        )
        revision = interview(
            ctx,
            task,
            truth,
            lead,
            REWORK,
            1,
            [candidate["id"], feedback],
            other=candidate,
            feedback=issue,
            screen=screen,
            correction=corrections.get(lead),
        )
        candidate = revision
    challenge = None
    context = receipt or revealed
    if check and check["phase"] == memory.CONTRAST:
        challenge = remedies.challenge(task, truth, ctx.run["crosscheck"], candidate)
        context = ctx.emit(
            "selection_challenge", parents=[candidate["id"], context], challenge=challenge
        )
        challenge = dict(challenge, receipt=context)
    review = interview(
        ctx,
        task,
        truth,
        critic,
        REVIEW,
        2,
        [candidate["id"], context],
        other=candidate,
        screen=screen,
        correction=corrections.get(critic),
        challenge=challenge,
    )
    # A correctly transcribed counterexample can precede a wrong proposal. The later
    # revision and independent verdict must still pass both checks before approval.
    unresolved = len(queries) - sum(r["addressed"] for r in responses)
    evidence = {}
    if checks:
        rows = witnesses.summarize(checks, revision, review)
        evidence = dict(lookup=lookup, witnesses=rows, original_unanswered=unresolved)
        unresolved -= sum(row["corrected"] for row in rows)
    approve = review["answer"].get("verdict") == "通过"
    supported = approve and candidate["grounded"] and review["grounded"] and not unresolved
    reason = (
        "aligned"
        if supported
        else "veto"
        if approve and (not candidate["grounded"] or not review["grounded"])
        else "pending"
        if unresolved
        else "different"
    )
    if check:
        evidence["crosscheck"] = memory.follow(check, responses, supported)
    if challenge:
        evidence["trial"] = remedies.conclude(challenge, review, candidate)
    decision = ctx.emit(
        "selection_check", parents=[candidate["id"], review["id"]], agreed=supported, reason=reason
    )
    return dict(
        first=first,
        questions=queries,
        responses=responses,
        revision=revision,
        review=review,
        approved=supported,
        early=[r["id"] for r in first if r["early"]],
        unanswered=unresolved,
        reason=reason,
        calls=ctx.calls,
        **evidence,
        **({"constraints": screen, "constraint_receipt": receipt} if screen else {}),
    ), decision


def visible(events):
    # A stopped or incomplete pair must not release the first answer through the generic event log.
    allowed = set()
    for item in events:
        if item["action"] != "selection_reveal":
            continue
        ids = item.get("responses", [])
        stage = item.get("stage")
        if stage not in (INITIAL, QUERY, ANSWER) or type(ids) is not list:
            continue
        group = [
            r
            for r in events
            if r["action"] == "response" and r["stage"] == stage and r["id"] < item["id"]
        ]
        if (
            len(group) == 2
            and [r["id"] for r in group] == ids
            and len({r["role"] for r in group}) == 2
            and len({r["model"] for r in group}) == 2
        ):
            allowed.update(ids)
    return [
        dict(e, text="尚未收齐，保留原答。", sealed=True)
        if e["action"] == "response"
        and e["stage"] in (INITIAL, QUERY, ANSWER)
        and e["id"] not in allowed
        else e
        for e in events
    ]
