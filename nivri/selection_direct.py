"""Zero-call decision route. The program may counter a belief. This is never a member vote."""

import time
from dataclasses import replace

from . import selection_data as data
from . import selection_plan as plans
from .store import digest, fields, integer, require

VERSION = "selection-calculation/1"
ERROR = "本地核算与已存记录不一致，已停止引用。"


def turning_points(task, actual):
    """Change one measured quantity at a closed bound. Never mutate, impute or relabel the source."""
    if actual["decision"] in data.OUTCOMES:
        return []
    examples = []
    for option, failures in actual["why"].items():
        if len(failures) != 1:
            continue
        key = failures[0]
        cell = task.facts[key]
        field = cell["name"]
        op, limit, spelling = task.limits[field]
        if op not in ("<=", ">=", "=") or len(data.by_cell(task, option, field)) != 1:
            continue
        facts = dict(task.facts)
        # Canonical units agree even when the display says e.g. 1.5 s and the table says ms.
        # Only compare numbers in the alternate view. All text quotes remain on the original.
        facts[key] = dict(cell, value=limit)
        alt = data.certified(replace(task, facts=facts))
        if alt["issues"] or option not in alt["shortlist"]:
            continue
        effect = "将并列" if len(alt["shortlist"]) > 1 else "将成为首选"
        examples.append(
            dict(
                cell=key,
                option=option,
                source=cell["source"],
                field=field,
                observed=cell["raw"] + cell["unit"],
                assume=spelling,
                alternative=alt["shortlist"],
                summary=f"{key} {option} 的{field}原表值为 {cell['raw']}{cell['unit']}。若仅这一项改为 {spelling}，{option}{effect}。",
            )
        )
    return examples


def structure(task):
    graph = [dict(key="read", after=[], roles=[], task="识别原始记录、量名和单位")]
    gates = []
    for n, (field, (op, _, spelling)) in enumerate(task.limits.items(), 1):
        gates.append(f"gate{n}")
        graph.append(
            dict(key=gates[-1], after=["read"], roles=[], task=f"核对 {field} {op} {spelling}")
        )
    return [
        *graph,
        dict(key="rank", after=["read", *gates], roles=[], task="比较" + task.rank + "，保留并列"),
        dict(key="contrast", after=["read"], roles=[], task="不使用排序结果，逐对复算候选及缺件"),
        dict(
            key="sensitivity",
            after=["rank", "contrast"],
            roles=[],
            task="只改变一处边界值，查找可能导致改判的复测项",
        ),
        dict(key="deliver", after=["sensitivity"], roles=[], task="核对原判、排除依据和补证范围后交付"),
    ]


def decision(task, truth):
    if task.preference and task.preference in truth["why"]:
        return dict(
            option=task.preference,
            cells=truth["why"][task.preference],
            message=f"初选{task.preference}不满足硬条件，核对 "
            + "、".join(truth["why"][task.preference])
            + "。",
        )
    return None


def derive(run, render):
    require(
        run["flow"] == VERSION
        and run["delivery"] == "selection"
        and not run["roster"]
        and run["local_seats"] == []
        and run["lead"] is None
        and run["reviewer"] is None
        and run["subscription"] is False
        and integer(run["limit"], 0, 0) == 0,
        ERROR,
    )
    task = data.prepare(run["goal"], run["table"])
    graph = structure(task)
    truth = data.certified(task)
    team = dict(
        first=[],
        questions=[],
        responses=[],
        revision=None,
        review=None,
        approved=False,
        early=[],
        unanswered=0,
        reason="calculation",
        calls=0,
    )
    counter = decision(task, truth)
    examples = turning_points(task, truth)
    text = render(run, task, truth, team)
    if counter:
        text += "\n## 核对初选\n\n" + counter["message"] + "\n"
    if examples:
        text += "\n## 值得复测的边界\n\n以下只是假设，原表和本轮结论保持不变。\n\n"
        text += "\n".join("- " + row["summary"] for row in examples) + "\n"
    body = dict(graph=graph, computed=truth, team=team, text=text, counter=counter, examples=examples)
    seal = digest([run, body])
    return body, seal


def receipt(run, body, seal):
    return dict(
        action="selection_calculation",
        source=digest(run),
        plan=digest(body["graph"]),
        outcome=digest(body["computed"]),
        seal=seal,
        parents=[],
    )


def start(s, p, cmd, render):
    fields(cmd, "goal")
    integer(cmd["limit"], 0, 0)
    started = time.perf_counter()
    goal = cmd["goal"].strip()
    _, table, citation = plans.resolve(s, p, goal, cmd["table"], cmd["option_ref"])
    entry = s.put(
        "mission",
        p["key"],
        project_id=p["id"],
        goal=goal,
        table=table,
        option_source=citation,
        limit=0,
        lead=None,
        reviewer=None,
        local_seats=[],
        roster=[],
        stamp=cmd["stamp"],
        subscription=False,
        delivery="selection",
        flow=VERSION,
    )
    run = s.by_id("mission", entry["id"])
    key = str(run["id"])
    body, seal = derive(run, render)
    ledger = s.put("mission_event", key, **receipt(run, body, seal))
    elapsed = round(time.perf_counter() - started, 6)
    artifact = dict(
        seal=seal, receipt=ledger["id"], calls=0, proof=digest([seal, ledger["id"], elapsed])
    )
    s.put("mission_end", key, status="delivered", reason=None, seconds=elapsed, artifact=artifact)
    # Same SQLite transaction for the whole deterministic calculation and its audit.
    verified(s, run, s.last("mission_end", key), render)
    return dict(run=run["id"])


def verified(s, run, end, render):
    body, seal = derive(run, render)
    events = list(s.get("mission_event", str(run["id"])))
    require(len(events) == 1 and end["status"] == "delivered" and end["reason"] is None, ERROR)
    event = events[0]
    require(run["id"] < event["id"] < end["id"] and event["at"] == run["at"] == end["at"], ERROR)
    raw = {k: v for k, v in event.items() if k not in ("id", "at", "key")}
    require(digest(raw) == digest(receipt(run, body, seal)), ERROR)
    elapsed = end["seconds"]
    require(type(elapsed) in (float, int) and 0 <= elapsed, ERROR)
    artifact = dict(seal=seal, receipt=event["id"], calls=0, proof=digest([seal, event["id"], elapsed]))
    require(digest(end["artifact"]) == digest(artifact), ERROR)
    return dict(artifact, **body)
