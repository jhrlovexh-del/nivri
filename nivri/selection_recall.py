"""Retrieve one earlier controlled comparison, optionally its immediate follow-up."""

from . import selection_data as data
from . import selection_memory as memory
from . import selection_plan
from . import selection_remedies as remedies
from .mission_flow import Halt
from .store import digest, integer, require

STALE = memory.STALE
ERRORS = (ValueError, KeyError, TypeError, IndexError, ArithmeticError, AttributeError, Halt)


def _last(s, kind, n, before):
    if before is None:
        return s.last(kind, str(n))
    row = s.conn.execute(
        "select max(id) from entries where kind=? and ref=? and id<?", (kind, str(n), before)
    ).fetchone()[0]
    return s.by_id(kind, row) if row else None


def on_restore(s):
    projects = {
        r["project_id"]
        for r in s.get("mission")
        if r.get("delivery") == "selection" and r.get("flow") == data.VERSION and r.get("project_id")
    }
    for key in sorted(projects):
        s.put("selection_reset", str(key), reason="restore")


def _source(s, row, before):
    number = row["id"]
    end = s.last("mission_end", str(number))
    events = list(s.get("mission_event", str(number)))
    require(end and end["status"] == "delivered" and (before is None or end["id"] < before), STALE)
    return end, dict(run=number, seal=digest([row, events, end]))


def _previous(s, p, current, before):
    reset = _last(s, "selection_reset", p["id"], before)
    ids = s.conn.execute(
        "select id from entries where kind='mission' and ref=? and id>? and (? is null or id<?) order by id desc",
        (p["key"], reset["id"] if reset else 0, before, before),
    )
    selected = None
    for (n,) in ids:
        old = s.by_id("mission", n)
        if old["project_id"] != p["id"]:
            break
        if old.get("delivery") != "selection":
            continue
        # Never accept a change of title or source label as a fresh exercise.
        if memory.sample(data.prepare(old["goal"], old["table"])) == current:
            return None
        if not selected and old.get("flow") == data.VERSION:
            selected = old
    return selected


def _find(s, p, task, lead, reviewer, seats, before, depth):
    from .selection_flow import replay_sealed

    require(depth <= 2, STALE)
    remedy = None
    current = memory.sample(task)
    prior = _previous(s, p, current, before)
    if (
        not prior
        or prior["lead"] != lead
        or prior["reviewer"] != reviewer
        or prior["local_seats"] != seats
    ):
        return None, None
    if before is None and not selection_plan.live(s, prior):
        return None, None
    old = data.prepare(prior["goal"], prior["table"])
    end, link = _source(s, prior, before)
    previous = replay_sealed(s, prior, end)
    team = previous["team"]
    if "crosscheck" not in prior:
        fact = memory.shared(old, previous["computed"], team["first"])
        if not fact:
            return None, None
        relation = fact["required"]
        origin = prior["id"]
        responses = [r["id"] for r in team["first"]]
        phase = memory.REMIND
        links = [link]
        seen = [memory.sample(old)]
    else:
        earlier = prior["crosscheck"]
        if depth >= 2 or earlier["phase"] == memory.CONTRAST:
            return None, None
        if earlier["phase"] == memory.REMIND and not team.get("crosscheck", {}).get("given"):
            return None, None
        validate(s, prior, depth=depth + 1)
        relation = earlier["relation"]
        origin = earlier["origin"]
        responses = earlier["responses"]
        links = [*earlier["links"], link]
        seen = [*earlier["seen"], memory.sample(old)]
        if earlier["phase"] == memory.WITHDRAW:
            if depth:
                return None, None
            remedy = remedies.diagnose(s, prior, previous)
            if not remedy or task.direction not in remedy["directions"]:
                return None, None
            phase = memory.CONTRAST
        else:
            phase = memory.WITHDRAW
    if (
        relation not in {v[0] for v in task.limits.values()}
        or data.certified(task)["decision"] == "均不满足"
    ):
        return None, None
    if before is None and not all(
        selection_plan.live(s, s.by_id("mission", link["run"])) for link in links
    ):
        return None, None
    pref = _last(s, "selection_preference", origin, before)
    require(not pref or (pref["project_id"] == p["id"] and type(pref["enabled"]) is bool), STALE)
    state = dict(
        kind="selection",
        previous=origin,
        latest=prior["id"],
        enabled=not pref or pref["enabled"],
        revision=pref["id"] if pref else 0,
        phase=phase,
        relation=relation,
        responses=responses,
    )
    if remedy:
        state["method"] = "、".join(remedies.LABELS[k] for k in remedy["methods"])
    if not state["enabled"]:
        return None, state
    study = dict(
        version=memory.VERSION,
        phase=phase,
        origin=origin,
        links=links,
        responses=responses,
        relation=relation,
        revision=state["revision"],
        seen=seen,
        new=current,
        scope=digest([p["id"], lead, reviewer, seats]),
    )
    if remedy:
        study["policy"] = remedies.policy(remedy)
    return study, state


def choose(s, p, goal, table, chosen):
    from .lab_flow import roster

    try:
        seats = roster(chosen[2], chosen[1])
        return _find(
            s, p, data.prepare(goal, table), chosen[0]["role"], chosen[1]["role"], seats, None, 0
        )
    except ERRORS:
        return None, None


def validate(s, run, *, depth=0):
    if "crosscheck" not in run:
        return
    p = s.by_id("project", run["project_id"])
    require(p and p["key"] == run["key"] and p["id"] < run["id"], STALE)
    expected, _ = _find(
        s,
        p,
        data.prepare(run["goal"], run["table"]),
        run["lead"],
        run["reviewer"],
        run["local_seats"],
        run["id"],
        depth,
    )
    # v1 sealed different report text. The scope, witnesses and original answers must still match.
    if expected and run["crosscheck"].get("version") == memory.LEGACY:
        expected["version"] = memory.LEGACY
    require(expected and digest(expected) == digest(run["crosscheck"]), STALE)


def live(s, run):
    if "crosscheck" not in run:
        return True
    try:
        study = run["crosscheck"]
        reset = s.last("selection_reset", str(run["project_id"]))
        pref = s.last("selection_preference", str(study["origin"]))
        if reset and reset["id"] > study["origin"]:
            return False
        if (pref and not pref["enabled"]) or study["revision"] != (pref["id"] if pref else 0):
            return False
        for link in study["links"]:
            old = s.by_id("mission", link["run"])
            if not selection_plan.live(s, old) or _source(s, old, run["id"])[1] != link:
                return False
        return True
    except ERRORS:
        return False


def preference(s, p, stamp, cmd, base, chosen, maximum):
    from .goal_routing import compile_route

    require(
        set(cmd) == base | {"goal", "limit", "stamp", "source_ref", "proof", "previous", "enabled"}
        and type(cmd["enabled"]) is bool,
        STALE,
    )
    preview, _ = compile_route(s, p, stamp, cmd, chosen, maximum)
    state = preview.get("crosscheck")
    require(
        state
        and preview["proof"] == cmd["proof"]
        and state["previous"] == integer(cmd["previous"], 1)
        and state["enabled"] != cmd["enabled"],
        STALE,
    )
    s.put("selection_preference", str(state["previous"]), project_id=p["id"], enabled=cmd["enabled"])
    return dict(previous=state["previous"], enabled=cmd["enabled"])
