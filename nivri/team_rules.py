"""Project-local handoff checks. Learn before delivery, predict before review.

Only the in-process relation grammar can run. The persisted display string is
never parsed or executed. Neither a prediction nor a match is an approval.
"""

import re
import unicodedata
from dataclasses import dataclass

from . import attempts, handoff, induction, output, profiles, scrutiny
from .store import digest, integer, require

LIMIT = 64
PREDICTIONS = ("consistent", "challenge")


def _local(job):
    return (
        job.get("mode") in (None, "adapter")
        and job.get("json_fields")
        and not job.get("parent")
        and not job.get("memory_ids")
        and not any(k in job for k in ("method", "lesson", "wire_sha256", "transfer_method"))
    )


def _family(message):
    # A different number, casing or punctuation is not a new validation task.
    return attempts.family(re.sub(r"\d+", "0", unicodedata.normalize("NFKC", message)))


def _same_fields(job, spec):
    # JSON object order has no bearing on a recorded counterexample.
    return bool(job.get("json_fields")) and output._schema(job["json_fields"]) == output._schema(spec)


@dataclass
class Example:
    author: dict
    review: int
    decision: int
    positive: bool
    family: str
    value: dict


def _example(s, p, check, spec, cache):
    if not check or not check["parent"] or check.get("mode") not in (None, "adapter"):
        return None
    author = s.by_id("handoff", check["parent"])
    if (
        not author
        or not _local(author)
        or not _same_fields(author, spec)
        or author["project"] != p["key"]
        or check["project_id"] != author["project_id"]
        or check["note"] != author["note"]
        or check["role"] in (author["role"], p["owner"], *p["contributors"])
        or not profiles.same_scope(s, p, author["project_id"])
        or check.get("lesson")
        or check.get("review_budget")
    ):
        return None
    reply = s.last("handoff_reply", str(author["id"]))
    verdict = s.last("handoff_reply", str(check["id"]))
    if not (
        reply
        and verdict
        and verdict.get("counterexample", "").strip()
        and author["id"] < reply["id"] < check["id"] < verdict["id"]
    ):
        return None
    row = handoff._state(s, check, cache, read_closed_review=True)
    positive = row["status"] == "accepted" and verdict["result"] == "pass"
    if not positive and not (row["status"] == "fail" and verdict["result"] == "fail"):
        return None
    if row["budget_check"] or not row["format_check"] or not row["format_check"]["fields"]:
        return None
    decision = row["accepted"] if positive else verdict["id"]
    if positive and decision <= verdict["id"]:
        return None
    note = s.by_id("note", author["note"])
    return Example(
        author, check["id"], decision, positive, _family(note["message"]), output._parse(reply["text"])
    )


def _fit(spec, cases, value=None):
    return induction.propose(
        output._schema(spec),
        [c.value for c in cases if c.positive],
        [c.value for c in cases if not c.positive],
        value,
    )


def _basis(s, p, spec, frozen, cache):
    cases = [_example(s, p, s.by_id("handoff", i), spec, cache) for i in frozen["basis"]]
    if not cases or any(not c or c.decision >= frozen["id"] for c in cases):
        return None
    return cases


def _prior(s, p, spec):
    for job in s.get("handoff"):
        rule = job.get("team_rule")
        if (
            rule
            and rule.get("program")
            and job["project"] == p["key"]
            and _same_fields(job, spec)
            and profiles.same_scope(s, p, job["project_id"])
        ):
            return dict(rule, id=job["id"])
    return None


def _trials(s, p, spec, scope, seen, cache):
    """No refitting on holdouts. Even a repeated or assisted contradiction vetoes transfer."""
    families = {c.family for c in seen}
    values = {digest(c.value) for c in seen}
    witnesses = {}
    for event in s.get("rule_outcome"):
        if event["scope"] != scope:
            continue
        if not event["agrees"]:
            return dict(status="stopped", blocker=event["review"]), families
        case = _example(s, p, s.by_id("handoff", event["review"]), spec, cache)
        probe = s.last("rule_probe", event["key"])
        reply = s.last("handoff_reply", event["key"])
        if (
            not case
            or case.decision != event["decision"]
            or str(case.author["id"]) != event["key"]
            or case.author.get("team_rule", {}).get("scope") != scope
            or not probe
            or probe["id"] != event["probe"]
            or not reply
            or probe["receipt"] != reply["id"]
            or not case.author["id"]
            < reply["id"]
            < probe["id"]
            < case.review
            < case.decision
            < event["id"]
            or probe["program"] != case.author["team_rule"]["program"]
            or probe["status"] != ("consistent" if case.positive else "challenge")
        ):
            return dict(status="stale", blocker=event["review"]), families
        key = digest(case.value)
        novel = case.family not in families and key not in values
        families.add(case.family)
        values.add(key)
        if novel and not event["assisted"]:
            witnesses.setdefault(case.positive, case.review)
    return dict(
        status="available" if len(witnesses) == 2 else "shadow", witnesses=list(witnesses.values())
    ), families


def _examples(s, p, spec, cache):
    for row in s.get("handoff"):
        if row["project"] == p["key"] and row["parent"]:
            case = _example(s, p, row, spec, cache)
            if case:
                yield case


def plan(s, p, spec, message):
    cache = {"past_receipts": True}
    frozen = _prior(s, p, spec)
    unchecked = []
    if frozen:
        cases = _basis(s, p, spec, frozen, cache)
        if not cases:
            return dict(status="stale")
        # A concurrent assignment may have started before the first freeze.
        # Its verdict can veto a rule, but can never qualify as a prediction.
        for case in _examples(s, p, spec, cache):
            if case.review not in frozen["basis"] and not s.last(
                "rule_outcome", str(case.author["id"])
            ):
                unchecked.append(case)
                if len(unchecked) > LIMIT:
                    return dict(status="scope_limit")
    else:
        cases = []
        families = set()
        values = set()
        for case in _examples(s, p, spec, cache):
            key = digest(case.value)
            if case.family in families or key in values:
                if any(c.value == case.value and c.positive != case.positive for c in cases):
                    return dict(status="conflict")
                unchecked.append(case)
                if len(unchecked) > LIMIT:
                    return dict(status="scope_limit")
                continue
            families.add(case.family)
            values.add(key)
            cases.append(case)
            if len(cases) > LIMIT:
                return dict(status="scope_limit")
    result = _fit(spec, cases)
    if frozen and (
        result.get("program_id") != frozen["program"] or result.get("check") != frozen["check"]
    ):
        return dict(status="stale")
    if result["status"] != "candidate":
        return dict(status=result["status"])
    program = result["program_id"]
    scope = (
        frozen["scope"]
        if frozen
        else digest([scrutiny.scope(s, p["key"]), spec, program, [c.review for c in cases]])
    )
    trial, families = _trials(s, p, spec, scope, cases + unchecked, cache)
    if trial["status"] in ("stale", "stopped"):
        return trial
    for other in unchecked:
        decision = _fit(spec, cases, other.value)["status"]
        if decision in PREDICTIONS and (decision == "consistent") != other.positive:
            return dict(status="stopped", blocker=other.review)
    switch = s.last("rule_switch", scope)
    if switch and switch["paused"]:
        trial["status"] = "paused"
    elif _family(message) in families:
        trial["status"] = "repeat"
    return dict(
        trial,
        program=program,
        check=result["check"],
        scope=scope,
        switch=switch["id"] if switch else 0,
        basis=[c.review for c in cases],
        authors=sorted({c.author["role"] for c in cases}),
    )


def prepare(s, p, item, job, cmd):
    use = "use_team_rule" in cmd
    if _local(job):
        rule = plan(s, p, job["json_fields"], item["message"])
        if rule["status"] != "insufficient":
            job["team_rule"] = rule
    if use:
        require(
            cmd["use_team_rule"] is True and job.get("team_rule", {}).get("status") == "available",
            "本次没有可借用的团队自查方法，请重新预览",
        )
        job["team_rule"]["status"] = "applied"


def deliverable(s, job):
    """A pause, changed grant, invalid receipt or intervening counterexample cancels the offer."""
    saved = job["team_rule"]
    note = s.by_id("note", job["note"])
    offer = plan(s, s.last("project", job["project"]), job["json_fields"], note["message"])
    return offer == dict(saved, status="available")


def evaluate(s, job, reply):
    """Use the originally selected cases, never the latest labels or the target."""
    rule = job["team_rule"]
    if reply["result"] != "done":
        return dict(status="failed")
    if output.check(job, reply):
        return dict(status="format_error")
    p = s.last("project", job["project"])
    cases = _basis(s, p, job["json_fields"], dict(rule, id=job["id"]), {"past_receipts": True})
    if not cases:
        return dict(status="stale")
    result = _fit(job["json_fields"], cases, output._parse(reply["text"]))
    if result["status"] == "unsupported":
        return result
    if result.get("program_id") != rule["program"]:
        return dict(status="stale")
    return result


def observe(s, job, receipt, reply):
    rule = job.get("team_rule")
    if not rule or rule["status"] not in ("applied", "available", "shadow", "repeat"):
        return
    switch = s.last("rule_switch", rule["scope"])
    if any(not ev["agrees"] and ev["scope"] == rule["scope"] for ev in s.get("rule_outcome")):
        result = dict(status="stopped")
    elif (switch["id"] if switch else 0) != rule["switch"]:
        result = dict(status="paused")
    else:
        result = evaluate(s, job, reply)
    s.put(
        "rule_probe",
        str(job["id"]),
        receipt=receipt,
        program=rule["program"],
        status=result["status"],
        failed_rules=result.get("failed_rules", []),
    )


def advice(s, job):
    """The owner's on-demand check cannot re-fit the frozen program on newer answers."""
    rule = job["team_rule"]
    if rule["status"] == "stopped":
        return dict(status="unexplained", blocker=rule["blocker"])
    if not rule.get("program") or rule["status"] == "paused":
        return dict(status=rule["status"])
    switch = s.last("rule_switch", rule["scope"])
    if switch and switch["paused"]:
        return dict(status="paused")
    # A subsequent rejection ends future use. It cannot rewrite what the
    # program predicted for this particular receipt before its review.
    probe = job.get("rule_probe")
    if not probe or probe["status"] not in PREDICTIONS:
        return dict(status=probe["status"] if probe else "unavailable")
    result = evaluate(s, job, job["reply"])
    if result["status"] not in PREDICTIONS:
        return result
    basis = {"accepted": [], "rejected": []}
    for i in rule["basis"]:
        basis["accepted" if s.last("handoff_accept", str(i)) else "rejected"].append(i)
    return dict(
        result, basis=basis, maturity="candidate", scope="project_version", independent_proof=False
    )


def judged(s, review, decision, positive):
    """Record agreement only after a real review event, with owner acceptance for a pass."""
    key = str(review["parent"])
    probe = s.last("rule_probe", key)
    if (
        not probe
        or probe["status"] not in PREDICTIONS
        or s.last("rule_outcome", key)
        or review.get("lesson")
    ):
        return
    author = s.by_id("handoff", review["parent"])
    rule = author["team_rule"]
    if (
        probe["program"] != rule["program"]
        or not probe["receipt"] < probe["id"] < review["id"] < decision
        or probe["receipt"] != s.last("handoff_reply", key)["id"]
    ):
        return
    s.put(
        "rule_outcome",
        key,
        review=review["id"],
        decision=decision,
        scope=rule["scope"],
        probe=probe["id"],
        agrees=(probe["status"] == "consistent") == positive,
        assisted=rule["status"] == "applied",
    )


def switch(s, cmd):
    require(
        set(cmd) == {"op", "job", "previous", "paused"} and type(cmd["paused"]) is bool,
        "请核对团队自查方法",
    )
    job = s.by_id("handoff", integer(cmd["job"], 1))
    rule = job and job.get("team_rule")
    require(
        rule
        and rule.get("program")
        and profiles.same_scope(s, s.last("project", job["project"]), job["project_id"]),
        "方法所属项目已变化",
    )
    prior = s.last("rule_switch", rule["scope"])
    require(
        integer(cmd["previous"], 0) == (prior["id"] if prior else 0)
        and cmd["paused"] != bool(prior and prior["paused"]),
        "开关已变化，请刷新",
    )
    return s.put("rule_switch", rule["scope"], paused=cmd["paused"], source=job["id"])
