"""Freeze a challenger from a single project disagreement. No adoption or dispatch here."""

from . import (
    group_checker,
    group_discovery,
    group_gap,
    group_named,
    group_reuse,
    group_rules,
    source_revisions,
)
from . import group_data as data
from . import group_lab as lab
from .store import integer, require

VERSION = "group-challenge/1"
PROGRAM = "请根据本项目工具偏差生成候选工具"
TEAM = "请本机团队根据本项目工具偏差生成候选工具"
DISCOVER = "找出计算规律，做成以后能用的工具。"
STALE = "当前没有可独立核对的唯一工具偏差。请重新检查项目和新依据。"
COLLISION = "候选自检和封存组有相同输入，不能作为独立检验。"


def directive(text):
    return {PROGRAM: "challenge", TEAM: "team_challenge"}.get(text.rstrip("。"))


def _goal(header, teamed):
    if teamed:
        return DISCOVER
    return f"请根据项目样例，生成按{header[0]}，计算{header[-1]}的 Python 工具。"


def independent(sheet, program):
    protected = {case.fingerprint() for case in (*sheet.reserved, *sheet.pending)}
    require(not any(data.input_fingerprint(rows) in protected for rows, _ in program.checks), COLLISION)


def preview(s, gap, request, teamed, compile_task):
    """A developer cannot switch to a more attractive table or a different budget."""
    require(gap, STALE)
    note = s.by_id("note", gap["source"])
    ref = source_revisions.signature(s, note)
    sheet = data.read(note["message"], None, None)
    require(list(sheet.header) == gap["header"], STALE)
    group_named.check(sheet)
    study, program = lab.train(sheet)
    if not program:
        raise ValueError(group_discovery.incomplete(study, sheet.fields))
    group_discovery.validate(sheet, program)
    independent(sheet, program)
    goal = _goal(sheet.header, teamed)
    public, task = compile_task(goal, ref["hash"])
    if not task:
        return public, None
    limit = data.TRIAL_BUDGET if teamed else 0
    require(
        task.get("delivery") == "group_tool"
        and task.get("goal") == goal
        and task.get("citation") == ref
        and task.get("table") == note["message"]
        and task["limit"] == limit
        and not task.get("transfer")
        and not task.get("reuse"),
        STALE,
    )
    task["challenge"] = dict(protocol=VERSION, request=request, baseline=gap, proposal=program.proof)
    summary = dict(
        origin=gap["origin"],
        source=gap["source"],
        previous=gap["formula"],
        candidate=program.name,
        corrected=len(gap["differences"]),
        reserved=len(sheet.reserved),
        field_evidence=False,
    )
    msg = (
        f"原工具 #{gap['origin']} 用{gap['formula']}。候选用{program.name}，"
        f"符合全部开发组，其中 {summary['corrected']} 组曾有偏差。"
        "冻结程序后分别复算两组留出。全部符合且至少修正一组才交付。不会替换或停用原工具。"
    )
    if teamed:
        msg += "两人各自设计测试，必要时返工一次，复核人独立选定实现。"
    return dict(public, title="核对候选工具", challenge=summary, message=msg), task


def baseline(s, run):
    gap = run["challenge"]["baseline"]
    old = s.by_id("mission", integer(gap["origin"], 1, run["id"] - 1))
    require(
        old
        and old["key"] == run["key"]
        and old["flow"] != data.LOAN
        and not old["subscription"]
        and group_reuse.reusable_origin(old),
        data.BAD,
    )
    return old


def request(run):
    from . import project_purpose

    plan = run["challenge"]
    require(isinstance(plan, dict) and plan.get("protocol") == VERSION, data.BAD)
    goal = plan.get("request")
    teamed = run["limit"] == data.TRIAL_BUDGET
    expected = "team_challenge" if teamed else "challenge"
    require(type(goal) is str and project_purpose.mode(goal) == expected, data.BAD)
    return goal


def historical(s, run):
    """Rebind immutable evidence, independent of later task retirement or a change of stage."""
    if "challenge" not in run:
        return
    request(run)
    plan = run["challenge"]
    gap = plan["baseline"]
    old = baseline(s, run)
    end = s.last("mission_end", str(old["id"]))
    project = s.by_id("project", run["project_id"])
    note = source_revisions.original(s, run)
    require(
        (run["flow"], run["limit"]) in ((data.VERSION, 0), (data.DISCOVERY, data.TRIAL_BUDGET))
        and project
        and project["key"] == run["key"]
        and group_reuse.in_scope(s, project, old)
        and end
        and end["id"] < note["id"] == gap["source"]
        and run["goal"] == _goal(gap["header"], run["flow"] == data.DISCOVERY),
        data.BAD,
    )
    program, method = group_reuse.recover(s, old, end)
    require(
        gap["receipt"] == method["receipt"]
        and gap["formula"] == program.name
        and gap["rule"] == list(program.rule)
        and gap["header"] == list(program.header),
        data.BAD,
    )


def available(s, run, *, starting=False):
    if "challenge" not in run:
        return True
    try:
        if starting:
            project = s.last("project", run["key"])
            return bool(
                project
                and project["id"] == run["project_id"]
                and group_gap.still_unique(s, project, run["challenge"]["baseline"])
            )
        return source_revisions.live(s, baseline(s, run))
    except source_revisions.ERRORS:
        return False


def judge(run, sheet, study, frozen):
    """Compare old and frozen candidate on identical inputs only after trial review."""
    if "challenge" not in run:
        return lab.judge(sheet, study, frozen)
    plan = run["challenge"]
    gap = plan["baseline"]
    rule = tuple(gap["rule"])
    require(
        list(sheet.header) == gap["header"]
        and len(sheet.reserved) == 2
        and lab.make(frozen.rule, sheet.header).proof == plan["proposal"]
        and rule != frozen.rule,
        data.BAD,
    )
    independent(sheet, frozen)
    result = lab.judge(sheet, study, frozen)
    old = lab.make(rule, sheet.header)
    expression = group_checker.parse(old.source, old.header)
    checks = []
    differences = []
    buckets = {
        name: dict(corrected=0, retained=0, regressed=0, unresolved=0)
        for name in ("development", "reserved")
    }
    missing = False
    cases = sheet.development + sheet.reserved
    for case, actual in zip(cases, result["observations"][: len(cases)], strict=True):
        prior = group_checker.predict(expression, case.rows)
        candidate = group_rules.calculate(frozen.rule, case.rows, sheet.percent)
        require(
            prior == group_rules.calculate(rule, case.rows, sheet.percent)
            and (str(candidate) if candidate is not None else None) == actual["value"]
            and actual["target"] == str(case.value)
            and actual["lines"] == list(case.lines),
            data.BAD,
        )
        prior_ok, ok = prior == case.value, candidate == case.value
        if prior is None or candidate is None:
            outcome = "unresolved"
            missing = True
        elif ok:
            outcome = "retained" if prior_ok else "corrected"
        else:
            outcome = "regressed" if prior_ok else "unresolved"
        bucket = "development" if actual["stage"] == "开发" else "reserved"
        buckets[bucket][outcome] += 1
        item = dict(
            lines=actual["lines"],
            original=None if prior is None else str(prior),
            reference=actual["target"],
        )
        if bucket == "development" and not prior_ok:
            differences.append(item)
        checks.append(dict(item, candidate=actual["value"], stage=actual["stage"], outcome=outcome))
    require(differences == gap["differences"] and len(differences) >= 2, data.BAD)
    result["comparison"] = dict(
        origin=gap["origin"],
        source=gap["source"],
        previous=old.name,
        candidate=frozen.name,
        observations=checks,
        activated=False,
        field_evidence=False,
        **buckets,
    )
    if result["state"] == "passed" and (missing or not buckets["reserved"]["corrected"]):
        result.update(state="unproven", message=lab.ISSUES["unproven"])
    return result
