"""Autonomous selection. Replay all calls and report the program and human decisions separately."""

from . import lab_flow
from . import selection_data as data
from . import selection_direct as direct
from . import selection_learning as learning
from . import selection_memory as memory
from . import selection_panel as panel
from . import selection_plan as plans
from . import selection_recall as recall
from . import selection_remedies as remedies
from . import selection_witnesses as witnesses
from .store import digest, require

LABELS = {
    "calculation": "按约束排序和逐对复算一致。只做了本机核算，没有请成员表态。",
    "aligned": "主答和独立复核均有可核对的依据。",
    "different": "成员仍有分歧，不能视为共同批准。",
    "pending": "仍有问题没有得到足够的回应，保留分歧。",
    "veto": "复核给出通过，但提议或所引证据未过核算，已拦下批准。",
    "infeasible": "硬条件已排除全部候选，只做本机核算，未调用成员。",
}
BAD = "目标、分工、原件、引文或答复与封存结果不符。"


def source_line(task, option):
    rows = [(k, r) for k, r in task.facts.items() if r["option"] == option and r["name"] == task.rank]
    return "、".join(panel.quote(task, k) for k, _ in rows)


def basis(task, truth):
    lines = []
    choice = truth["decision"]
    if choice == "待补证":
        lines.append("暂缓推荐。以下缺值或冲突可能改变首选或并列。")
        for name, fields in truth["issues"].items():
            for field in fields:
                refs = "、".join(panel.quote(task, k) for k in data.by_cell(task, name, field))
                lines.append(f"- 请补证 {name} 的{field}。{refs}。")
    elif choice == "并列":
        lines.append("同等条件并列，未替你打破平局。")
    elif choice == "均不满足":
        lines.append("没有候选满足全部硬条件。")
    else:
        lines.append(f"建议选择 {choice}。")
    if truth["shortlist"]:
        lines.append("当前资料完整的首选")
        lines.extend("- " + source_line(task, n) for n in truth["shortlist"])
    if truth["reserve"]:
        lines.append("其他已满足硬条件的候选")
        lines.extend("- " + source_line(task, n) for n in truth["reserve"])
    for name, keys in truth["why"].items():
        reasons = []
        for key in keys:
            field = task.facts[key]["name"]
            op, _, term = task.limits[field]
            reasons.append(f"{panel.quote(task, key)}，不符合 {field} {op} {term}")
        lines.append("- 排除 " + name + "。" + "。".join(reasons) + "。")
    for name in task.options:
        if name in truth["uncertain"] and name not in truth["issues"]:
            lines.append(f"- {name} 有缺项或冲突，但已知排序值不足以改变本轮首选。")
    return lines


def report(run, task, truth, team):
    lines = ["# 选型意见", task.goal, "## 依据原表独立核算", *basis(task, truth)]
    lines.extend(["## 成员记录", LABELS[team["reason"]]])
    if "ruling" in run and team["review"]:
        from .selection_ruling import NOTICE

        lines.append(NOTICE)
    if sheet := team.get("constraints"):
        from . import selection_constraints

        lines.extend(
            [
                f"### 程序筛查 #{team['constraint_receipt']} · 返工前 #{sheet['proposal']} 选择 {sheet['pick']}",
                selection_constraints.NOTICE,
                *selection_constraints.lines(sheet),
                "### 成员原答与复核",
            ]
        )
    if check := team.get("crosscheck"):
        legacy = run["crosscheck"]["version"] == memory.LEGACY
        lines.extend([f"### 共同错误复查 #{check['receipt']}", *memory.lines(check, legacy=legacy)])
    if trial := team.get("trial"):
        lines.extend([f"### 复核前的原件对照 #{trial['receipt']}", *remedies.lines(trial)])
    if team.get("witnesses"):
        lines.extend(
            [f"### 原件查表 #{team['lookup']}", witnesses.NOTICE, *witnesses.lines(team["witnesses"])]
        )
    records = team["first"] + team["responses"] + [r for r in (team["revision"], team["review"]) if r]
    for record in sorted([*records, *team["questions"]], key=lambda r: r["id"]):
        if "target" in record:
            lines.append(
                f"- #{record['id']} 席位 {record['role']} 询问 #{record['about']}。"
                + (record["text"] or "提问不合规。")
            )
            continue
        answer = record["answer"]
        line = f"- #{record['id']} 席位 {record['role']} · {record['stage']}。"
        if "reviewed" in record:
            line += f"复核末稿 #{record['reviewed']}。"
        if answer:
            if answer.get("dissent"):
                line += "保留对排除依据的异议。"
            line += f"选择 {answer['pick']}，引用 {answer['cell']}，填写 {answer['value']}。"
            if "verdict" in answer:
                line += "复核意见为" + answer["verdict"] + "。"
            if "challenge" in record:
                line += f"回应 #{record['challenge']}，" + (
                    "原值正确。" if record["addressed"] else "未准确回答指定单元格。"
                )
            if record["early"]:
                line += "首轮主动给出足以否决初选的原始依据。"
        if record.get("gap"):
            line += record["gap"] + "。"
        lines.append(line + (record["problem"] or "结论与引用匹配。"))
    lines.append(
        f"共有 {truth['sources']} 个不同来源标记，不能由标签数推断来源互相独立。本机请求 {team['calls']} 次。本人尚未作决定。"
    )
    lines.extend(["## 原始资料", task.material, "原始数据和意见仅用于本项目，资料修订后需重新核对。"])
    return "\n\n".join(lines) + "\n"


def execute(ctx):
    run = ctx.run
    task, graph = plans.verify(run)
    truth = data.certified(task)
    root = ctx.emit("selection_plan", graph=graph, input_hash=digest(run), parents=[])
    team, end = panel.discuss(ctx, task, truth, root)
    text = report(run, task, truth, team)
    evidence = dict(graph=graph, computed=truth, team=team, text=text)
    seal = digest([run, evidence])
    confirmation = ctx.emit("selection_delivery", parents=[end], seal=seal)
    require(not ctx.history, BAD)
    return dict(seal=seal, receipt=confirmation, calls=ctx.calls), evidence


def verified(s, run, end):
    recall.validate(s, run)
    return replay_sealed(s, run, end)


def replay_sealed(s, run, end):
    """Reconstruct this run only. The caller verifies any preceding learning evidence."""
    if run["flow"] == direct.VERSION:
        return direct.verified(s, run, end, report)
    events = list(s.get("mission_event", str(run["id"])))
    require(
        end["status"] == "delivered"
        and events
        and run["id"] < events[0]["id"]
        and events[-1]["id"] < end["id"]
        and end["seconds"] >= 0,
        BAD,
    )
    artifact, body = execute(lab_flow.Session(run, events))
    require(end["artifact"] == artifact, BAD)
    return dict(artifact, **body)


def explain(run, artifact, s=None):
    """Display only after verifying the sealed artifact. No parsing of rendered Markdown."""
    from . import selection_constraints
    from .selection_ruling import NOTICE

    task = data.prepare(run["goal"], run["table"])
    remedy, assisted = remedies.withdrawal(s, run, artifact) if s is not None else (None, {})
    if assisted and not recall.live(s, run):
        assisted = {}
    return dict(
        trial=remedies.lines(artifact["team"]["trial"]) if artifact["team"].get("trial") else None,
        remedy=remedies.present(remedy),
        constraints=selection_constraints.view(task, artifact),
        lookup=witnesses.view(task, run, artifact["team"]),
        crosscheck=learning.lines(run, task, artifact, assisted),
        ruling=NOTICE if "ruling" in run and artifact["team"]["review"] else None,
        evidence=run["option_source"],
        original=task.material,
        basis=basis(task, artifact["computed"]),
        message=LABELS[artifact["team"]["reason"]],
    )
