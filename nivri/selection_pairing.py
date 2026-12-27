"""Observe the same frozen selection without adding a request or changing the decision."""

import math

from . import selection_data as data
from . import selection_panel as panel
from .mission_flow import Halt
from .store import digest, require

VERSION = "selection-pair/1"
BAD = "选型对照的原件、成员或约定有变化。"


def contract(task, table, citation, members, limit):
    """Committed with the run. The reference is never shown in the member prompts."""
    reference = data.certified(task)
    return dict(
        version=VERSION,
        material=digest([task.goal, table, citation]),
        reference=digest(reference),
        roles=[m["role"] for m in members],
        crew=digest(members),
        limit=limit,
        routes=["original_table", "lead_initial", "lead_final"],
        test="same_choice_and_source",
        alternative="early_exclusion_and_answered_questions",
    )


def capture(reply):
    return {key: reply.get(key) for key in ("request", "seconds", "prompt_tokens", "completion_tokens")}


def _sum(rows, key, seconds=False):
    values = [r.get(key) for r in rows]
    types = (int, float) if seconds else (int,)
    if not all(type(x) in types and 0 <= x <= 10**10 and math.isfinite(x) for x in values):
        return None
    return round(sum(values), 3)


def effort(events, limit):
    issued = [r for r in events if r["action"] == "request"]
    replies = [r for r in events if r["action"] == "response"]
    by_id = {r["id"]: r for r in issued}
    answered = set()
    for row in replies:
        request = by_id.get(row.get("request"))
        require(request and request["id"] < row["id"] and request["id"] not in answered, BAD)
        require(all(row[k] == request[k] for k in ("role", "stage", "model", "part")), BAD)
        answered.add(request["id"])
    require(len(issued) <= limit and len(by_id) == len(issued), BAD)
    absent = sorted(by_id.keys() - answered)
    seconds = _sum(replies, "seconds", seconds=True)
    return dict(
        requests=len(issued),
        limit=limit,
        replies=len(replies),
        missing=absent,
        reworks=sum(r["stage"] == panel.REWORK for r in issued),
        reply_ms=None if seconds is None else round(1000 * seconds),
        prompt_tokens=None if absent else _sum(replies, "prompt_tokens"),
        completion_tokens=None if absent else _sum(replies, "completion_tokens"),
        human_seconds=None,
        money=None,
    )


def _answer(task, baseline, row):
    value = row["answer"]
    cell = value.get("cell")
    pick = value.get("pick")
    fact = task.facts.get(cell)
    correct = pick == baseline["decision"]
    raw = bool(fact and fact["raw"] == value.get("value"))
    relevant = False
    contradicts = False
    if fact and correct and raw:
        option, field = fact["option"], fact["name"]
        disqualifies = cell in baseline["why"].get(option, [])
        winner = option in baseline["shortlist"] and fact["value"] is not None
        if pick == "待补证":
            relevant = field in baseline["issues"].get(option, [])
        elif pick == "并列":
            relevant = winner and field == task.rank
        else:
            relevant = disqualifies or winner and (field == task.rank or field in task.limits)
        contradicts = bool(disqualifies and option == task.preference and pick != option)
    return dict(
        role=row["role"],
        receipt=row["id"],
        pick=pick,
        cell=cell,
        correct=correct,
        quoted=raw,
        supported=relevant,
        contradicts=contradicts,
    )


def evaluate(task, lead, critic, first, questions, responses, revision, review):
    """No official decision, computed scores, or comments enter this second reading."""
    top, missing = data.independently(task)
    baseline = data.judge(task)
    require(top == baseline["shortlist"] and missing == baseline["issues"], BAD)
    require([r["role"] for r in first] == [lead, critic] and review["role"] == critic, BAD)
    initial = [_answer(task, baseline, r) for r in first]
    early = [r["receipt"] for r in initial if r["contradicts"]]
    candidate = revision or next((r for r in responses if r["role"] == lead), first[0])
    require(candidate["role"] == lead, BAD)
    final = _answer(task, baseline, candidate)
    reader = _answer(task, baseline, review)
    accepted = review["answer"].get("verdict") == "通过"
    unresolved = []
    for q in questions:
        other = next((r for r in responses if r["challenge"] == q["id"]), None)
        fact = task.facts.get(q["answer"].get("cell"))
        if (
            not fact
            or not other
            or other["role"] == q["role"]
            or other["answer"].get("askedValue") != fact["raw"]
        ):
            unresolved.append(q["id"])
    reasons = []
    if not final["supported"]:
        reasons.append("主笔末稿的建议或引文未通过原表核对")
    if not reader["supported"]:
        reasons.append("复核人自己的选择或引文未通过原表核对")
    if not accepted:
        reasons.append("复核人没有明确通过")
    if unresolved:
        reasons.append("尚有追问未按指定原值回应")
    if task.preference in baseline["why"] and not early:
        reasons.append("初选违反硬条件，首答无人主动给出准确反证")
    return dict(
        initial=initial,
        final=final,
        reviewer=reader,
        early=early,
        review_verdict=review["answer"].get("verdict"),
        misapproval=bool(accepted and not final["supported"]),
        open_questions=unresolved,
        strict=not reasons,
        reasons=reasons,
    )


def _raw(row):
    if row is None:
        return None
    return {k: row[k] for k in ("id", "role", "answer", "challenge") if k in row}


def _finding(shadow):
    before, after = shadow["initial"][0]["supported"], shadow["final"]["supported"]
    if shadow["misapproval"]:
        if shadow["reviewer"]["supported"]:
            return "复核人自己答对，却通过了依据不合格的末稿。"
        return "复核人通过了依据不合格的末稿。"
    if not before and after:
        return "主笔首答未通过原表核对，末稿已纠正。"
    if before and not after:
        return "主笔首答有据，末稿反而未通过。"
    if before:
        return "主笔首答和末稿均符合原表。"
    return "主笔首答和末稿都未通过原表核对。"


def report(run, events, artifact, status):
    if run.get("flow") != data.VERSION:
        return None
    try:
        costs = effort(events, run["limit"])
        entry = dict(run=run["id"], version=VERSION, status=status, effort=costs)
        if not artifact or status != "delivered":
            # Do not reveal any original answers from an incomplete pair.
            return entry
        task = data.prepare(run["goal"], run["table"])
        team = artifact["team"]
        reference = data.certified(task)
        require(reference == artifact["computed"] and not costs["missing"], BAD)
        registration = run.get("pairing")
        entry.update(
            commitment=digest(registration) if registration else None,
            contract=registration,
            original=artifact["seal"],
            material=digest([task.goal, run["table"], run["option_source"]]),
            zero=dict(decision=reference["decision"], calls=0),
        )
        if team["first"]:
            alternative = evaluate(
                task,
                run["lead"],
                run["reviewer"],
                [_raw(row) for row in team["first"]],
                [_raw(row) for row in team["questions"]],
                [_raw(row) for row in team["responses"]],
                _raw(team["revision"]),
                _raw(team["review"]),
            )
            entry.update(
                comparison=alternative,
                official=team["approved"],
                changed=team["approved"] != alternative["strict"],
                finding=_finding(alternative),
            )
            if study := team.get("crosscheck"):
                entry["crosscheck"] = study
            if trial := team.get("trial"):
                entry["trial"] = trial
            if sheet := team.get("constraints"):
                entry["assistance"] = dict(
                    receipt=team["constraint_receipt"],
                    proof=sheet["proof"],
                    before=sheet["proposal"],
                    excluded=sheet["rejected"],
                    replies=[team["revision"]["id"], team["review"]["id"]],
                    unassisted=[row["id"] for row in team["first"]],
                )
        else:
            require(reference["decision"] == "均不满足" and costs["requests"] == 0, BAD)
            entry["finding"] = "原表已排除所有选项，未派出成员。"
        return dict(entry, proof=digest(entry))
    except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, AttributeError, Halt):
        return dict(run=run["id"], status="unverified", version=VERSION)
