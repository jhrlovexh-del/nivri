"""Owner-only previews. Only short-lived fingerprints stay in the web process."""

import secrets
import time

from . import channels, dispatch, handoff, meeting_task, model_center, profiles, provenance
from .budget_review import daily_intent
from .connections import Directory
from .learning import apply_memory, current, prepare_memory
from .store import clean, digest, fields, integer, require
from .team import member

COMPARISON_CHANGES = ("outcome_plan", "outcome_receipt", "outcome_project")
OWNER_OPS = (
    *channels.OPS,
    "owner_preview",
    "owner_cancel",
    "owner_next_comparison",
    "owner_confirm",
    "owner_list",
    "owner_template",
    "owner_claim",
    "budget_view",
    "budget_suggest",
    "lesson_switch",
    "rule_switch",
    "lesson_drill",
    "lesson_answer",
    *handoff.ACTIONS,
)
DAILY = "daily-minutes"
TTL = 300


def _budget(s, d):
    fields(d, "key")
    p = s.last("project", d["key"])
    require(p and p["id"] == integer(d["expected"], 1), "项目已变更，请刷新后核对")
    history = [
        v
        for v in current(s, p["owner"])
        if v["layer"] == "user"
        and v["key"] == DAILY
        and v["role"] == p["owner"]
        and v.get("project") == p["key"]
    ]
    live = [row for row in history if row["state"] != "archived"]
    require(len(live) <= 1, "有多条时间记录，请先核对来源")
    return p, history, live[0] if live else None


def _daily_change(s, d, issued):
    base = {"op", "key", "expected", "previous"}
    stop = d["op"] == "budget_stop"
    require(set(d) == base | ({"why"} if stop else {"source", "minutes", "days"}), "请手动填写时间变更")
    p, history, old = _budget(s, d)
    require(integer(d["previous"]) == (old["id"] if old else 0), "时间记录已更新，请重新查看")
    role = p["owner"]
    args = dict(replaces=d["previous"] or None, why="本人更正项目可用时间")
    if stop:
        require(old, "没有可停用的时间记录")
        args["why"] = d["why"]
    else:
        minutes = integer(d["minutes"], 1, 1440)
        args.update(
            layer="user",
            scope="项目 " + p["key"],
            fact=f"每天 {minutes} 分钟",
            source=d["source"],
            authority="本人在工作台核对并确认",
            days=d["days"],
            confidence="high",
            recheck="可用时间变化时更正，到期后重新确认",
        )
    change = prepare_memory(s, role, DAILY, "retire" if stop else "remember", args, issued)
    if not stop:
        change["after"].update(
            project=p["key"], project_id=p["id"], version=p["version"], minutes=minutes
        )
    return dict(
        **change,
        **({} if stop else {"suggestion": daily_intent(d["source"])}),
        role=role,
        key=DAILY,
        project=p["key"],
        project_id=p["id"],
        title=p["title"],
        version=p["version"],
        latest=history[-1]["id"] if history else 0,
    )


def _personal_records(s, role):
    return [
        row
        for row in current(s, role)
        if row["layer"] == "user" and row["role"] == role and "project" not in row
    ]


def _personal_change(s, d, issued):
    fields(d, "key")
    k, role = d["key"], integer(d["role"], 1)
    require(len(k) <= 100, "请换用较短的名称")
    require(d["op"] in ("remember", "retire") and d.get("intent") == "confirmed", "请核对本人意图")
    allowed = {"op", "intent", "role", "key", "replaces", "why"}
    if d["op"] == "remember":
        require(d["layer"] == "user", "仅用于个人记忆")
        allowed.update("layer scope fact source confidence recheck days shared authority".split())
    require(set(d) <= allowed, "只接受本人填写的记忆字段")
    change = prepare_memory(s, role, k, d["op"], d, issued)
    require("project" not in (change["before"] or {}), "请在项目概览中更正每日可用时间")
    item = change["after"] or change["before"]
    require(item["layer"] == "user", "仅用于个人记忆")
    related = [
        row for row in _personal_records(s, role) if row["key"] == k and row["scope"] == item["scope"]
    ]
    if change["after"] and not change["before"]:
        live = [v for v in related if v["state"] != "archived"]
        require(len(live) <= 1, "请先核对冲突记录，再指定要替换的编号")
        if live:
            change = prepare_memory(
                s, role, k, "remember", dict(d, replaces=live[0]["id"], why="本人更正个人记忆"), issued
            )
    return dict(**change, role=role, key=k, latest=related[-1]["id"] if related else 0)


def _prepare(s, d, issued, config, directory=None):
    require(type(d) is dict, "请重新填写")
    if d["op"] in COMPARISON_CHANGES:
        from . import outcome_entry

        return outcome_entry.preview(s, d)
    if d["op"] == provenance.WITHDRAW:
        return provenance.preview(s, d)
    if d["op"] in ("model_add", "model_pause", "model_import"):
        return model_center.preview(s, d, config, directory)
    if d["op"] in profiles.OPS:
        return profiles.preview(s, d, config, directory)
    if d["op"] == "meeting_task":
        return meeting_task.preview(s, d)
    if d["op"] == "handoff_draft":
        return dispatch.preview(s, d, issued)
    if d["op"] in handoff.CHANGES:
        return handoff.prepare(s, d, issued)
    prepare = _daily_change if d["op"] in ("budget", "budget_stop") else _personal_change
    view = prepare(s, d, issued)
    m = member(s, view["role"])
    return dict(**view, name=m["name"], member_id=m["id"])


class OwnerChanges:
    """One instance per app. Called inside the web lock and a single immediate transaction."""

    def __init__(self, config=None):
        self.config = config
        self.pending = {}
        self.directory = Directory()

    def cancel(self, space, cmd):
        clean(cmd)
        require(
            space in ("demo", "personal")
            and cmd.get("op") == "owner_cancel"
            and set(cmd) == {"op", "permit"},
            "请核对预览",
        )
        fields(cmd, "permit")
        self.pending.pop(digest([space, cmd["permit"]]), None)
        return dict(cancelled=True)

    def action(self, s, space, cmd):
        clean(cmd)
        op = cmd["op"]
        require(space in ("demo", "personal") and op in OWNER_OPS, "仅可在本人工作台操作")
        if op == "owner_cancel":
            return self.cancel(space, cmd)
        if op == "owner_next_comparison":
            from . import outcome_project

            require(space == "personal", "配对立项仅限个人工作区。")
            return outcome_project.next_item(s, cmd)
        if op in ("lesson_drill", "lesson_answer"):
            from .drills import action

            return action(s, cmd)
        if op == "lesson_switch":
            from .evolution import switch_lesson

            return switch_lesson(s, cmd)
        if op == "rule_switch":
            from . import team_rules

            return team_rules.switch(s, cmd)
        if op in channels.OPS:
            return channels.action(s, space, cmd)
        if op in handoff.ACTIONS:
            return handoff.owner_action(s, cmd)
        if op == "budget_view":
            _, history, old = _budget(s, cmd)
            return dict(history=history, current=old)
        if op == "budget_suggest":
            require(
                set(cmd) == {"op", "key", "expected", "previous", "source"}, "请只提供原句和项目版本"
            )
            fields(cmd, "source")
            _, _, old = _budget(s, cmd)
            require(integer(cmd["previous"]) == (old["id"] if old else 0), "时间记录已更新，请重新查看")
            return daily_intent(cmd["source"])
        if op == "owner_template":
            require(set(cmd) == {"op", "role"}, "通用模板只包含公开内容")
            return profiles.public_template(s, cmd["role"])
        if op == "owner_claim":
            require(set(cmd) == {"op", "key", "expected", "role", "entry"}, "请指定结论和范围")
            fields(cmd, "key")
            p = s.last("project", cmd["key"])
            require(p and p["id"] == integer(cmd["expected"], 1), "项目已更新")
            role = integer(cmd["role"], 1)
            member(s, role)
            target = integer(cmd["entry"], 1)
            item = next((e for e in current(s, role) if e["id"] == target), None)
            require(
                item
                and item["role"] == role
                and item.get("project") == p["key"]
                and item.get("evidence_ids"),
                "请核对项目结论",
            )
            return item
        if op == "owner_list":
            member(s, cmd["role"])
            return _personal_records(s, cmd["role"])
        now = time.monotonic()
        self.pending = {k: v for k, v in self.pending.items() if 0 <= now - v[0] < TTL}
        if op == "owner_preview":
            require(set(cmd) == {"op", "change"}, "请重新预览")
            if isinstance(cmd["change"], dict) and cmd["change"].get("op") in COMPARISON_CHANGES:
                require(space == "personal", "配对登记仅限个人工作区。")
            view = _prepare(s, cmd["change"], s.now, self.config, self.directory)
            require(
                space == "personal"
                or (
                    not (view.get("target") or {}).get("provider")
                    and not view.get("register")
                    and cmd["change"]["op"] != "model_import"
                    and view.get("mode") not in channels.MODES
                    and view.get("job", {}).get("mode") not in channels.MODES
                ),
                "外部助手仅限个人区",
            )
            permit = secrets.token_hex(32)
            if len(self.pending) >= 128:
                self.pending.pop(next(iter(self.pending)))
            self.pending[digest([space, permit])] = (now, s.now, digest([cmd["change"], view]))
            return dict(permit=permit, view=view, seconds=TTL)
        fields(cmd, "permit")
        entry = self.pending.pop(digest([space, cmd["permit"]]), None)
        require(entry and set(cmd) == {"op", "permit", "change"}, "预览已失效，请重新核对")
        _, issued, expected = entry
        require(0 <= (s.now - issued).total_seconds() < TTL, "预览已过期，请重新核对")
        view = _prepare(s, cmd["change"], issued, self.config, self.directory)
        require(
            digest([cmd["change"], view]) == expected,
            "证据或关联使用发生变化，请重新核对撤回范围"
            if cmd["change"]["op"] == provenance.WITHDRAW
            else "内容或成员有变，请重新核对",
        )
        if cmd["change"]["op"] in COMPARISON_CHANGES:
            from . import outcome_entry

            return outcome_entry.commit(s, cmd["change"])
        if cmd["change"]["op"] == provenance.WITHDRAW:
            return provenance.withdraw(s, view)
        if cmd["change"]["op"] in ("model_add", "model_pause", "model_import"):
            return model_center.save(s, view)
        if cmd["change"]["op"] in profiles.OPS:
            return profiles.apply(s, cmd["change"]["op"], view)
        if cmd["change"]["op"] == "meeting_task":
            return meeting_task.commit(s, view)
        if cmd["change"]["op"] == "handoff_draft":
            return dispatch.commit(s, cmd["change"], issued, view)
        if cmd["change"]["op"] in handoff.CHANGES:
            return handoff.apply(s, view)
        if cmd["change"]["op"] == "budget":
            require(view["suggestion"]["kind"] != "discussion", "原句没有明确授权，请重新说明每日时间")
        return apply_memory(s, view["role"], view["key"], view)
