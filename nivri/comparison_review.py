"""Bind the owner's manual review to the seats frozen before a comparison began."""

from . import opportunity_review as effort
from . import outcome_review
from .store import digest, integer, require
from .team import member

CHANGED = "配对登记、成员或项目已变化，请核对原批次和当时的任职记录。"
STALE = "本轮复核已变化，请刷新并核对最新原件。"


def _registrations(s):
    found = {}
    damaged = None
    for plan in s.get(outcome_review.PLAN):
        controls = plan.get("controls")
        cases = controls.get("cases") if isinstance(controls, dict) else None
        if (
            not isinstance(cases, list)
            or not cases
            or plan.get("basis") != digest([controls, plan.get("seats")])
        ):
            damaged = damaged or plan["id"]
        if not isinstance(cases, list):
            continue
        for case in cases:
            for arm in outcome_review.ARMS:
                key = case.get(arm) if isinstance(case, dict) else None
                if isinstance(key, str):
                    found[key] = (plan, case, arm) if key not in found else None
                else:
                    damaged = damaged or plan["id"]
    return found, damaged


def standalone(s, key, basis):
    """Record only a provable exclusion while the original lists are intact."""
    found, damaged = _registrations(s)
    if found and not damaged and key not in found:
        return {"standalone": digest(["standalone", key, basis])}
    return {}


def targets(s):
    """Index once per dashboard read. Never send the other cases to the form."""
    found, damaged = _registrations(s)
    # A missing list cannot turn its members into ordinary projects. The first
    # event (not a subsequent evaluation) can also rule out an older project.
    if damaged:
        for opportunity in s.get(effort.PLAN):
            key = opportunity["key"]
            if key in found or opportunity["id"] < damaged:
                continue
            history = s.get("project", key)
            origin, proposal = next(history, None), next(history, None)
            if origin and origin["id"] < damaged:
                continue
            basis = digest([origin, proposal])
            if (
                origin
                and proposal
                and opportunity.get("basis") == basis
                and opportunity.get("standalone") == digest(["standalone", key, basis])
            ):
                continue
            found[key] = None
    return found


def describe(s, project, index=None):
    key = project["key"]
    if index is None:
        index = targets(s)
    if key not in index:
        return None
    info = {"blocked": CHANGED}
    if not index[key]:
        return info
    plan, case, arm = index[key]
    try:
        outcome_review.checked_plan(s, plan["key"], plan["id"])
        spec = plan["controls"]
        owner, reviewer = (s.by_id("member", n) for n in plan["seats"])
        role = spec["reviewer"]
        require(
            owner
            and reviewer
            and owner["number"] == spec["owner"]
            and reviewer["number"] == role
            and role != spec["owner"],
            CHANGED,
        )
        info.update(
            role=role,
            seat=reviewer["id"],
            name=reviewer["name"],
            owner_seat=owner["id"],
            owner_name=owner["name"],
            floor=spec["floor"],
            previous=0,
        )
        # Reassignment does not rename historical signatures.
        if project["stage"] != 5:
            return dict(info, blocked="当前不在独立复核阶段。")
        latest = s.last("review", key)
        if latest and latest["round"] == project["id"]:
            info["previous"] = latest["id"]
        require([member(s, spec[k])["id"] for k in ("owner", "reviewer")] == plan["seats"], CHANGED)
        require(
            role not in [project["owner"], *project["contributors"]],
            "指定复核人参与了项目实施，不能自签或改派。",
        )
        row = outcome_review._read(s, plan, case, arm, None)
        require(row["status"] in ("pending", "timeout", "failed"), CHANGED)
        effort.independent(s, s.last(effort.PLAN, key), role)
        info["blocked"] = ""
    except ValueError as exc:
        info["blocked"] = str(exc) or CHANGED
    except (AttributeError, IndexError, KeyError, TypeError):
        return {"blocked": CHANGED}
    return info


def guard(s, cmd, *, personal):
    """Run in the web write transaction. Keep the offline evidence interface unchanged."""
    p = s.last("project", cmd["key"])
    if not p or p["stage"] != 5:
        return
    signing = cmd["op"] == "advance"
    if signing and cmd.get("stage", 6) != 6:
        return
    info = describe(s, p)
    if info is None:
        require("expected_review" not in cmd and "ungraded" not in cmd, CHANGED)
        return
    require(personal, "配对复核与签收仅限个人工作区。")
    require(not info["blocked"], info["blocked"])
    require(
        integer(cmd.get("expected"), 1) == p["id"]
        and cmd.get("version") == p["version"]
        and type(cmd.get("expected_review")) is int
        and cmd["expected_review"] == info["previous"],
        STALE,
    )
    common = {"op", "key", "role", "expected", "version", "expected_review", "proof"}
    if signing:
        require(info["previous"] and set(cmd) - {"stage"} == common, STALE)
        return
    require(integer(cmd["role"], 1) == info["role"], "只能按事前指定复核人的原件登记。")
    fields = common | {"claim", "counterexample", "result"}
    if set(cmd) == fields | {"ungraded"} and cmd["ungraded"] is True:
        return
    require(set(cmd) == fields | {"assessment"}, "请按原件提供完整评分或明确选择未评分。")
    # workflow.project validates and records the two integers with the original review.
    require(cmd["result"] != "unknown", "证据不足时不能填入分数。")
