"""B6. Verify one native group-tool edition without converting declarations into field results."""

import re

from . import group_data as data
from . import group_reuse, group_transfer, handoff, receipt_chain, team
from .store import digest, encode, fields, integer, require

BAD = "请提供有双人自测的原版分组任务与交付摘要。"
ERRORS = (KeyError, TypeError, IndexError, ValueError, AttributeError, ArithmeticError, StopIteration)


def _complete(rows, tool, end):
    chain = []
    for row in reversed(rows):
        if row["version"] != tool["version"]:
            break
        if row["id"] <= tool["id"]:
            chain.append(row)
    previous = -1
    receipt_chain.ordered(end, *reversed(chain))
    for row in reversed(chain):
        integer(row["role"], 1)
        current = integer(row["stage"], 0, 4)
        if current > previous + 1:
            return False
        fields(row, "version proof")
        if current < previous:
            fields(row, "reason")
        if current == 1:
            fields(row, "method")
        elif current == 2:
            fields(row, "procedure limits")
        elif current == 3:
            fields(row, "tool tests rollback")
            if row["passed"] is not True:
                return False
        previous = current
    return previous == 3


def _declarations(s, run, end, proof):
    rid = run["id"]
    rows = [r for r in s.get("skill", f"group-tool-{rid}") if r["role"] == run["lead"]]
    current = rows[-1] if rows else {}
    history = [{k: r[k] for k in ("id", "stage", "version")} for r in rows]
    tool = next((r for r in reversed(rows) if r["stage"] <= 3), None)
    missing = []
    if not tool or tool["stage"] != 3 or tool.get("passed") is not True:
        missing.append("s3_declaration")
    else:
        if end["id"] >= tool["id"] or tool["version"] != proof or current["version"] != proof:
            missing.append("version")
        elif not _complete(rows, tool, end):
            missing.append("declaration_chain")
        if tool["tool"] != f"group:{rid}" or tool["tests"] != end["artifact"]["seal"]:
            missing.append("tool_or_tests")
        if tool["rollback"] != f"mission_retract:{rid}":
            missing.append("rollback")
    return current, tool, history, missing


def _reference(value, prefix):
    match = re.fullmatch(prefix + r":([1-9][0-9]{0,8})", value)
    require(match, BAD)
    return int(match[1])


def _accepted(s, run, use, results, review_id, member, start, cutoff):
    """Check an existing handoff only. The dispatch must predate the local cross-check."""
    cache = {"past_receipts": True}
    review = handoff.historical(s, review_id, cache)
    job = handoff._state(s, s.by_id("handoff", integer(review["parent"], 1)), cache)
    project = s.by_id("project", use["project_id"])
    note = s.by_id("note", job["note"])
    original = job["reply"]
    sent = s.last("handoff_sent", str(job["id"]))
    transport = s.last("handoff_transport", str(job["id"]))
    claim = receipt_chain.claimed(s, job)
    reader = receipt_chain.claimed(s, review)
    (accepted,) = s.get("handoff_accept", str(review_id))
    require(accepted["id"] == review["accepted"], BAD)
    receipt_chain.ordered(
        s.by_id("skill", start),
        note,
        job,
        claim,
        sent,
        original,
        transport,
        use,
        s.last("mission_end", str(use["id"])),
        review,
        reader,
        review["reply"],
        accepted,
        s.by_id("skill", cutoff),
    )
    proof = use["reuse"]["proof"]
    require(
        review["status"] == "accepted"
        and review["reply"]["result"] == "pass"
        and review["reply"]["counterexample"].strip()
        and review["role"] not in (job["role"], project["owner"], *project["contributors"])
        and review["member_id"] != member
        and not job["parent"]
        and job["status"] in ("submitted", "closed")
        and original["result"] == "done"
        and job["matched"]
        and job["assistant_match"] == "same"
        and job.get("mode") == "orca"
        and re.fullmatch("[0-9a-f]{64}", transport["environment"])
        and job["member_id"] == member
        and job["role"] == run["lead"]
        and job["project"] == review["project"] == note["key"] == run["key"]
        and job["project_id"] == review["project_id"] == note["project_id"] == use["project_id"]
        and review["note"] == note["id"]
        and note["role"] == job["role"]
        and note["note_type"] == "request"
        and note["message"] == f"分组复用 {proof}\n{use['goal']}\n{use['table']}"
        and digest(handoff._message(s, note, job)) == job["request_hash"]
        and digest(handoff._message(s, note, review)) == review["request_hash"]
        and original["text"] == encode(dict(tool=proof, results=results)),
        BAD,
    )
    return dict(
        job=job["id"],
        receipt=original["id"],
        review=review_id,
        reviewer=review["role"],
        accepted=review["accepted"],
    ), digest([sent["provider"], sent["recipient"], transport["environment"], job["binding_id"]])


def _uses(s, run, member, tool, current):
    rows = []
    known_inputs = group_transfer.records(run)
    cases = known_inputs.development + known_inputs.reserved + known_inputs.pending
    seen = {group_transfer.signature(c) for c in cases}
    outputs = set()
    links = {}
    if current.get("stage") == 4:
        for locator in current["receipts"]:
            try:
                key = _reference(locator["task"], "reuse")
                links[key] = _reference(locator["evidence"], "review")
            except ERRORS:
                continue
    environment = None
    for use in s.get("mission", run["key"]):
        if use.get("flow") != data.REUSE or use.get("reuse", {}).get("origin") != run["id"]:
            continue
        row = dict(run=use["id"], state="unverified")
        rows.append(row)
        try:
            require(group_reuse.live(s, use), BAD)
            end = s.last("mission_end", str(use["id"]))
            _, study = group_reuse.verify_result(s, use, end)
            sheet = group_reuse.read(use)
            signatures = [group_transfer.signature(c) for c in sheet.pending]
            result = {o["name"]: o["value"] for o in study["observations"]}
            fingerprint = digest(sorted(result.values()))
            repeated = len(set(signatures)) != len(signatures) or bool(seen.intersection(signatures))
            seen.update(signatures)
            if repeated or fingerprint in outputs:
                row["state"] = "duplicate"
            else:
                row["state"] = "local"
            outputs.add(fingerprint)
            if row["state"] == "local" and use["id"] in links and tool:
                match, origin = _accepted(
                    s, run, use, result, links[use["id"]], member, tool["id"], current["id"]
                )
                require(not environment or origin == environment, BAD)
                environment = origin
                row.update(state="matched", **match)
        except ERRORS:
            # A broken field link does not invalidate an independently rebuilt calculation.
            continue
    return rows


def report(s, request):
    require(
        set(request) == {"op", "run", "seal"} and type(request["seal"]) is str and request["seal"], BAD
    )
    rid = integer(request["run"], 1)
    run = s.by_id("mission", rid)
    end = s.last("mission_end", str(rid))
    require(
        run
        and run.get("flow") == data.TRIALS
        and end
        and end["status"] == "delivered"
        and end["artifact"]["seal"] == request["seal"],
        BAD,
    )
    result = dict(
        run=rid,
        active=False,
        verified_stage=None,
        field_evidence=False,
        uses=[],
        field_ready=False,
        missing=["original"],
    )
    try:
        program, source = group_reuse.recover(s, run, end)
        require(source["member_tests"] == 2 and source["tests"] == 5, BAD)
        current, tool, history, missing = _declarations(s, run, end, program.proof)
        author = next(m for m in run["local_seats"] if m["role"] == run["lead"])
        reviewer = next(m for m in run["local_seats"] if m["role"] == run["reviewer"])
        require(author["member"] != reviewer["member"], BAD)
        project = s.last("project", run["key"])
        result.update(
            role=run["lead"],
            member=author["member"],
            reviewer=run["reviewer"],
            version=program.proof,
            checks=source["tests"],
            original=end["id"],
            history=history,
            reported_stage=current.get("stage"),
            declaration=current.get("id"),
        )
        if not group_reuse.in_scope(s, project, run) or not group_reuse.enabled(s, run):
            return dict(result, missing=["inactive"])
        if team.member(s, run["lead"])["id"] != author["member"]:
            return dict(result, missing=["member_version"])
        result["active"] = True
        if missing:
            return dict(result, missing=missing)
        uses = _uses(s, run, author["member"], tool, current)
        ready = sum(row["state"] == "matched" for row in uses) >= 2
        # Matched transport is structural evidence. A synthetic store can also
        # contain coherent transport events. No real-run authority enters this query.
        result.update(
            verified_stage=3,
            uses=uses,
            field_ready=ready,
            missing=["field_originals"] if ready else ["independent_receipts"],
        )
    except ERRORS:
        return dict(result, active=False, missing=["original"])
    return result
