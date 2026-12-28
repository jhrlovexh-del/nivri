"""A2. Count fresh first-answer opportunities after a verified constraint reminder."""

import re
from collections import Counter

from . import objection_review, selection_plan
from . import selection_data as data
from . import selection_memory as memory
from . import selection_panel as panel
from . import selection_recall as recall
from . import selection_trace as trace
from .store import digest, integer, require

BAD = "原题、同因错误或提示送达记录不完整。不能比较后续独答。"


def _cause(task, witness):
    field = witness["field"]
    return dict(
        field=field,
        unit=data.scale(task.units[field])[0],
        required=witness["required"],
        relation=witness["relation"],
        reason="selected_violator",
    )


def _read(s, run):
    end = s.last("mission_end", str(run["id"]))
    return trace.read(s, run["id"], end["artifact"]["seal"])


def _members(s, lesson):
    team = lesson.artifact["team"]
    check = team["crosscheck"]
    require(check["phase"] == memory.REMIND and check["given"], BAD)
    original = _read(s, s.by_id("mission", check["origin"]))
    first = original.artifact["team"]["first"]
    old = memory.shared(original.task, original.artifact["computed"], first)
    cause = _cause(lesson.task, check["evidence"])
    require(
        old
        and _cause(original.task, old) == cause
        and check["learned_from"] == [r["id"] for r in first]
        and original.run["local_seats"] == lesson.run["local_seats"],
        BAD,
    )
    members = []
    questions = {q["id"]: q["answer"].get("cell") for q in team["questions"]}
    for previous, before in zip(first, team["first"], strict=True):
        role = previous["role"]
        seat = next(m for m in lesson.run["local_seats"] if m["role"] == role)
        prompt = next(
            q["id"] for q in lesson.requests.values() if q["stage"] == panel.QUERY and q["role"] == role
        )
        require(
            before["role"] == role
            and before["id"] < check["receipt"] < prompt
            and any(r["request"] == prompt for r in lesson.replies.values()),
            BAD,
        )
        response = next((r for r in team["responses"] if r["role"] == role), None)
        corrected = None
        if response:
            evidence = check["evidence"]["cell"]
            cited = evidence in (response["answer"].get("cell"), questions[response["challenge"]])
            corrected = bool(response["grounded"] and response["addressed"] and cited)
        members.append(
            dict(
                role=role,
                member=seat["member"],
                revision=seat["revision"],
                binding=seat["binding"],
                original=previous["id"],
                before=before["id"],
                prompt=prompt,
                assisted=response["id"] if response else None,
                corrected=corrected,
                followups=[],
            )
        )
    return cause, members


class _Exposure:
    """Deduplicate content before consulting outcomes, including interrupted attempts."""

    def __init__(self):
        self.samples = set()
        self.sources = set()
        self.values = set()
        self.complete = True

    def add(self, run, task, field):
        sample = memory.sample(task)
        sources = {re.sub(r"[\W_]", "", x["source"].casefold()) for x in task.facts.values()}
        if run.get("option_source"):
            sources.add(digest(run["option_source"]))
        # Ignore cosmetic changes and changes only in unrelated columns.
        values = tuple(sorted(str(v["value"]) for v in task.facts.values() if v["name"] == field))
        if sample in self.samples:
            family = "repeat"
        elif sources & self.sources or values in self.values:
            family = "variant"
        elif not self.complete:
            family = "unknown"
        else:
            family = "fresh"
        self.samples.add(sample)
        self.sources.update(sources)
        if values:
            self.values.add(values)
        return family


def _classify(followup, cause, first):
    task, truth = followup.task, followup.artifact["computed"]
    field, required = cause["field"], cause["required"]
    if (
        field not in task.limits
        or data.scale(task.units[field])[0] != cause["unit"]
        or task.limits[field][0] != required
    ):
        return "other"
    if not first or not first["answer"] or objection_review.initial_origin(task) != "initial":
        return "unknown"
    values = {name: data.observation(task, name, field)[0] for name in task.options}
    bound = task.limits[field][1]
    failing = {
        name
        for name, v in values.items()
        if v is not None
        and not data.OP[required](v, bound)
        and (">" if v > bound else "<" if v < bound else "=") == cause["relation"]
    }
    pick = first["answer"]["pick"]
    if pick in failing:
        return "recurrence"
    if None in values.values() or truth["issues"] or not truth["shortlist"]:
        return "unknown"
    fact = task.facts[first["answer"]["cell"]]
    related = first["accurate"] and fact["name"] == field
    if not failing:
        if truth["why"]:
            return "other"
        if truth["uncertain"] or not related:
            return "unknown"
        if pick == "均不满足":
            return "false_exclusion"
        return "control" if first["grounded"] else "unknown"
    if pick in truth["why"]:
        return "other"
    supported = related and (fact["option"] == pick or fact["option"] in failing)
    return "supported" if first["grounded"] and supported else "unknown"


def _same_panel(base, row):
    keys = ("flow", "lead", "reviewer", "local_seats")
    return digest([row.get(k) for k in keys]) == digest([base[k] for k in keys])


def _follow(s, lesson, cause, members):
    base = lesson.run
    exposure = _Exposure()
    for run in s.get("mission", base["key"]):
        if run.get("delivery") != "selection" or run.get("project_id") != base["project_id"]:
            continue
        try:
            require(selection_plan.live(s, run), BAD)
            family = exposure.add(run, data.prepare(run["goal"], run["table"]), cause["field"])
        except recall.ERRORS:
            exposure.complete = False
            family = "unknown"
        if run["id"] <= lesson.end["id"]:
            continue
        end = s.last("mission_end", str(run["id"]))
        followup = None
        if not _same_panel(base, run):
            state = "different_panel"
        elif not end or end.get("status") != "delivered":
            state = "interrupted"
        else:
            state = "unknown"
            if family != "unknown":
                try:
                    followup = _read(s, run)
                except recall.ERRORS:
                    exposure.complete = False
        for member in members:
            row = dict(run=run["id"], family=family, state=state, receipt=None)
            if followup:
                first = next(
                    (r for r in followup.artifact["team"]["first"] if r["role"] == member["role"]), None
                )
                row.update(
                    state=_classify(followup, cause, first),
                    receipt=first["id"] if first else None,
                    seal=followup.artifact["seal"],
                    phase=followup.run.get("crosscheck", {}).get("phase"),
                )
            member["followups"].append(row)
    for member in members:
        rows = member["followups"]
        fresh = Counter(r["state"] for r in rows if r["family"] == "fresh")
        member["counts"] = dict(
            opportunities=fresh["recurrence"] + fresh["supported"],
            recurrences=fresh["recurrence"],
            controls=fresh["control"] + fresh["false_exclusion"],
            false_exclusions=fresh["false_exclusion"],
            unknown=sum(r["state"] == "unknown" for r in rows),
            interrupted=sum(r["state"] == "interrupted" for r in rows),
        )


def report(s, request):
    require(
        set(request) == {"op", "run", "seal"} and type(request["seal"]) is str and request["seal"], BAD
    )
    run_id = integer(request["run"], 1)
    try:
        lesson = trace.read(s, run_id, request["seal"])
        cause, members = _members(s, lesson)
        _follow(s, lesson, cause, members)
    except recall.ERRORS + (StopIteration,):
        return dict(state="unknown", reason=BAD, members=[], field_evidence=False)
    return dict(
        state="verified",
        run=run_id,
        project_version=lesson.run["project_id"],
        cause=cause,
        members=members,
        improvement="unknown",
        field_evidence=False,
    )
