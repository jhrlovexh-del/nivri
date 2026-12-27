"""Validate an offered structure on a new project's own labelled examples, then freeze it."""

from fractions import Fraction

from . import group_data as data
from . import group_flow, group_named, group_reuse, source_revisions
from . import group_grants as grants
from . import group_lab as lab
from . import group_rules as rules
from .store import digest, integer, require

UNSUITABLE = "借入的规则和本项目列数、比例口径、指定运算或开发组不符。没有开启留出。"
AMBIGUOUS = "现有样例不能排除其他同样简单的算法。请补充能区分这些算法的新开发组。"
REPEAT = "这些有答案组包含已使用的输入。改组名、行列次序或十进制单位不能作为新验收。"
VETO = "本项目同一口径下，该方法曾未通过留出核验，已停止借用。请核对原因和原件。"


def signature(group):
    """Quarantine permutations and power-of-ten unit relabels, without exchanging raw data."""
    columns = []
    for column in zip(*group.rows, strict=True):
        values = sorted(column)
        largest = max(map(abs, values))
        scale = Fraction(1)
        if largest:
            while largest >= 10:
                largest /= 10
                scale *= 10
            while largest < 1:
                largest *= 10
                scale /= 10
        columns.append(sorted(str(v / scale) for v in values))
    return digest(sorted(columns))


def records(run):
    if run.get("flow") == data.REUSE:
        return group_reuse.read(run)
    return data.read(run["table"], *data.instruction(run["goal"], run["table"]))


def independent(s, p, source, sheet, *, before=None, check_pending=False, duplicate=REPEAT):
    # No held-out values reach selection. Fingerprints are derived from inputs alone.
    new = [signature(group) for group in sheet.development + sheet.reserved]
    if check_pending:
        new.extend(signature(group) for group in sheet.pending)
    require(len(set(new)) == len(new), duplicate)

    def used(task):
        old = records(task)
        return {signature(c) for c in old.development + old.reserved + old.pending}

    known = used(source) if source is not None else set()
    for task in s.get("mission", p["key"]):
        if task.get("delivery") != group_flow.KIND or (before and task["id"] >= before):
            continue
        known.update(used(task))
    require(known.isdisjoint(new), duplicate)


def grant_for(s, run):
    grant = s.by_id("tool_grant", integer(run["transfer"]["grant"], 1, run["id"] - 1))
    require(
        grant
        and grant["key"] == str(run["project_id"])
        and digest(grant) == run["transfer"]["receipt"],
        data.BAD,
    )
    return grant


def live(s, run):
    grant = grant_for(s, run)
    source = s.by_id("mission", grant["run"])
    require(
        source and source.get("flow") != data.LOAN and source["project_id"] == grant["source"], data.BAD
    )
    current = s.last("project", source["key"])
    return bool(current and current["id"] == source["project_id"] and source_revisions.live(s, source))


def rejected(s, p, header, rule, *, before=None):
    for task in s.get("mission", p["key"]):
        if (
            task.get("flow") not in (data.LOAN, data.LIBRARY)
            or task["project_id"] != p["id"]
            or (before and task["id"] >= before)
        ):
            continue
        if tuple(task["transfer"]["rule"]) != rule or records(task).header != header:
            continue
        end = s.last("mission_end", str(task["id"]))
        if end and end["status"] == "blocked" and end["reason"] == "group_mismatch":
            return True
    return False


def permitted_before(s, run, before):
    grant = grant_for(s, run)
    p = s.by_id("project", run["project_id"])
    return grants.allowed_then(s, grant, before) and not rejected(
        s, p, records(run).header, tuple(run["transfer"]["rule"]), before=before
    )


def available(s, run):
    grant = grant_for(s, run)
    p = s.by_id("project", run["project_id"])
    return (
        live(s, run)
        and grants.active(s, grant)
        and not s.last("method_stop", str(grant["run"]))
        and not rejected(s, p, records(run).header, tuple(run["transfer"]["rule"]))
    )


def fits(development, percent, rule):
    return all(rules.calculate(rule, c.rows, percent) == c.value for c in development)


def compare(fields, percent, development, rule):
    # No attempt to learn a different solution when the offered method fails.
    require(len({c.value for c in development}) >= 2 and fits(development, percent, rule), UNSUITABLE)
    alternatives = [
        r for r in rules.space(len(fields), percent) if r != rule and rules.cost(r) <= rules.cost(rule)
    ]
    require(not any(fits(development, percent, r) for r in alternatives), AMBIGUOUS)
    return dict(tested=len(development), reserved=2, excluded=len(alternatives))


def compatible(program, sheet):
    return (
        len(program.header) == len(sheet.header)
        and ("%" in program.header[-1]) == sheet.percent
        and (not (specific := group_named.declared(sheet)) or specific == program.rule)
    )


def route(s, p, goal, sheet, table, citation, stamp, epoch):
    candidates = list(grants.candidates(s, p))
    require(candidates, grants.NONE)
    options = {}
    for grant, source, program in candidates:
        if compatible(program, sheet) and fits(sheet.development, sheet.percent, program.rule):
            options.setdefault(program.rule, (grant, source))
    require(options, UNSUITABLE)
    require(len(options) == 1, AMBIGUOUS)
    rule, (grant, source) = next(iter(options.items()))
    require(not rejected(s, p, sheet.header, rule), VETO)
    proof = compare(sheet.fields, sheet.percent, sheet.development, rule)
    independent(s, p, source, sheet)
    ticket = dict(grant=grant["id"], receipt=digest(grant), rule=list(rule))
    request = dict(
        op="mission_start",
        key=p["key"],
        expected=p["id"],
        stamp=stamp,
        limit=0,
        delivery=group_flow.KIND,
        goal=goal,
        table=table,
        citation=citation,
        previous_tool=epoch,
        transfer=ticket,
    )
    formula = rules.wording(rule, sheet.fields, sheet.percent)
    return dict(
        ready=True,
        kind=group_flow.KIND,
        title="在本项目验证借入方法",
        transfer=proof,
        limit=0,
        origin=citation["label"] if citation else "本次提供的新样例",
        source=citation,
        message=f"候选方法为{formula}。本项目 {proof['tested']} 个开发组符合，排除 {proof['excluded']} 种同等或更简单的解释。"
        f" 最后两组仍封存，另有 {len(sheet.pending)} 组待算。只接收获准的计算规则，不继承来源的答案、身份和权限。",
    ), request


def derived(s, run):
    require(
        run["flow"] == data.LOAN
        and run["delivery"] == group_flow.KIND
        and data.borrowing(run["goal"])
        and run["subscription"] is False
        and integer(run["limit"], 0, 0) == 0
        and run["lead"] is None
        and run["reviewer"] is None
        and run["local_seats"] == run["roster"] == [],
        data.BAD,
    )
    p = s.by_id("project", run["project_id"])
    require(p and run["key"] == p["key"], data.BAD)
    grant = grant_for(s, run)
    source, prior = grants.check(s, grant, p, before=run["id"])
    sheet = records(run)
    rule = prior.rule
    require(
        compatible(prior, sheet) and digest(list(rule)) == digest(run["transfer"]["rule"]), data.BAD
    )
    require(group_flow.fresh(s, p, sheet, before=run["id"]) == run["previous_tool"], data.BAD)
    require(not rejected(s, p, sheet.header, rule, before=run["id"]), VETO)
    independent(s, p, source, sheet, before=run["id"])
    return evaluate(run, sheet, rule)


def evaluate(run, sheet, rule):
    """Recompile and judge only after a particular loan has been validated."""
    proof = compare(sheet.fields, sheet.percent, sheet.development, rule)
    program = lab.make(rule, sheet.header)
    study = dict(
        header=list(sheet.header),
        development=len(sheet.development),
        reserved=len(sheet.reserved),
        pending=len(sheet.pending),
        transfer=proof,
        history=[],
        count=proof["excluded"] + 1,
        rule=list(rule),
        formula=program.name,
        proof=program.proof,
    )
    if run["flow"] == data.LIBRARY:
        study["history"].append(
            dict(
                formula=f"来源核对摘要 {run['transfer']['receipt'][:12]}。保留运算规则，按新表重建{program.name}。"
            )
        )
    study = lab.judge(sheet, study, program)
    body = None
    if study["state"] == "passed":
        for item in study["observations"]:
            if item["target"] is None:
                item.update(stage="新输入", reading=group_reuse.reading(Fraction(item["value"])))
        body = lab.bundle(
            study,
            program,
            run["id"],
            selection=f"借用已授权的计算规则，按本项目列名独立生成程序。已排除 {proof['excluded']} 种同等或更简单的解释。",
            review="本项目两组未参与选择的参考值均通过。未借用旧答案或模型权限。本次没有调用模型，仍需核对各组测量口径。",
        )
    reason = None if body else "group_" + study["state"]
    trace = dict(
        action="group_transfer",
        parents=[],
        source=digest(run),
        study=digest(study),
        program=program.proof,
        seal=digest([run, study, body["hashes"] if body else None]),
    )
    return trace, body, study, reason
