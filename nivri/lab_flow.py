"""Typed goal delivery for the local team. History validation never calls a tool or a model."""

import csv
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from . import bpsk, experiment_numbers, group_data, lab_contract, lab_lessons, mission_flow
from . import project_policy as policy
from .mission_flow import Halt, _object
from .store import digest, encode, require

TEXT = {"type": "string"}
PLAN = _object(
    algorithm=TEXT,
    comparison=TEXT,
    writing=TEXT,
    order={"type": "string", "enum": ["独立计算理论", "先统计再比较"]},
)
SOLVE = _object(expression=TEXT)
COMPARISONS = _object(expression={"type": "string", "enum": bpsk.comparison_space((-1, 1))})
WRITE = _object(analysis=TEXT)
TARGETS = {"simulate.py": "source", "counts.csv": "counts", "curve.svg": "curve", "report.md": "report"}
REQUIRED = {"simulate.py": "python", "counts.csv": "csv", "curve.svg": "svg", "report.md": "markdown"}
LABELS = {
    "spec": "冻结实验条件",
    "source": "编写判决算法",
    "counts": "隔离运行与逐位复算",
    "theory": "计算理论参考",
    "curve": "从计数生成曲线",
    "report": "整理实验结论",
}
LEGACY = "local-bpsk-1"
VERSION = "local-bpsk-2"
OBSERVE = _object(analysis={"type": "string", "enum": ["下降", "持平", "上升"]})


def decode(reply, schema):
    value = mission_flow._decode(reply["text"])
    require(set(value) == set(schema["properties"]), "未知回应内容")
    for key, field in schema["properties"].items():
        v = value[key]
        require(
            type(v) is str
            and 0 < len(v.strip()) <= 400
            and ("enum" not in field or v in field["enum"]),
            "回应格式无效",
        )
    return value


def build(work, version=VERSION):
    """A model splits the goal and chooses the branch order. The host owns types and hard checks."""
    later = work["order"] == "先统计再比较"
    rules = {
        "spec": policy.Rule((), "conditions", None, ("bounds",), version),
        "source": policy.Rule(("conditions",), "python", "code", ("expression",), version),
        "counts": policy.Rule(
            ("conditions", "python"), "csv", None, ("bits", "rate", "bound"), version
        ),
        "theory": policy.Rule(
            ("conditions", "csv") if later else ("conditions",), "reference", None, ("theory",), version
        ),
        "curve": policy.Rule(("csv", "reference"), "svg", None, ("plot",), version),
        "report": policy.Rule(("csv", "reference", "svg"), "markdown", "writing", ("facts",), version),
    }
    producers = {r.output: k for k, r in rules.items()}
    briefs = dict(LABELS, source=work["algorithm"], theory=work["comparison"], report=work["writing"])
    rows = [
        dict(key=k, kind=k, after=[producers[dep] for dep in rule.inputs], instruction=briefs[k])
        for k, rule in rules.items()
    ]
    return policy.compile_plan(encode({"steps": rows}), rules, REQUIRED, TARGETS, limit=8)


def roster(crew, reviewer):
    return [
        {k: m[k] for k in ("role", "name", "port", "model", "tokens", "revision", "binding", "member")}
        for m in [*crew, reviewer]
    ]


def assign(plan, run):
    taught = run.get("lesson")
    prior_authors = set(taught["authors"]) if taught else set()
    # The alternate seat gets the same first prompt. A new seat may still share weights.
    if not any(m["role"] not in prior_authors | {run["reviewer"]} for m in run["local_seats"]):
        prior_authors.clear()
    members = [
        policy.Member(
            str(m["role"]),
            m["model"].casefold(),
            str(m["port"]),
            frozenset(
                {"review"}
                if m["role"] == run["reviewer"]
                else {"writing"}
                if m["role"] in prior_authors
                else {"code", "writing"}
            ),
            frozenset(run["experience"].get(str(m["role"]), [])),
        )
        for m in run["local_seats"]
    ]
    team = policy.choose_team(plan, members, {str(run["lead"])})
    require(team.reviewer.key == str(run["reviewer"]), "复核成员冲突")
    return team


def prior(s, p, seats):
    """Use local, independently approved task history only as a tie breaker."""
    found = {}
    for old in reversed(list(s.get("mission", p["key"]))):
        if (
            old.get("flow") != VERSION
            or old["project_id"] != p["id"]
            or old.get("without_lesson")
            or s.last("lab_stop", str(old["id"]))
        ):
            continue
        end = s.last("mission_end", str(old["id"]))
        if not end or end.get("status") != "delivered":
            continue
        try:
            verified(s, old, end)
        except (ValueError, TypeError, KeyError, IndexError, Halt):
            continue
        for ability, role in end["artifact"]["owners"].items():
            if any(m["role"] == role and m in old["local_seats"] for m in seats):
                found.setdefault(str(role), []).append(ability)
        break
    return found


class Session:
    """One append-only stream. With no job, only previously recorded actions are permitted."""

    def __init__(self, run, events, job=None, *, observations=None):
        require(not observations or job is None, experiment_numbers.BAD)
        self.observations = observations
        self.run = run
        self.public = run.get("flow") == group_data.PUBLIC
        self.seats = {m["role"]: m for m in run["team_seats" if self.public else "local_seats"]}
        self.job = job
        self.history = list(reversed(events))
        self.calls = 0

    def take(self, action, **data):
        require(self.history, "缺少回执")
        e = self.history.pop()
        require(e["action"] == action and all(e[k] == v for k, v in data.items()), "不匹配的历史记录")
        return e

    def emit(self, action, **data):
        if self.history:
            return self.take(action, **data)["id"]
        require(self.job is not None, "缺少运行事件")
        return self.job.event(action, **data)

    def independent_tests(self, stage, propose):
        """Join two local proposals by their planned parts, never by completion time."""
        bad = group_data.BAD
        require(
            self.run["flow"] in (group_data.DISCOVERY, group_data.TRIALS)
            and self.run["subscription"] is False
            and self.run["limit"] == group_data.TRIAL_BUDGET
            and self.calls == 0,
            bad,
        )
        # The shared event chain was checked in chronological order. Only partition
        # this contiguous prefix. Session.ask still checks each request and its exact reply.
        saved = {1: [], 2: []}
        while self.history:
            event = self.history[-1]
            if event["action"] not in ("request", "response") or event.get("stage") != stage:
                break
            part = event["part"]
            require(type(part) is int and part in saved and len(saved[part]) < 2, bad)
            saved[part].append(self.history.pop())
        missing = [part for part, history in saved.items() if not history]
        require(not missing or not self.history, bad)

        def one(part):
            # Each worker owns one cursor. Only Run owns the durable event stream,
            # model controls, cancellation state and the actual call counter.
            child = Session(self.run, saved[part], None if saved[part] else self.job)
            answer = propose(child, part)
            require(child.calls == 1 and not child.history, bad)
            return part, answer

        # Validate all recorded work *before* scheduling anything missing.
        # A recorded request without its response raises unresolved in Session.ask.
        answers = dict(one(part) for part in saved if saved[part])
        if missing:
            require(self.job is not None, bad)
            self.job.reserve(len(missing) + 2)
            if len(missing) == 1:
                answers.update([one(missing[0])])
            else:
                with ThreadPoolExecutor(max_workers=2, thread_name_prefix="nivri-trial") as pool:
                    answers.update(pool.map(one, missing))
        self.calls = 2
        return answers[1], answers[2]

    def ask(
        self, role, stage, instruction, material, schema, part, parents, reserve, *, assignment=None
    ):
        self.calls += 1
        if self.calls + reserve > self.run["limit"]:
            raise Halt("budget")
        seat = self.seats[role]
        tokens = 360
        if self.public:
            require(
                self.run["subscription"] is True
                and seat.get("provider") == "codex"
                and assignment
                and schema
                and stage in ("独立设计测试", "补充不同反例", "对照程序复核"),
                group_data.BAD,
            )
        if self.history:
            body = mission_flow.prompt(
                seat["model"],
                seat["tokens"],
                self.public,
                stage,
                instruction,
                self.run["goal"],
                material,
                tokens,
                schema,
                assignment,
            )
            request = self.take(
                "request",
                stage=stage,
                role=role,
                part=part,
                model=seat["model"],
                provider="codex" if self.public else "local",
                parents=parents,
                request_hash=digest(body),
            )
            if not self.history:
                raise Halt("unresolved")
            return self.take(
                "response",
                stage=stage,
                part=part,
                role=role,
                model=seat["model"],
                request=request["id"],
            )
        require(self.job is not None, "缺少模型请求")
        self.job.reserve(1 + reserve)
        who = next(w for w in self.job.seats if w["role"] == role)
        return self.job.call(
            who,
            stage,
            instruction,
            material,
            tokens=tokens,
            part=part,
            parents=parents,
            schema=schema,
            assignment=assignment,
        )

    def witness(self, code, parents):
        """A fresh sandbox for the reviewer. Return observed rows, never a reference key."""
        probes = [-0.25, 0.0, 0.25]
        key = dict(source=digest(code), image=bpsk.workshop.IMAGE, parents=parents, probes=probes)
        if self.history:
            e = self.take("witness", **key)
            bits = e["bits"]
            event = e["id"]
        else:
            require(self.job is not None, "缺少复核实验回执")
            self.job.before_send()
            try:
                bits = bpsk.workshop.execute(code, probes).get("actual")
            except bpsk.workshop.RuntimeInterrupted as exc:
                raise bpsk.interrupted(exc) from exc
            event = self.emit("witness", bits=bits, **key)
        if (
            type(bits) is not list
            or any(type(b) is not int for b in bits)
            or bits != [int(x >= 0) for x in probes]
        ):
            raise Halt("lab_mismatch")
        return "\n".join(
            f"输入 x={x:g} 时，实测输出比特为 {b}" for x, b in zip(probes, bits, strict=True)
        ), event

    def measure(self, spec, code, parent):
        args = dict(parent=parent, source=digest(code), inputs=digest(spec), image=bpsk.workshop.IMAGE)
        if self.history:
            e = self.take("measurement", **args)
            if e.get("failure"):
                raise ValueError(e["failure"])
            return e["bits"], e["id"]
        require(self.job is not None, "缺少隔离运行记录")
        self.job.before_send()
        try:
            bits = bpsk.measure(spec, code)
        except ValueError as e:
            self.emit("measurement", **args, failure=str(e))
            raise
        return bits, self.emit("measurement", **args, bits=bits)


def review(ctx, report, code, rows, stamp, parents, proof=""):
    first, last = rows[0][2], rows[-1][2]
    expected = "减少" if last < first else "增加" if last > first else "不变"
    reviewer = ctx.run["reviewer"]
    decision = dict(
        verdict={"type": "string", "enum": ["通过", "返工", "证据不足"]},
        target={"type": "string", "enum": ["结论", "算法"]},
    )
    schema = _object(
        direction={"type": "string", "enum": ["减少", "增加", "不变"]},
        at_zero={"type": "string", "enum": ["0", "1"]},
        **decision,
    )
    material = report + "\n判决程序\n" + code
    if proof:
        material += "\n" + proof
    reply = ctx.ask(
        reviewer,
        "实验复核",
        "独立复核判决代码、报告与结论。direction 填首末两行错误数变化方向，at_zero 填输入零时的输出比特。"
        "verdict 选通过、返工或证据不足。target 填你核查的重点。",
        material + f"\n首行误码 {first} 位，末行误码 {last} 位。",
        schema,
        0,
        parents,
        0,
    )
    try:
        v = decode(reply, schema)
        if v["verdict"] == "证据不足":
            raise Halt("uncertain")
        if proof and v["verdict"] == "返工" and (v["direction"] != expected or v["at_zero"] != "1"):
            raise Halt("lab_review")
        require(v["direction"] == expected and v["at_zero"] == "1", "复核观察与实测不符")
    except ValueError:
        ctx.emit("invalid", source=reply["id"], stage="实验复核")
        # Separate both obligations. Neither sees the earlier judgement or the other's answer.
        compare = _object(larger={"type": "string", "enum": [*sorted({str(first), str(last)}), "相等"]})
        boundary = _object(at_zero={"type": "string", "enum": ["0", "1"]})
        a = ctx.ask(
            reviewer,
            "独立核数",
            "比较两个十进制整数。只输出 JSON。",
            proof or f"A = {first}，B = {last}。",
            compare,
            0,
            parents,
            2,
            assignment="将两个数中较大的那个数填入 larger，二者相等则填相等。",
        )
        witness, event = ctx.witness(code, parents)
        z = ctx.ask(
            reviewer,
            "独立验码",
            "根据独立容器实际返回的记录核对判决。只输出 JSON。",
            code + "\n复跑记录\n" + witness,
            boundary,
            0,
            [*parents, event],
            1,
            assignment="查看 x=0 那行，把实际输出比特填入 at_zero。",
        )
        try:
            observed = decode(a, compare)["larger"]
            zero = decode(z, boundary)["at_zero"]
            direction = "不变" if observed == "相等" else "减少" if observed == str(first) else "增加"
            require(
                direction == expected and zero == "1" and (first != last or observed == "相等"),
                "独立核对未通过",
            )
        except ValueError:
            raise Halt("lab_review") from None
        schema = _object(**decision)
        reply = ctx.ask(
            reviewer,
            "实验复核",
            "独立判断结论是否符合表中趋势、判决是否合理。verdict 选通过、返工或证据不足。target 选核查重点。只输出 JSON。",
            material + f"\n你的比较结果为{direction}，零点判为{zero}。",
            schema,
            0,
            [*parents, a["id"], z["id"]],
            0,
        )
        try:
            v = dict(decode(reply, schema), direction=direction, at_zero=zero)
        except ValueError:
            raise Halt("lab_review") from None
        if v["verdict"] == "证据不足":
            raise Halt("uncertain")
    v["reason"] = (
        f"首末点错误数 {first} → {last}（{v['direction']}），零点判为 {v['at_zero']}。复核重点为{v['target']}。"
    )
    ctx.emit("inspection", review=reply["id"], stamp=stamp, **v)
    return reply["id"], v


def recorded_analysis_v1(reply):
    note = decode(reply, WRITE)["analysis"].strip()
    require(
        8 <= len(note) <= 320
        and not any(c.isdigit() or c in "%％<>[]\x60#*_|\n\r" for c in note)
        and any(
            word in note.lower() for word in ("误码", "信噪", "噪声", "波动", "样本", "理论", "ber")
        ),
        "只用一段中文解释误码率与信噪比或样本波动，不抄数字、公式或百分比。",
    )
    return note


def execute(ctx):
    run = ctx.run
    version = run["flow"]
    legacy = version == LEGACY and ctx.job is None and bool(ctx.history)
    require(legacy or version == VERSION, "实验版本不可执行")
    spec = bpsk.recorded_protocol_v1(run["goal"]) if legacy else bpsk.protocol(run["goal"])
    require(
        spec == run["protocol"] and not run["subscription"],
        "实验版本或来源不符",
    )
    for trial in range(2):
        planning = ctx.ask(
            run["lead"],
            "项目拆解",
            "把用户目标拆成三个具体工作说明。algorithm 说明 Python 接收判决任务，comparison 说明如何比较实测和理论，"
            "writing 说明最终分析重点。order 自选独立计算理论或先统计再比较。每项一句短中文，输出 JSON。",
            encode(spec),
            PLAN,
            0,
            [],
            3,
        )
        try:
            plan = build(decode(planning, PLAN), version)
            break
        except ValueError:
            ctx.emit("invalid", stage="项目拆解", source=planning["id"])
    else:
        raise Halt("bad_plan")
    team = assign(plan, run)
    who = {k: int(m.key) for k, m in team.owners}
    indices = {s.key: i + 1 for i, s in enumerate(plan.steps)}
    tasks = [
        dict(
            index=indices[s.key],
            key=s.key,
            task=s.instruction,
            role=who.get(s.key, 0),
            after=[indices[p] for p in s.after],
        )
        for s in plan.steps
    ]
    ctx.emit("plan", source=planning["id"], tasks=tasks)
    scope = digest(
        [run["id"], run["project_id"], run["goal"], run["local_seats"], spec, planning["id"], version]
    )
    lesson = run.get("lesson")
    pending = bool(lesson)
    switch = False
    paired_id = None
    if lesson:
        scope = digest([scope, lesson])
        ctx.emit(
            "trial_frozen",
            origin=lesson["origin"],
            rule=lesson["version"],
            method=digest(lesson),
            inputs=digest(spec),
            author=who["source"],
            probes=len(lesson["probes"]),
            additional_model_calls=0,
        )
    evidence = {}
    history = []
    feedback = ""
    cause = planning["id"]
    checked = set()
    excluded = set()
    proof = ""
    recount_id = None
    for cycle in range(mission_flow.MAX_REWORK + 1):
        root = None
        failure = ""
        while len(evidence) < len(plan.steps):
            available = policy.ready(plan, team, evidence)
            require(available, "没有可执行的工作")
            for s in plan.steps:
                key = s.key
                if key not in available:
                    continue
                parents = [int(evidence[k].receipt) for k in s.after]
                refs = list(dict.fromkeys([planning["id"], *parents, cause]))
                try:
                    if key == "spec":
                        data = encode(spec)
                        receipt = ctx.emit("protocol", spec=spec, part=indices[key])
                    elif key == "source" and key not in who:
                        expression = (
                            lesson["correct"] if switch else bpsk.infer_threshold({-1: 0, 1: 1}, 1)
                        )
                        code = bpsk.solver(expression)
                        data = bpsk.experiment_source(spec, code)
                        if switch:
                            receipt = ctx.emit(
                                "lesson_used",
                                expression=expression,
                                part=indices[key],
                                origin=lesson["origin"],
                                parents=[*refs, paired_id],
                            )
                        else:
                            receipt = ctx.emit(
                                "synthesis", expression=expression, part=indices[key], parents=refs
                            )
                    elif key == "source":
                        reply = ctx.ask(
                            who[key],
                            "编写算法",
                            "编写 BPSK 硬判决。x 是一个接收实数，发送位 0 映射为 -1，位 1 映射为 +1，等距归 1。"
                            "在 JSON 的 expression 里只写一个 Python 条件表达式，输出单个比特。"
                            "只可用 x、常量、比较、if else、int 和 abs，不写函数、赋值或解释。",
                            (s.instruction if legacy else "校准点 -1 对应 0，+1 对应 1。")
                            + "\n"
                            + feedback,
                            SOLVE
                            if legacy
                            else _object(
                                expression={
                                    "type": "string",
                                    "enum": [
                                        choice
                                        for choice in COMPARISONS["properties"]["expression"]["enum"]
                                        if choice not in excluded
                                    ],
                                }
                            ),
                            indices[key],
                            refs,
                            2,
                            assignment=None
                            if legacy
                            else (
                                "只选判决表达式。x 是接收到的符号，负数判 0，正数判 1，恰好为零时判 1。"
                                "比较结果为真时输出 1，为假时输出 0。"
                            ),
                        )
                        cause = reply["id"]
                        expression = decode(reply, SOLVE)["expression"]
                        require(legacy or expression not in excluded, "该判决已被反例推翻")
                        code = bpsk.solver(expression)
                        data = bpsk.experiment_source(spec, code)
                        receipt = reply["id"]
                    elif key == "theory":
                        data = encode(
                            ctx.observations.theory
                            if ctx.observations
                            else [bpsk.replay.theory(x) for x in spec["db"]]
                        )
                        receipt = ctx.emit("reference", values=data, parents=parents, part=indices[key])
                    elif key == "counts":
                        try:
                            bits, receipt = ctx.measure(spec, code, parents[-1])
                        except ValueError as error:
                            if switch:
                                if str(error).startswith("复算失败"):
                                    ctx.emit(
                                        "lesson_rejected",
                                        origin=lesson["origin"],
                                        reason=str(error),
                                        part=indices[key],
                                        source=parents[-1],
                                    )
                                raise Halt("lab_mismatch") from None
                            if pending:
                                pair = lab_lessons.compare(
                                    lesson, spec, expression, str(error), observations=ctx.observations
                                )
                                paired_id = ctx.emit("trial_compared", original=parents[-1], **pair)
                                switch = pair["switch"]
                                pending = False
                            raise
                        if pending:
                            pair = lab_lessons.compare(
                                lesson, spec, expression, "", observations=ctx.observations
                            )
                            paired_id = ctx.emit("trial_compared", original=parents[-1], **pair)
                            pending = False
                        rows, files = bpsk.verify(spec, bits)
                        native = None
                        if ctx.observations:
                            # Run both the local check and the original, exact CSV check.
                            native = lab_contract.recount(
                                files["raw.csv"], files["counts.csv"], rows, bpsk.replay.samples(spec)
                            )
                            rows, files = ctx.observations.rebuild(spec, bits, rows)
                        if not legacy:
                            try:
                                totals = lab_contract.recount(
                                    files["raw.csv"],
                                    files["counts.csv"],
                                    rows,
                                    ctx.observations.samples(spec)
                                    if ctx.observations
                                    else bpsk.replay.samples(spec),
                                )
                            except (ValueError, csv.Error, StopIteration, KeyError):
                                raise Halt("lab_mismatch") from None
                            require(native is None or native == totals, experiment_numbers.BAD)
                            proof = lab_contract.comparison_proof(totals)
                            recount_id = ctx.emit(
                                "recount",
                                parent=receipt,
                                totals=totals,
                                source=digest(files["raw.csv"]),
                                summary=digest(files["counts.csv"]),
                            )
                        data = files["counts.csv"]
                        files["simulate.py"] = evidence["source"].output.decode("utf8")
                    elif key == "curve":
                        data = bpsk.curve(rows)
                        files["curve.svg"] = data
                        receipt = ctx.emit(
                            "figure", sha256=digest(data), parents=parents, part=indices[key]
                        )
                    elif key == "report":
                        reply = ctx.ask(
                            who[key],
                            "实验解读",
                            (
                                "观察 CSV。analysis 只用一两句中文解释信噪比与误码率的关系和样本局限。"
                                "不能抄数字、百分比或公式，具体结果由程序填表。输出 JSON。"
                            )
                            if legacy
                            else "按表中第一行和最后一行的实测误码率比较。末行比首行小时填下降，"
                            "大时填上升，相同填持平。analysis 只填这三个词之一，输出 JSON。",
                            s.instruction + "\n" + files["counts.csv"] + "\n" + feedback,
                            WRITE if legacy else OBSERVE,
                            indices[key],
                            refs,
                            1,
                        )
                        cause = reply["id"]
                        note = (
                            recorded_analysis_v1(reply)
                            if legacy
                            else lab_contract.observation(decode(reply, WRITE)["analysis"], rows)
                        )
                        data = bpsk.notes(spec, rows, note)
                        files["report.md"] = data
                        receipt = reply["id"]
                    else:
                        raise Halt("bad_plan")
                except ValueError as exc:
                    if key not in {"source", "counts", "report"}:
                        raise
                    root = "report" if key == "report" else "source"
                    failure = str(exc)
                    break
                evidence[key] = policy.Evidence(
                    str(receipt),
                    data.encode(),
                    str(who[key]) if key in who else "tool:" + key,
                    tuple(map(str, parents)),
                    tuple((k, "pass") for k in s.rule.checks),
                )
                ctx.emit(
                    "checked",
                    node=key,
                    part=indices[key],
                    receipt=receipt,
                    sha256=digest(data),
                    parents=parents,
                    checks=list(s.rule.checks),
                )
            if root:
                break
        if not root:
            report = files["report.md"]
            hashes = bpsk.inventory(files)
            stamp = policy.manifest(plan, team, digest([scope, hashes]), evidence)
            bundle_id = digest(hashes)
            if bundle_id in checked:
                raise Halt("stalled")
            checked.add(bundle_id)
            parents = [int(e.receipt) for e in evidence.values()]
            if recount_id is not None:
                parents.append(recount_id)
            review_id, decision = review(ctx, report, code, rows, stamp, parents, proof)
            if decision["verdict"] == "通过":
                policy.authorize(
                    plan,
                    team,
                    digest([scope, hashes]),
                    evidence,
                    reviewer=str(run["reviewer"]),
                    stamp=stamp,
                    verdict="pass",
                )
                require(not ctx.history, "存在未核对回件")
                owners = {s.rule.capability: who[s.key] for s in plan.steps if s.key in who}
                return dict(
                    stamp=stamp,
                    hashes=hashes,
                    owners=owners,
                    draft=int(evidence["report"].receipt),
                    review=review_id,
                ), files
            root = "source" if decision["target"] == "算法" else "report"
            failure = decision["reason"]
            cause = review_id
        history.append((root, failure))
        if (
            root == "source"
            and (switch or len(history) >= 2 and history[-2][0] == "source")
            and key in ("counts", "source")
            and "source" in who
        ):
            # Switch methods once. Credit goes to the local tool, never to a model that failed.
            plan = replace(
                plan,
                steps=tuple(
                    replace(step, rule=replace(step.rule, capability=None))
                    if step.key == "source"
                    else step
                    for step in plan.steps
                ),
            )
            team = replace(team, owners=tuple((k, m) for k, m in team.owners if k != "source"))
            who.pop("source")
        elif policy.stalled(history):
            raise Halt("stalled")
        if cycle >= mission_flow.MAX_REWORK:
            raise Halt("rejected")
        bad = policy.invalidate(plan, plan, {root})
        for node in bad:
            evidence.pop(node, None)
        feedback = "上次未通过。请修正：" + failure
        if root == "source" and key == "counts":
            if not legacy and failure.startswith("复算失败"):
                excluded.add(expression)
            feedback += "请改用直接比较。距离原点相同的正负数应得到相反的判断。"
        ctx.emit(
            "return",
            part=indices[root],
            affected=sorted(indices[k] for k in bad),
            reason=failure,
            source=cause,
        )
    raise Halt("rejected")


def verified(s, run, end):
    """Read-only replay checks every input, request/response, recalculated file and approval."""
    lab_lessons.validate(s, run, verified, history=True)
    events = list(s.get("mission_event", str(run["id"])))
    numbers = experiment_numbers.read(s, run, end)
    artifact, files = execute(Session(run, events, observations=numbers))
    require(artifact == end["artifact"], "回执或文件版本不一致")
    return dict(
        artifact,
        text=files["report.md"],
        curve=files["curve.svg"],
        archive=bpsk.package(files),
        points=[list(map(float, r.split(","))) for r in files["counts.csv"].splitlines()[1:]],
    )
