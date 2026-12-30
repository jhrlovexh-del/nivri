"""Resolve a direction against one current project. Inspecting a project cannot authorize work."""

import re

from . import (
    action_intent,
    calculation_changes,
    calculation_lineage,
    coordinator,
    evidence,
    group_challenge,
    group_gap,
    intent_memory,
    selection_owner,
    source_revisions,
)
from .store import digest, integer, require

VERSION = "project-purpose/1"
BATCH = "project_updates"
KIND = "project_direction"
MISSING = "当前项目没有可直接交付的明确目标。请指出要改变的成果或要核对的原件。"
DIRECTION = "先读取当前项目的目标、已有成果和待办。尚未确定具体执行对象。"
STALE = "当前项目目标、证据、待办或决定发生变化，请重新预览。"
PREFIX = r"(?:请|麻烦)?(?:帮我|替我|给我)?"
PROJECT = r"(?:当前|本|这个|该)?项目"
FOLLOW = re.compile(
    PREFIX
    + rf"(?:(?:按|根据|依照|按照){PROJECT}(?:的)?(?:当前|既定|原定|原有)?目标(?:继续)?(?:执行|推进|交付|完成|开工|做下去)|(?:继续|接着)?(?:完成|执行|交付){PROJECT}的?(?:当前|既定|原定|原有)?目标)[。！!]?"
)
UPDATE = re.compile(
    PREFIX
    + rf"(?:(?:根据|依据|按){PROJECT}(?:中|的)?(?:最新|更正后|更新后|修正后)的?(?:依据|证据|原件|数据|资料)[，,]?)?(?:重新核算|重新计算|复算|重算|重新核对|复查)(?:一下)?(?:{PROJECT}(?:中|的)?)?(?:所有|各个|全部)?(?:受(?:更正|更新|原件变化|资料变化|修订)?影响的?|已过期的?)(?:旧的?)?(?:结果|结论|本机计算|本机结果|表格和选型|计算结果|选型和表格)[。！!]?"
)
TOPIC = re.compile(
    r"(?:项目|目标|意图|目的|诉求|初衷|方向|根本需求|实际需求|目前的工作|最终想要|手头的工作|正在做的事)"
)
REFLECT = re.compile(
    r"检查|查一查|核对|看看|看一下|梳理|审视|分析|理清|判断|了解|理解|找出|确定|改善|完善|优化|提升|升级|改进|补齐|补足|推进|在做什么|缺什么|下一步|进度|欠缺|还有哪些|差距|评估|回顾"
)
FORBID = re.compile(
    "另一个项目|其他项目|所有项目|跨项目|全部项目|别的项目|上一个项目|多个项目|前一个项目|其它项目"
)
ORDINARY = {"assess", "learn", "design", "implement", "selfcheck"}


def mode(goal):
    text = re.sub(r"\s+", "", action_intent.visible(goal))
    if challenge := group_challenge.directive(text):
        return challenge
    if UPDATE.fullmatch(text):
        return "update"
    if FOLLOW.fullmatch(text):
        return "deliver"
    if TOPIC.search(text) and REFLECT.search(text):
        return "inspect"
    return ""


def summary(s, p):
    step = coordinator.next_step(s, dict(op="next_step", key=p["key"], expected=p["id"]))
    rows = [r for r in s.get("mission", p["key"]) if r["project_id"] == p["id"]]
    raw = evidence.notes(s, p["key"])
    notes = [
        r["id"]
        for r in raw.values()
        if r["project_id"] == p["id"]
        and r["note_type"] == "evidence"
        and "withdrawn" not in r
        and "superseded_by" not in r
    ]
    view = dict(
        name=p["title"],
        goal=p["goal"],
        version=p["version"],
        project=p["id"],
        stage=step["stage"],
        advice=step["reason"],
        action=step["action"],
        evidence=notes[-8:],
        evidence_count=len(notes),
    )
    if "job" in step:
        view["job"] = step["job"]
    if "records" in step:
        view["conflicts"] = step["records"]
    if rows:
        run = rows[-1]
        end = s.last("mission_end", str(run["id"]))
        view["last"] = dict(
            number=run["id"],
            kind=run.get("delivery", "text"),
            state=end.get("status") if end else "unfinished",
        )
    return view, rows, raw


def pending(s, rows):
    for run in reversed(rows):
        key = str(run["id"])
        end = s.last("mission_end", key)
        if not end or end["status"] == "interrupted":
            return f"任务 #{key} 尚未结清。请先在原任务核对回件，不重复派工。"
        if end["status"] == "blocked":
            from .document_trace import unresolved

            if unresolved(list(s.get("mission_event", key))):
                return f"任务 #{key} 的请求结果未知。请先查原回件。"
    return ""


def affected(s, rows, notes, stamp):
    """Include every affected tip, even those that cannot be computed automatically."""
    output = []
    requests = []
    for run in rows:
        end = s.last("mission_end", str(run["id"]))
        if not end or end["status"] != "delivered":
            continue
        original = run.get("citation") or run.get("option_source")
        refs = run.get("material", {}).get("sources", []) if run.get("delivery") == "brief" else []
        if original:
            refs = [original]
        changed = [
            r
            for r in refs
            if r["id"] not in notes
            or "superseded_by" in notes[r["id"]]
            or "withdrawn" in notes[r["id"]]
        ]
        if not changed:
            continue
        item = dict(
            number=run["id"], goal=run["goal"][:110], source=changed[0]["id"], problem="", changed=None
        )
        if not calculation_lineage.reference(run):
            if run.get("delivery") == "table":
                old = source_revisions.resolution(s, run)
                if old.get("replacement"):
                    continue
            item["problem"] = "需要按原流程重新核对，不能改为自动计算。"
            output.append(item)
            continue
        body = calculation_changes.verified(s, run)
        info = calculation_changes.resolution(s, run, notes)
        if info.get("replacement"):
            continue
        held = s.last("source_defer", str(run["id"]))
        votes = selection_owner.log(s, run, body["seal"]) if run["delivery"] == "selection" else []
        item.update(
            target=info["target"],
            changed=sum(row["changed"] for row in info["changes"]),
            decision=votes[-1]["id"] if votes else None,
        )
        if info["state"] != "superseded":
            item["problem"] = "原件已撤回或新表不兼容。"
        elif held and held["target"] == info["target"] and held["state"] == info["state"]:
            item["problem"] = "本人已暂缓这次更正。"
        elif votes and votes[-1]["choice"] in ("暂缓", "不采纳"):
            item["problem"] = "本人选择暂缓或不采纳，请先核对原决定。"
        else:
            try:
                intent_memory.guard(s, s.by_id("project", run["project_id"]), run["goal"])
            except ValueError:
                item["problem"] = "当前项目的意图记录不允许开工。"
            else:
                requests.append(
                    dict(
                        op=calculation_changes.RECHECK,
                        key=run["key"],
                        expected=run["project_id"],
                        run=run["id"],
                        target=info["target"],
                        proof=info["proof"],
                        stamp=stamp,
                        limit=0,
                    )
                )
        output.append(item)
    return output, requests


def stalled(last):
    if last["state"] == "blocked":
        return f"任务 #{last['number']} 没有交付。请核对它的失败原因和待补资料。"
    return f"已有任务 #{last['number']}。请先核对已有成果，指出还需改变的部分。"


def plan(s, p, cmd, stamp, chosen, maximum, compile_route):
    require(not FORBID.search(cmd["goal"]), "只可检查当前项目。")
    directive = mode(cmd["goal"])
    require(directive, STALE)
    context, runs, notes = summary(s, p)
    context["directive"] = directive

    def stop(reason):
        return dict(ready=False, kind=KIND, context=context, message=reason), None

    if reason := pending(s, runs):
        return stop(reason)
    if context["action"] not in ORDINARY or context.get("job") or context.get("conflicts"):
        return stop(context["advice"])
    try:
        updates, requests = affected(s, runs, notes, stamp)
    except source_revisions.ERRORS:
        return stop("有依赖原件或旧判断无法核验，先检查原任务。")
    context["updates"] = updates
    if updates or directive == "update":
        require(cmd["source_ref"] is None and "keep_writers" not in cmd, STALE)
        if not updates:
            return stop("当前项目没有需要复算的已更正结果。")
        if len(updates) != len(requests):
            return stop("存在不能自动复算的项目，整批未启动。先处理下方的原因。")
        if directive != "update":
            context["suggestion"] = dict(title="预览整批复算", goal="复算本项目所有受影响的结果")
            return stop("原件更正影响了已有成果。请先查看将要复算的内容。")
        payload = dict(op="mission_start", delivery=BATCH, limit=0, requests=requests)
        public = dict(
            ready=True,
            kind=BATCH,
            title=f"更正影响 {len(updates)} 个结果",
            message="按原任务分别重算并保留旧版本。新结果需要重新决定。",
            limit=0,
        )
    elif directive in ("challenge", "team_challenge"):
        require(cmd["source_ref"] is None and "keep_writers" not in cmd, STALE)
        gap = group_gap.inspect(s, p, notes)
        if not gap:
            return stop(group_challenge.STALE)
        context["tool_gap"] = gap

        def compile_task(goal, ref):
            return compile_route(
                s, p, stamp, dict(cmd, goal=goal, source_ref=ref), chosen, maximum, inner=True
            )

        try:
            public, payload = group_challenge.preview(
                s, gap, cmd["goal"], directive == "team_challenge", compile_task
            )
        except ValueError as exc:
            return stop(str(exc))
        if not payload:
            return dict(public, context=context), None
    elif directive == "inspect" and (gap := group_gap.inspect(s, p, notes)):
        context["tool_gap"] = gap
        context["suggestion"] = dict(title="预览候选工具", goal=group_challenge.PROGRAM)
        if chosen:
            context["team_suggestion"] = dict(title="预览本机团队复核", goal=group_challenge.TEAM)
        return stop(group_gap.message(gap))
    elif runs:
        return stop(stalled(context["last"]))
    else:
        goal = p["goal"].strip()
        if (
            not goal
            or "\\n" in goal
            or len(goal) > 1000
            or FOLLOW.fullmatch(goal)
            or UPDATE.fullmatch(goal)
        ):
            return stop(MISSING)
        try:
            public, payload = compile_route(
                s, p, stamp, dict(cmd, goal=goal), chosen, maximum, inner=True
            )
        except ValueError as exc:
            return stop(MISSING + " " + str(exc))
        if directive == "inspect":
            if payload or public.get("choices"):
                context["suggestion"] = dict(title="预览项目目标的分工", goal="按当前项目目标继续交付")
                return stop("已找到本项目目标。预览可以核对交付范围与分工，尚未执行。")
            return stop(DIRECTION)
        if not payload:
            return dict(public, context=context), None
    public["context"] = context
    public["proof"] = digest(
        [VERSION, p["id"], cmd["goal"], cmd["limit"], cmd["source_ref"], public, payload]
    )
    return public, payload


def apply(s, p, cmd, base):
    """Use the same transaction and existing recheck path. No new worker jobs or approvals."""
    integer(cmd["limit"], 0, 0)
    require(cmd["delivery"] == BATCH and cmd["requests"], STALE)
    links = []
    for req in cmd["requests"]:
        require(
            req["op"] == calculation_changes.RECHECK
            and req["expected"] == p["id"]
            and req["key"] == p["key"],
            STALE,
        )
        number = calculation_changes.apply(s, p, req, base)["run"]
        links.append(dict(prior=req["run"], number=number, source=req["target"]))
    s.put("project_updates", p["key"], project_id=p["id"], links=links, proof=digest([p["id"], links]))
    return dict(run=links[-1]["number"], updates=links)


def receipt(s, p, selected):
    """Only render a validated relationship, never stale results or unrelated identifiers."""
    if not selected or not selected.get("prior_calculation") or selected["project_id"] != p["id"]:
        return []
    try:
        for row in reversed(list(s.get("project_updates", p["key"]))):
            if row["project_id"] != p["id"]:
                continue
            links = row["links"]
            if not any(r["number"] == selected["id"] for r in links):
                continue
            require(
                digest([p["id"], links]) == row["proof"]
                and len({r["number"] for r in links}) == len(links),
                STALE,
            )
            shown = []
            for item in links:
                r = s.by_id("mission", item["number"])
                require(
                    r
                    and r["key"] == p["key"]
                    and r["project_id"] == p["id"]
                    and r["id"] < row["id"]
                    and r["prior_calculation"]["id"] == item["prior"]
                    and calculation_lineage.reference(r)["id"] == item["source"],
                    STALE,
                )
                calculation_changes.verified(s, r)
                shown.append(dict(item, title=r["goal"][:88]))
            return shown
    except source_revisions.ERRORS:
        return []
    return []
