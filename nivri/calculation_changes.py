"""Trace corrected source data to dependent calculations without reusing a decision."""

from . import calculation_lineage as chain
from . import (
    evidence,
    intent_memory,
    selection_direct,
    selection_flow,
    selection_impact,
    selection_owner,
    table_direct,
)
from . import source_revisions as sources
from .store import digest, fields, integer, require

PREVIEW = "mission_calculation_preview"
CORRECT = "mission_calculation_correct"
RECHECK = "mission_calculation_recheck"
WRITE = (CORRECT, RECHECK)
STALE = "更正、项目、决定或受影响目标已变化，请重新核对。"


def verified(s, run):
    chain.original(s, run)
    end = s.last("mission_end", str(run["id"]))
    require(end and end["status"] == "delivered", STALE)
    if run["delivery"] == "selection":
        body = selection_flow.verified(s, run, end)
        selection_owner.log(s, run, body["seal"])
        return body
    return table_direct.verified(s, run, end)


def select(s, p, cmd):
    run = s.by_id("mission", integer(cmd.get("run"), 1))
    require(
        run
        and p["mode"] != "core"
        and run["key"] == p["key"]
        and run["project_id"] == p["id"]
        and chain.reference(run),
        STALE,
    )
    return run, verified(s, run)


def replacement(s, run):
    rows = s.conn.execute(
        "select id from entries where kind='mission' and ref=? and id>? "
        "and json_extract(payload,'$.prior_calculation.id')=? order by id",
        (run["key"], run["id"], run["id"]),
    )
    ids = [n for (n,) in rows]
    require(len(ids) <= 1, STALE)
    if ids:
        verified(s, s.by_id("mission", ids[0]))
        return ids[0]
    return None


def compare(run, table):
    if run["delivery"] == "selection":
        return selection_impact.compare(run, table)
    return sources.compare(run, table)


def resolution(s, run, rows=None):
    source = chain.reference(run)
    original = chain.original(s, run)
    notes = evidence.notes(s, run["key"]) if rows is None else rows
    first = notes[original["id"]]
    last = notes[first.get("latest", first["id"])]
    info = dict(
        source,
        local=True,
        state="current",
        target=last["id"],
        changes=[],
        cells=[],
        previous_run=run.get("prior_calculation", {}).get("id"),
        replacement=None,
    )
    if "superseded_by" in first:
        info["replacement"] = replacement(s, run)
    if "withdrawn" in last:
        return dict(info, state="withdrawn", reason=last["withdrawal_reason"])
    if last["id"] == original["id"]:
        if info["previous_run"]:
            earlier = s.by_id("mission", info["previous_run"])
            changes, cells = compare(earlier, original["message"])
            info["revised"] = dict(changes=changes, cells=cells)
        return dict(info, table=original["message"])
    link = chain.link(s, run, s.by_id("note", last["id"]))
    info.update(state="superseded", reason=last["why"], locator=last["source"])
    try:
        info["changes"], info["cells"] = compare(run, last["message"])
    except ValueError as exc:
        return dict(info, state="incompatible", problem=str(exc))
    if not info["replacement"]:
        info["proof"] = digest([link, info])
    return info


def alerts(s, p, runs):
    relevant = [r for r in runs if r["project_id"] == p["id"] and chain.reference(r)]
    if not relevant or p["mode"] == "core":
        return []
    notes = evidence.notes(s, p["key"])
    changes = []
    by_id = {r["id"]: r for r in relevant}
    covered = set()
    for r in reversed(relevant):
        try:
            if r["id"] in covered:
                continue
            ref = chain.reference(r)
            note = notes[ref["id"]]
            stale = "withdrawn" in note or "superseded_by" in note
            if not stale and "prior_calculation" not in r:
                continue
            verified(s, r)
            # A verified tip has already checked the entire chain. Do not repackage
            # every earlier delivery once per descendant on each workspace refresh.
            earlier = r
            while "prior_calculation" in earlier:
                earlier = by_id[earlier["prior_calculation"]["id"]]
                covered.add(earlier["id"])
            if not stale:
                continue
            item = resolution(s, r, notes)
            if item["replacement"]:
                continue
            held = s.last("source_defer", str(r["id"]))
            changes.append(
                dict(
                    run=r["id"],
                    title=r["goal"][:50],
                    state=item["state"],
                    target=item["target"],
                    changed=sum(c["changed"] for c in item["changes"]),
                    deferred=bool(
                        held and held["target"] == item["target"] and held["state"] == item["state"]
                    ),
                )
            )
        except sources.ERRORS:
            # Unverified results stay blocked. Do not suggest an actionable successor.
            continue
    return changes


def preview(s, p, cmd, base):
    require(set(cmd) == base | {"run", "table", "locator", "reason"}, STALE)
    run, body = select(s, p, cmd)
    info = resolution(s, run)
    require(info["state"] == "current", STALE)
    fields(cmd, "table locator reason")
    table = cmd["table"].strip()
    require(
        table != run["table"] and len(cmd["locator"]) <= 120 and len(cmd["reason"]) <= 240,
        "请核对修订后的原件、出处与更正原因。",
    )
    rows, cells = compare(run, table)
    affected = sources.related(s, p["key"], info["id"])
    decisions = selection_owner.log(s, run, body["seal"]) if run["delivery"] == "selection" else []
    proof = digest([cmd, run["id"], body["proof"], info, affected, decisions, rows, cells])
    return dict(proof=proof, changes=rows, cells=cells, affected=affected)


def apply(s, p, cmd, base):
    from .service import execute

    run, _ = select(s, p, cmd)
    intent_memory.guard(s, p, run["goal"])
    integer(cmd["limit"], 0, 0)
    shared = base | {"run", "proof", "stamp", "limit"}
    if cmd["op"] == CORRECT:
        require(set(cmd) == shared | {"table", "locator", "reason"}, STALE)
        args = {k: v for k, v in cmd.items() if k not in ("proof", "stamp", "limit")}
        change = preview(s, p, dict(args, op=PREVIEW), base)
        require(change["proof"] == cmd["proof"], STALE)
        ref = chain.reference(run)
        result = execute(
            s,
            dict(
                op="revise_evidence",
                role=ref["role"],
                key=p["key"],
                expected=p["id"],
                replaces=ref["id"],
                message=cmd["table"].strip(),
                source=cmd["locator"],
                why=cmd["reason"],
            ),
        )
        note = result["id"]
    else:
        require(cmd["op"] == RECHECK and set(cmd) == shared | {"target"}, STALE)
        info = resolution(s, run)
        note = integer(cmd["target"], 1)
        require(
            info["state"] == "superseded"
            and not info["replacement"]
            and info["target"] == note
            and info["proof"] == cmd["proof"],
            STALE,
        )

    latest = s.by_id("note", note)
    citation = sources.signature(s, latest)
    prior = chain.link(s, run, latest)
    args = dict(stamp=cmd["stamp"], limit=0, goal=run["goal"])
    if run["delivery"] == "selection":
        return selection_direct.start(
            s, p, dict(args, table="", option_ref=citation["hash"]), selection_flow.report, prior=prior
        )
    return table_direct.start(s, p, dict(args, table=latest["message"], citation=citation), prior=prior)
