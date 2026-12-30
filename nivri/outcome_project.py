"""Create the next registered comparison project, stopping at assessment."""

from . import opportunity_review as effort
from . import outcome_review, outcome_shelf
from .receipt_chain import ordered, stamp
from .roles import MODES
from .store import digest, fields, require
from .team import member

READ = "owner_next_comparison"
CREATE = "outcome_project"
NOTES = ("proof", "value", "displaced", "why_now", "salvage", "cost")
CHANGED = "批次或上项结果有变，请刷新再核对下一项。"


def _slot(s, plan):
    """Only a continuous, matched prefix is eligible. A timeout is not a sign-off."""
    spec = plan["controls"]
    seats = [member(s, spec[k])["id"] for k in ("owner", "reviewer")]
    require(seats == plan["seats"], "批次登记的负责人或独立复核人已换任。")
    projects = outcome_review.project_keys(s)
    previous = plan
    position = None
    prefix = []
    for i, case in enumerate(spec["cases"]):
        for arm in outcome_review.arm_order(i):
            key = case[arm]
            found = projects.get(effort.label(key), set())
            if not found:
                require(not s.last(effort.PLAN, key), CHANGED)
                if not position:
                    position = (i + 1, case, arm)
                continue
            require(found == {key}, f"第 {i + 1} 对的项目编号与已有记录冲突。")
            require(not position, "后续项目已提前创建，请核对原批次顺序。")
            row = outcome_review._read(s, plan, case, arm, None)
            end = row["end"]
            label = "通常" if arm == "baseline" else "候选"
            require(end, f"第 {i + 1} 对的{label}项目尚无签收或明确失败的复核记录。请先核对这一项。")
            ordered(previous, row["start"], end)
            prefix.append((row["start"]["id"], end["id"]))
            previous = end
    require(position, "整批项目已创建。")
    require(stamp(previous["at"]) <= s.now, CHANGED)
    pair, case, arm = position
    anchor = digest([plan, prefix, pair, arm, case[arm]])
    return dict(
        anchor=anchor,
        pair=pair,
        arm=arm,
        key=case[arm],
        material=case["material"],
        method=spec[arm],
        needs_choice=spec[arm] == spec["cheapest"]["method"],
        seats=seats,
        **{
            k: spec[k]
            for k in (
                "owner",
                "reviewer",
                "test",
                "stop",
                "minutes",
                "floor",
                "cap_cents",
                "currency",
                "cheapest",
            )
        },
    )


def next_item(s, cmd):
    require(set(cmd) == {"op", "number", "check"} and cmd["op"] == READ, CHANGED)
    plan, item = outcome_shelf.selected(s, cmd)
    return dict(number=item["number"], check=item["check"], **_slot(s, plan))


def _prepare(s, change):
    plan, _ = outcome_shelf.selected(s, change)
    target = _slot(s, plan)
    keys = {"op", "number", "check", "anchor", "title", "version", "mode", *NOTES}
    if target["needs_choice"]:
        keys.add("choice")
    require(
        set(change) == keys and change["op"] == CREATE and change["anchor"] == target["anchor"], CHANGED
    )
    fields(change, "title version " + " ".join(NOTES))
    require(type(change["mode"]) is str and change["mode"] in MODES, "请核对协作方式。")
    minimum = target["cheapest"]
    chosen = change.get("choice", minimum)
    require(type(chosen) is dict and "method" in chosen, "请另填一项可行备选。")
    options = dict(
        method=target["method"], choices=[chosen], floor=target["floor"], currency=target["currency"]
    )
    proposal = dict(
        alternative=chosen["method"],
        minutes=target["minutes"],
        test=target["test"],
        stop=target["stop"],
    )
    effort.cheapest(options, proposal)
    require(chosen["cents"] <= target["cap_cents"], "备选的费用不能超过登记上限。")
    require(
        (chosen["cents"], chosen["minutes"]) >= (minimum["cents"], minimum["minutes"]),
        "备选比已登记的最低可行替代更便宜或同价更快，请核对原批次。",
    )
    return target, proposal, options


def preview(s, change):
    target, _, _ = _prepare(s, change)
    return {k: target[k] for k in ("anchor", "pair", "arm")}


def commit(s, change):
    from .service import execute

    target, proposal, options = _prepare(s, change)
    key = target["key"]
    base = dict(role=target["owner"], key=key, version=change["version"])
    # The caller owns the transaction. A failure must also be atomic if a
    # caller catches it and continues using this same connection.
    s.conn.execute("SAVEPOINT comparison_project")
    try:
        origin = execute(
            s,
            dict(
                op="project",
                **base,
                mode=change["mode"],
                title=change["title"],
                goal=target["material"],
            ),
        )
        assessed = execute(
            s,
            dict(
                op="advance",
                **base,
                expected=origin["id"],
                stage=1,
                **proposal,
                **{k: change[k] for k in NOTES},
            ),
        )
        entry = execute(s, dict(op=effort.PLAN, key=key, expected=assessed["id"], **options))
    except BaseException:
        s.conn.execute("ROLLBACK TO comparison_project")
        raise
    finally:
        s.conn.execute("RELEASE comparison_project")
    return dict(id=assessed["id"], key=key, opportunity=entry["id"])
