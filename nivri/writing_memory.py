"""Time-scoped local writing evidence. No prompts or account data leave this module."""

from . import mission_flow as flow
from . import section_planning as plan
from . import writer_transfer as transfer
from .store import digest, integer, require

STALE = "写作经验或本次目标已变化，请重新核对。"


def _last(s, kind, key, before):
    if before is None:
        return s.last(kind, str(key))
    row = s.conn.execute(
        "select max(id) from entries where kind=? and ref=? and id<?",
        (kind, str(key), before),
    ).fetchone()
    return s.by_id(kind, row[0]) if row[0] else None


def live(s, run):
    """An archived result remains readable, but paused work may not issue new requests."""
    if not (hint := run.get("writer_hint")):
        return True
    try:
        origin = integer(hint["previous"], 1)
        stop = s.last("writing_reset", str(run["project_id"]))
        rule = s.last("writing_preference", str(origin))
        return (not stop or stop["id"] < origin) and (
            not rule or rule.get("enabled") is True and rule["id"] < run["id"]
        )
    except (KeyError, TypeError, ValueError):
        return False


def on_restore(s):
    # A backup can be older than a local decision to pause an assignment.
    projects = {
        r["project_id"]
        for r in s.get("mission")
        if r.get("planning") in plan.EDITOR_VERSIONS and r.get("project_id")
    }
    for project in sorted(projects):
        s.put("writing_reset", str(project), reason="restore")


def _groups(brief, goal):
    shape = flow._shape(goal)
    return {
        (tuple(group["labels"]), bool(group["after"]), tuple(shape.get(k) for k in group["labels"])): i
        for i, group in enumerate(brief["groups"], 1)
    }


def _candidate(s, p, goal, chosen, brief, before):
    reset = _last(s, "writing_reset", p["id"], before)
    lower = reset["id"] if reset else 0
    rows = s.conn.execute(
        "select id from entries where kind='mission' and ref=? and id>? and (? is null or id<?) order by id desc",
        (p["key"], lower, before, before),
    )
    open_groups = _groups(brief, goal)
    skipped = []
    for (number,) in rows:
        previous = s.by_id("mission", number)
        if previous["project_id"] != p["id"]:
            break
        if previous.get("delivery", "text") == "text":
            old = plan.sections(previous["goal"])
            if old and transfer.host(old) == transfer.host(brief):
                # A later opportunity owns the slot even if its response is unavailable.
                overlap = open_groups.keys() & _groups(old, previous["goal"]).keys()
                if overlap:
                    affected = {open_groups.pop(k) for k in overlap}
                    hint = transfer._evidence(s, p, previous, goal, chosen, brief, before)
                    if hint and hint["part"] in affected:
                        pref = _last(s, "writing_preference", number, before)
                        active = pref is None or pref.get("enabled") is True
                        revision = pref["id"] if pref else 0
                        state = dict(
                            previous=number, enabled=active, revision=revision, skipped=len(skipped)
                        )
                        if not active:
                            return None, state
                        if skipped or revision:
                            hint["context"] = digest([skipped, pref])
                        return hint, state
                    if not open_groups:
                        break
        skipped.append(digest(previous))
    return None, None


def choose(s, p, goal, chosen, *, before=None):
    from . import document_trace as trace

    try:
        brief = plan.sections(goal)
        if brief and (transfer.possible(chosen[2]) or transfer.host(brief)):
            return _candidate(s, p, goal, chosen, brief, before)
    except (*trace.ERRORS, trace.Gap, AttributeError, RecursionError):
        pass
    return None, None


def preference(s, p, stamp, cmd, base, chosen, maximum):
    from .goal_routing import compile_route

    require(
        set(cmd) == base | {"goal", "limit", "stamp", "source_ref", "proof", "previous", "enabled"}
        and type(cmd["enabled"]) is bool
        and cmd["source_ref"] is None,
        STALE,
    )
    preview, _ = compile_route(s, p, stamp, cmd, chosen, maximum)
    memory = preview.get("writers", {}).get("memory")
    require(
        memory
        and preview["proof"] == cmd["proof"]
        and memory["previous"] == integer(cmd["previous"], 1)
        and cmd["enabled"] != memory["enabled"],
        STALE,
    )
    s.put("writing_preference", str(memory["previous"]), project_id=p["id"], enabled=cmd["enabled"])
    return dict(previous=memory["previous"], enabled=cmd["enabled"])
