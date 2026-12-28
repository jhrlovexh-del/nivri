"""X4. Inspect an existing failure and compare single-change estimates without assigning work."""

import re

from . import attempts, cooperation, failure_review, handoff, incident, missions, receipt_chain, team
from .store import digest, fields, integer, require

BAD = "请核对项目版本、故障或交接记录及同条件估算。"
ERRORS = (KeyError, ValueError, TypeError, IndexError, AttributeError, ArithmeticError)
FACTORS = ("baseline", "handoff", "responsibility", "skill", "member", "model", "tool")
UNAVAILABLE = re.compile(
    r"(?:未能?|无法|没有|尚未|暂未)(?:采集|收集|记录|取得|获得|提供|测得|测量|获取|观测|核实)"
    r"|(?:缺少|缺失|没有|暂无|尚无|无|找不到)(?:相关|观测|实测|可用|有效|原始)?(?:数据|数值|记录|读数|资料)"
    r"|(?:数据|读数|资料)(?:不可用|缺失|不足)|(?:未知|不详|待测|暂缺)"
    r"|\b(?:no data|not (?:available|collected|measured|provided)|unavailable|unknown)\b",
    re.I,
)
CAUSES = {
    "environment": ("environment", "connection"),
    "input": ("input", "originals"),
    "evidence": ("material", "originals"),
    "capacity": ("capacity", "output_limit"),
    "budget": ("budget", "limits"),
    "scope": ("execution", "scope"),
    "review": ("review", "review_basis"),
    "merge": ("handoff", "merge"),
    "plan": ("handoff", "requirements"),
}


def _failure(s, project, run):
    require(run["key"] == project["key"] and run["project_id"] == project["id"], BAD)
    (end,) = s.get("mission_end", str(run["id"]))
    require(end["status"] == "blocked" and run["id"] < end["id"], BAD)
    code = end["reason"]
    info = failure_review.describe(s, run, end, code, missions.choose) or {}
    kind = info.get("kind")
    if code in ("permission", "unauthorized", "not_authorized", "binding", "unbound"):
        cause, check = "permission", "scope"
    else:
        cause, check = CAUSES.get(kind, ("unknown", "receipts"))
    # Do not turn a frequency of retries or a free-text error into evidence of incompetence.
    return dict(
        cause=cause,
        next_check=check,
        receipts=[end["id"], *info.get("receipts", [])],
        replayed=bool(info.get("verified")),
        resolved=False,
    )


def _related(s, project, run, anchor):
    # Count observations separately from distinct task descriptions. A new
    # attempt or a new title does not by itself show a skill deficit.
    keys = ("project_id", "flow", "delivery", "roster", "lead", "reviewer", "subscription")
    scope = digest([run.get(k) for k in keys])
    ids = []
    goals = set()
    for row in s.get("mission", project["key"]):
        if digest([row.get(k) for k in keys]) != scope:
            continue
        try:
            info = anchor if row["id"] == run["id"] else _failure(s, project, row)
        except ERRORS:
            continue
        if info["cause"] == anchor["cause"] and row.get("goal"):
            ids.append(row["id"])
            goals.add(attempts.family(row["goal"]))
    return dict(related=ids, distinct_tasks=len(goals))


def _coverage(s, project, check):
    job = s.by_id("handoff", integer(check["task"], 1))
    require(
        job
        and not job["parent"]
        and job["project"] == project["key"]
        and job["project_id"] == project["id"],
        BAD,
    )
    row = handoff._state(s, job, {})
    note = s.by_id("note", job["note"])
    reply = row["reply"]
    require(
        row["status"] in ("submitted", "closed")
        and reply["result"] == "done"
        and job["contract"] == check["key"]
        and job["original_request"] == check["original"] == digest(note["message"])
        and note["project_id"] == project["id"]
        and note["key"] == project["key"]
        and note["role"] == job["role"]
        and incident.requirements(note["message"]) == job["required_items"]
        and digest(handoff._message(s, note, job)) == job["request_hash"]
        and check["actual"] == reply["id"]
        and check["intervention"] == job.get("check_source")
        and check["missing"]
        == incident.coverage_report(job["required_items"], reply["text"])["missing"],
        BAD,
    )
    receipt_chain.ordered(note, job, receipt_chain.claimed(s, row), reply, check)
    return row, note


def _accepted(s, project, job):
    latest = s.last("handoff", job["key"])
    if latest.get("parent") != job["id"]:
        return None
    review = handoff.live(s, latest["id"])
    if review["status"] != "accepted":
        return None
    note = s.by_id("note", job["note"])
    require(
        review["role"] not in (job["role"], project["owner"], *project["contributors"])
        and review["member_id"] != job["member_id"]
        and review["note"] == job["note"]
        and review["project_id"] == project["id"]
        and digest(handoff._message(s, note, review)) == review["request_hash"]
        and review["reply"]["counterexample"].strip(),
        BAD,
    )
    receipt_chain.ordered(
        job["reply"],
        review,
        receipt_chain.claimed(s, review),
        review["reply"],
        receipt_chain.acceptance(s, review),
    )
    return review


def _handoff(s, project, source):
    before, task = _coverage(s, project, source)
    require(source["missing"] and not source["intervention"], BAD)
    first_review = _accepted(s, project, before)
    if first_review and not first_review["coverage"]["unresolved"]:
        return dict(
            cause="located",
            next_check="originals",
            receipts=[source["id"], first_review["accepted"]],
            replayed=True,
            resolved=False,
        )
    result = dict(
        cause="handoff",
        next_check="requirements",
        receipts=[before["id"], source["actual"], source["id"]],
        replayed=True,
        resolved=False,
    )
    trials = [
        row
        for row in s.get("requirement_check", source["key"])
        if row.get("intervention") == source["id"]
    ]
    if len(trials) != 1:
        return result
    trial = trials[0]
    after, other = _coverage(s, project, trial)
    receipt_chain.ordered(source, other, after)
    require(
        after.get("focus_items") == source["missing"]
        and not after.get("wire_sha256")
        and after["required_items"] == before["required_items"],
        BAD,
    )
    same = all(
        after.get(k) == before.get(k)
        for k in (
            "role",
            "member_id",
            "binding_id",
            "mode",
            "memory_ids",
            "lesson",
            "method",
            "team_rule",
            "json_fields",
        )
    )

    def template(text):
        return re.sub(r"^(?:[甲乙丙丁戊己庚辛壬癸A-Z]|[0-9]+)(?=区|组|号|批|表|段|站)", "#", text)

    if (
        not same
        or attempts.family(task["message"]) == attempts.family(other["message"])
        or template(task["message"]) != template(other["message"])
    ):
        return result
    result["receipts"].extend((after["id"], trial["actual"], trial["id"]))
    review = _accepted(s, project, after)
    if UNAVAILABLE.search(after["reply"]["text"]):
        result.update(cause="material", next_check="originals")
    elif not trial["missing"] and review:
        result.update(resolved=True, next_check="verify_handoff")
        result["receipts"].extend((review["id"], review["accepted"]))
    return result


def _measure(row):
    keys = {"quality", "minutes", "setup_minutes", "cents", "severe"}
    require(type(row) is dict and set(row) == keys | {"factor"} and row["factor"] in FACTORS, BAD)
    for key in keys:
        if row[key] is not None:
            integer(row[key], 0, 100 if key == "quality" else 10**9)
    if any(row[k] is None for k in keys):
        return None
    return (-row["quality"], row["minutes"] + row["setup_minutes"], row["cents"], row["severe"])


def _dominates(a, b):
    return a != b and all(x <= y for x, y in zip(a, b, strict=True))


def _compare(report, estimates):
    """Only compare assumptions tied to this exact case. Never grade participants from them."""
    values = {}
    if estimates is not None:
        require(
            type(estimates) is dict
            and set(estimates) == {"basis", "rows"}
            and estimates["basis"] == report["basis"],
            BAD,
        )
        rows = estimates["rows"]
        require(type(rows) is list and 1 <= len(rows) <= len(FACTORS), BAD)
        for row in rows:
            value = _measure(row)
            require(row["factor"] not in values, BAD)
            values[row["factor"]] = value
        require("baseline" in values, BAD)
    base = values.get("baseline")
    choices = {}
    alternatives = []
    for name in FACTORS:
        value = values.get(name)
        status = "missing"
        if base and value:
            if name == "baseline":
                status = "reference"
            elif report["cause"] not in ("execution", "review", "handoff") or report["blockers"]:
                status = "blocked"
            elif report["resolved"] and name != "handoff":
                status = "handoff_first"
            elif value[3] or not _dominates(value, base):
                status = "no_clear_gain"
            else:
                choices[name] = value
                status = "estimate"
        alternatives.append(
            dict(
                factor=name,
                status=status,
                net_minutes=base[1] - value[1] if base and value else None,
                net_cents=base[2] - value[2] if base and value else None,
            )
        )
    frontier = [
        name
        for name, v in choices.items()
        if not any(_dominates(other, v) for other in choices.values())
    ]
    return dict(alternatives=alternatives, shortlist=frontier, estimates_only=True)


def report(s, request):
    keys = {"op", "key", "expected", "record"}
    require(set(request) in (keys, keys | {"estimates"}), BAD)
    fields(request, "key")
    project = s.last("project", request["key"])
    require(project and integer(request["expected"], 1) == project["id"], BAD)
    number = integer(request["record"], 1)
    run = s.by_id("mission", number)
    record = run or s.by_id("requirement_check", number)
    require(record, BAD)
    if run:
        require(run["key"] == project["key"] and run["project_id"] == project["id"], BAD)
    else:
        author = s.by_id("handoff", integer(record["task"], 1))
        require(
            author and author["project"] == project["key"] and author["project_id"] == project["id"],
            BAD,
        )
    try:
        finding = _failure(s, project, run) if run else _handoff(s, project, record)
        if run and finding["cause"] != "unknown":
            finding.update(_related(s, project, run, finding))
    except ERRORS:
        finding = dict(
            cause="unknown", next_check="receipts", receipts=[], replayed=False, resolved=False
        )
    # The executing seat is not necessarily in the project's contributor list.
    worker = run.get("lead") if run else author["role"]
    scope = dict(project, contributors=[*project["contributors"], worker])
    gaps = cooperation.gaps(s, [scope], team.members(s))
    blockers = sorted(gaps[0]["causes"][project["key"]]) if gaps else []
    finding.update(
        record=number,
        project_version=project["id"],
        blockers=blockers,
        decision="pending",
        launch=False,
        field_evidence=False,
    )
    finding["basis"] = digest([record, finding])
    return dict(finding, **_compare(finding, request.get("estimates")))
