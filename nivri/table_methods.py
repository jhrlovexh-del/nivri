"""Opt-in algorithm reuse. Only a verified numerical tool may replace a failed selection."""

from . import project_policy as policy
from . import source_revisions
from . import table_plan as plan
from . import table_replay as tools
from .mission_flow import Halt
from .store import digest


def sample(values):
    # Renaming or shuffling the rows of a sheet is not a new validation sample.
    return digest(sorted(map(str, values)))


def recipes(source, results, replaced):
    answer = {}
    for q, (node, action) in source.questions.items():
        if q in replaced:
            continue  # A repair is not a new, independent training example.
        answer[plan.family(node, action)] = dict(
            operation=action, method=results[q]["method"], sample=sample(source.vectors[node])
        )
    return answer


def stopped(s, run_id):
    return s.last("method_stop", str(run_id)) is not None


def on_restore(s):
    """An offline backup cannot attest to subsequent withdrawals on the original host."""
    from . import group_grants, group_reuse

    group_grants.on_restore(s)

    for run in s.get("mission"):
        if (
            run.get("delivery") == "table" and run.get("share") is True or group_reuse.origin(run)
        ) and not stopped(s, run["id"]):
            s.put("method_stop", str(run["id"]), project_id=run["project_id"], reason="restore")


def available(s, old):
    project = s.last("project", old["key"])
    return (
        old.get("flow") == plan.VERSION
        and old.get("share") is True
        and project
        and project["id"] == old["project_id"]
        and not stopped(s, old["id"])
        and source_revisions.live(s, old)
    )


def history(s, p, source, seats, share, verify):
    """Only the owner may opt both projects in. Never return a cross-project name or prompt."""
    found, experience = {}, {}
    if not share:
        return found, experience
    wanted = {plan.family(node, op) for node, op in source.questions.values()}
    # Check scope before touching another project's measurements. Limit verification work.
    rows = s.conn.execute(
        "select id from entries where kind='mission' and json_extract(payload,'$.flow')=? "
        "and json_extract(payload,'$.share')=1 order by id desc limit 24",
        (plan.VERSION,),
    ).fetchall()
    for (key,) in rows:
        old = s.by_id("mission", key)
        if not available(s, old):
            continue
        end = s.last("mission_end", str(key))
        if not end or end["status"] != "delivered":
            continue
        try:
            approved = verify(s, old, end)
        except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, Halt):
            continue
        for family, recipe in approved["recipes"].items():
            if family in wanted:
                found.setdefault(family, dict(recipe, origin=key, stamp=approved["stamp"]))
        if old["project_id"] == p["id"] and old["key"] == p["key"]:
            for seat in seats:
                role = str(seat["role"])
                if seat in old["local_seats"] and role in approved["owners"]:
                    experience.setdefault(role, approved["owners"][role])
        if set(found) == wanted:
            break
    return found, experience


def still_current(s, run, verify):
    if run.get("share") and stopped(s, run["id"]):
        return False
    if not run.get("methods"):
        return True
    if not run["share"]:
        return False
    approved = {}
    for family, recipe in run["methods"].items():
        key = recipe["origin"]
        old = s.by_id("mission", key)
        if not old or key >= run["id"] or not available(s, old):
            return False
        if key not in approved:
            end = s.last("mission_end", str(key))
            if not end or end["status"] != "delivered":
                return False
            approved[key] = verify(s, old, end)
        a = approved[key]
        if family not in a["recipes"] or recipe != dict(
            a["recipes"][family], origin=key, stamp=a["stamp"]
        ):
            return False
    return True


def challenge(source, q, observed, methods):
    """A one-run switch only. No elevation when there is a tie or no new observation."""
    node, op = source.questions[q]
    method = methods.get(plan.family(node, op))
    if not method or method["operation"] != op or observed["operation"] == op:
        return None
    values = plan.certify(source, node)
    current = sample(values)
    if method["sample"] == current:
        return None
    # Take the first proposal seriously. Measure it before deciding on the substitute.
    try:
        base = tools.reduce_values(values, source.labels, observed["operation"], observed["method"])
        candidate = plan.verify(source, q, op, method["method"])
    except ValueError:
        return None
    truth = plan.expected(values, source.labels, op)
    if not policy.can_promote(
        {current},
        {method["sample"]},
        {current: base == truth},
        {current: candidate["value"] == truth},
        cost=0,
        cap=0,
        veto=False,
    ):
        return None
    return candidate
