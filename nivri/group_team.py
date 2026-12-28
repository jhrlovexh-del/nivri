"""One autonomous team run, from two blind proposals to a reviewed Python tool."""

from . import (
    document_trace,
    group_contrast,
    group_runtime,
    group_trials,
    lab_flow,
    public_tool,
    source_revisions,
)
from . import group_calculator as calculator
from . import group_data as data
from . import group_lab as lab
from . import group_panel as panel
from .store import digest, integer, require

VERSIONS = data.TEAM_VERSIONS
BAD = data.BAD
REASONS = {
    "group_unchanged": "主笔看过开发反例后，仍未选出符合参考值的算法。已停止返工，未开启留出组。",
    **group_trials.REASONS,
    "group_declined": "没有收到可执行的复核算法。未打开留出组。",
    "group_different": "复核人再次选择了另一种算法，试算不能作为该程序的复核。未打开留出组。",
    "group_inconsistent": "独立计算器和程序源码试算不符，已停止复核。未打开留出组。",
    "group_returned": "复核人退回或暂缓了这份程序，未打开留出组。",
    "group_wrong": "复核人的新输入结果与源码不符，未打开留出组。",
    "group_unsigned": "没有可核实的末稿复核，未打开留出组。",
}


def version(limit, previous=None):
    if type(limit) is int and limit == data.TRIAL_BUDGET:
        return data.TRIALS
    if integer(limit, data.BUDGET, data.WITH_TOOL) == data.BUDGET:
        return data.TEAM_VERSION
    return data.ASSISTED if previous == data.ASSISTED else data.CONTRAST


def protocol(goal, limit, previous=None):
    if data.discovering(goal):
        require(type(limit) is int and limit == data.TRIAL_BUDGET, BAD)
        return (
            previous
            if previous in (data.DISCOVERY_V1, data.DISCOVERY_V2, data.DISCOVERY_V3)
            else data.DISCOVERY
        )
    return version(limit, previous)


def plan(lead, reviewer):
    return [
        dict(job="封存留出并核对开发样例", role=None, after=[]),
        dict(job="独立推导算法", role=lead, after=[1]),
        dict(job="独立推导算法", role=reviewer, after=[1]),
        dict(job="指出原稿反例", role=reviewer, after=[2, 3]),
        dict(job="核算反例并选择最简单的解释", role=None, after=[2, 3, 4]),
        dict(job="按需返工一次", role=lead, after=[5]),
        dict(job="冻结程序和新输入", role=None, after=[5, 6]),
        dict(job="复核程序并独立试算", role=reviewer, after=[7]),
        dict(job="通过后检验留出并打包", role=None, after=[8]),
    ]


def credit(team, rule):
    if team["author"]["rule"] == rule:
        return "双方独立提出" if team["critic"]["rule"] == rule else "主笔首答"
    if team["critic"]["rule"] == rule:
        return (
            "复核人首答，主笔返工后也选中"
            if team["revision"] and team["revision"]["rule"] == rule
            else "复核人首答"
        )
    if team["revision"] and team["revision"]["rule"] == rule:
        return "主笔返工"
    return "仅程序选出，成员未提出"


def report(team, calls):
    review = team["review"]
    rows = [
        f"本机模型调用 {calls} 次。最终算法来源　{team['credit']}。生成、选择和检验由本机程序完成。"
    ]
    for name, record in (
        ("主笔首答", team["author"]),
        ("复核人首答", team["critic"]),
        ("主笔返工", team["revision"]),
    ):
        if record:
            note = f"{name}　席位 {record['role']}，回件 #{record['receipt']}　{record['formula']}"
            if record["errors"]:
                error = record["errors"][0]
                note += f"。开发组 {error['group']} 算得 {error['value']}，应为 {error['expected']}。"
            rows.append(note)
    if c := team["challenge"]:
        rows.append(
            f"质疑核对　回件 #{c['receipt']}　{c['status']}　{c['group']}　{c['value'] or '无数值'}"
        )
    if team.get("contrasts"):
        rows[0] = (
            f"本机模型调用 {calls} 次。两份首答均被推翻。程序提出候选，主笔和复核人在程序对照中改选。"
        )
        rows.extend(group_contrast.describe(c) for c in team["contrasts"])
    if calculation := team.get("calculation"):
        rows.append(calculator.explanation(calculation))
    rows.extend(
        [
            f"末稿复核　回件 #{review['receipt']}　程序 {review['proof'][:12]}　{review['verdict']}。",
            f"复核输入　{panel.records(review['input'])}　复核回答与程序结果一致，均为 {review['expected']}。",
            "试算仅指一次有候选项的核对。留出组来自同一张表，不能证明成员已学会该方法。",
        ]
    )
    return "\n\n".join(rows)


def freeze(ctx, sheet, team, parents):
    study, program = lab.train(sheet)
    author, critic = team["author"], team["critic"]
    team.update(revision=None, review=None, credit=None)
    if not program:
        return study, None, parents
    if author["rule"] != study["rule"]:
        feedback = panel.correction(author, critic)
        if ctx.run["flow"] in data.AIDED and critic["rule"]:
            feedback += f"同事首答不符合的开发组有 {len(critic['errors'])} 个。\n"
        event = ctx.emit("group_return", parents=parents, feedback=digest(feedback))
        if ctx.run["flow"] == data.CONTRAST and author["errors"] and critic["errors"]:
            team["contrasts"] = []
            revision = group_contrast.select(ctx, sheet, program, team, [event])
        else:
            revision = panel.propose(ctx, sheet, author["role"], 4, [event], feedback)
        team["revision"] = revision
        parents = [revision["receipt"]]
        if team.get("contrasts") and revision["rule"] != study["rule"]:
            return dict(study, state="unchanged", message=REASONS["group_unchanged"]), None, parents
    team["credit"] = credit(team, study["rule"])
    proposals = [author, critic, team["revision"]]
    test = panel.probe(sheet, program, proposals)
    sealed = ctx.emit(
        "group_freeze",
        parents=parents,
        proof=program.proof,
        proposals=digest(proposals),
        challenge=digest(test),
    )
    calculation = None
    if ctx.run["flow"] in data.AIDED:
        calculation, sealed = calculator.run(ctx, sheet, program, test, team, sealed)
        team["calculation"] = calculation
        if not calculation["matches"]:
            state = calculation["state"]
            return dict(study, state=state, message=REASONS["group_" + state]), None, [sealed]
    verdict = team["review"] = panel.review(ctx, sheet, program, test, sealed, calculation=calculation)
    if not verdict["accepted"]:
        state = (
            "unsigned"
            if verdict["verdict"] == panel.INVALID
            else ("wrong" if verdict["verdict"] == "通过" else "returned")
        )
        return dict(study, state=state, message=REASONS["group_" + state]), None, [verdict["receipt"]]
    study = lab.judge(sheet, study, program)
    body = (
        lab.bundle(study, program, ctx.run["id"], review=report(team, ctx.calls))
        if study["state"] == "passed"
        else None
    )
    return study, body, [verdict["receipt"]]


def execute(ctx):
    with group_runtime.edition(ctx.run):
        return _execute(ctx)


def _execute(ctx):
    run = ctx.run
    if run["flow"] == data.PUBLIC:
        sheet = public_tool.validate(run)
        return conclude(ctx, *group_trials.execute(ctx, sheet))
    lead, reviewer = run["lead"], run["reviewer"]
    require(
        run["flow"] == protocol(run["goal"], run["limit"], run["flow"])
        and run["delivery"] == "group_tool"
        and data.teamed(run["goal"])
        and run["subscription"] is False
        and lead != reviewer
        and ctx.seats[lead]["port"] != ctx.seats[reviewer]["port"]
        and ctx.seats[lead]["model"].casefold() != ctx.seats[reviewer]["model"].casefold(),
        BAD,
    )
    sheet = data.read(run["table"], *data.instruction(run["goal"]))
    if run["flow"] in data.TESTED:
        study, body, parents = group_trials.execute(ctx, sheet)
        return conclude(ctx, study, body, parents)
    graph = plan(lead, reviewer)
    if run["flow"] in data.AIDED:
        graph[7]["job"] = "指定独立计算器，核对试算与程序"
    if run["flow"] == data.CONTRAST:
        graph[5]["job"] = "按需返工一次，两份首答均错时核对数值对照"
    root = ctx.emit("group_plan", parents=[], graph=graph, input_hash=digest(run))
    author = panel.propose(ctx, sheet, lead, 1, [root])
    critic = panel.propose(ctx, sheet, reviewer, 2, [root])
    challenge = panel.challenge(ctx, sheet, author, critic)
    team = dict(author=author, critic=critic, challenge=challenge, graph=graph)
    parents = [author["receipt"], critic["receipt"]] + ([challenge["receipt"]] if challenge else [])
    study, body, parents = freeze(ctx, sheet, team, parents)
    study.update(team=team)
    return conclude(ctx, study, body, parents)


def conclude(ctx, study, body, parents):
    run = ctx.run
    seal = digest([run, study, body["hashes"] if body else None])
    reason = None if body else "group_" + study["state"]
    receipt = ctx.emit("group_decision", parents=parents, seal=seal, reason=reason)
    require(not ctx.history, BAD)
    return dict(receipt=receipt, calls=ctx.calls, seal=seal, reason=reason), (body, study)


def historical(s, run):
    from . import group_flow, missions

    if run.get("citation"):
        source_revisions.original(s, run)
    project, seats = document_trace.archived_seats(s, run)
    sheet = data.read(run["table"], *data.instruction(run["goal"]))
    require(run["previous_tool"] == group_flow.fresh(s, project, sheet, before=run["id"]), BAD)
    chosen = missions.choose(project, seats)
    require(chosen and chosen[0]["role"] == run["lead"] and chosen[1]["role"] == run["reviewer"], BAD)
    if run["flow"] == data.PUBLIC:
        public_tool.validate(run)
        require(public_tool.roles(chosen) == run["team_seats"], BAD)
    else:
        require(
            run["flow"] == protocol(run["goal"], run["limit"], run["flow"])
            and run["subscription"] is False
            and lab_flow.roster(chosen[2], chosen[1]) == run["local_seats"],
            BAD,
        )
    events = list(s.get("mission_event", str(run["id"])))
    document_trace.check_links(run, events)
    previous = run["id"]
    for row in events:
        require(previous < row["id"] and row["key"] == str(run["id"]), BAD)
        previous = row["id"]
        if row["action"] in ("request", "response"):
            team = run["team_seats"] if run["flow"] == data.PUBLIC else run["local_seats"]
            seat = next((a for a in team if a["role"] == row["role"]), None)
            require(seat and row["name"] == seat["name"] and row["model"] == seat["model"], BAD)
            if row["action"] == "request" and run["flow"] == data.PUBLIC:
                require(row["provider"] == "codex" and row["max_tokens"] is None, BAD)
    return events


def certify(s, run, meta):
    events = historical(s, run)
    expected, _ = execute(lab_flow.Session(run, events))
    require(meta == expected and events[-1]["id"] == expected["receipt"], BAD)
    return dict(expected, trace=digest(events))


def verify_result(s, run, end):
    require(
        end
        and end["key"] == str(run["id"])
        and type(end["seconds"]) in (int, float)
        and end["seconds"] >= 0,
        BAD,
    )
    events = historical(s, run)
    require(run["id"] < end["id"] and (not events or events[-1]["id"] < end["id"]), BAD)
    if not events or events[-1]["action"] != "group_decision":
        require(
            end["status"] == "blocked"
            and end["artifact"] is None
            and end["reason"]
            and isinstance(end["reason"], str)
            and end["reason"] not in REASONS
            and end["reason"] not in {"group_" + key for key in lab.ISSUES},
            BAD,
        )
        return None, None
    meta, (body, study) = execute(lab_flow.Session(run, events))
    require(events[-1]["id"] == meta["receipt"] and end["reason"] == meta["reason"], BAD)
    if not body:
        require(end["status"] == "blocked" and end["artifact"] is None, BAD)
        return None, study
    artifact = dict(meta, trace=digest(events))
    require(end["status"] == "delivered" and digest(artifact) == digest(end["artifact"]), BAD)
    return dict(artifact, **body), study
