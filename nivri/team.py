"""A member has an ID. A lens is a preset and can be reused by several members."""

from collections import Counter
from datetime import UTC, datetime
from functools import cache

from .inbox import (
    PRACTICE_MESSAGE,
    inbox,
    inspected,
    legacy_external,
    legacy_practice,
    legacy_reflection,
)
from .learning import current, due, due_practices, practice_view, text, visible
from .roles import MODES, POLICY, ROLES, brief, role_for, template_id, tier, wheel
from .store import digest, fields, integer, require


def members(s):
    undone = {e["number"] for e in s.get("profile_undo")}
    return {e["number"]: e for e in s.get("member") if e["number"] not in undone}


def next_number(s):
    return max((e["number"] for e in s.get("member")), default=0) + 1


def member(s, number):
    obj = members(s).get(integer(number, 1))
    require(obj, "没有这个成员")
    return obj


def configure(s, d, *, origin=None, preset=False):
    previous = members(s)
    n = integer(d.get("role", next_number(s)), 1)
    require(not s.last("profile_undo", str(n)), "已撤销的编号不能再用")
    if n in previous:
        extra = {
            k: previous[n][k]
            for k in ("origin", "skills", "boundary", "managed", "source_format")
            if k in previous[n]
        }
    else:
        extra = {} if preset else dict(managed=True)
        if origin:
            if d.get("source_format") in ("name_instructions", "orca_home"):
                extra["source_format"] = d["source_format"]
            extra.update(origin=origin, skills=d["skills"], boundary=d["boundary"])
    if n in previous:
        fields(d, "authority why")
        require(d.get("expected") == previous[n]["id"], "角色版本已变化，请重新检查")
    lens = template_id(d.get("lens", previous.get(n, {}).get("lens", 0)))
    r = role_for(lens)
    data = text(
        {"mission": r.mission, "question": r.question, "test": r.test, **d},
        "name mission question test",
    )
    require(len(data["name"]) <= 36, "名称太长")
    require(
        not any(x["name"].casefold() == data["name"].casefold() for i, x in previous.items() if n != i),
        "成员名称已存在",
    )
    return s.put(
        "member",
        str(n),
        number=n,
        lens=lens,
        **data,
        **extra,
        **(text(d, "authority why") if n in previous else {}),
    ) | {"role": n}


def setup(s, names=(), goal=""):
    if s.last("start", "team"):
        return
    s.put("start", "team", goal=goal)
    for i, name in enumerate(names):
        configure(s, dict(lens=i % len(ROLES) + 1, name=name), preset=True)


def plan(s, d, *, workload=None):
    agent = member(s, d["role"])
    level = tier(d["kind"], consequential=d.get("consequential"), dispute=d.get("dispute"))
    mode = d.get("mode", "collab")
    excluded = {agent["number"], *d.get("contributors", [])}
    from .cooperation import capacity, eligible

    project = s.last("project", d["project"]) if d.get("project") else None
    if project:
        excluded.update([project["owner"], *project["contributors"]])
    available = [m for n, m in members(s).items() if n not in excluded and eligible(s, m, project)]
    blocked = ""
    if project and project["stage"] == 5 and d["kind"] == "critical":
        from .comparison_review import describe

        if frozen := describe(s, project):
            blocked = frozen["blocked"]
            available = [m for m in available if not blocked and m["number"] == frozen["role"]]
            if not available and not blocked:
                blocked = "指定复核人没有本项目当前轮次的可用复核渠道，不能改派。"
    prefs = role_for(agent["lens"]).peers
    available.sort(
        key=lambda m: (
            prefs.index(m["lens"]) if m["lens"] in prefs else len(prefs),
            workload.get(m["number"], 0) if workload is not None else 0,
        )
    )
    count = 0 if level < 3 else 1 if level == 3 else 2
    cap, estimates = capacity(d, count)
    chosen = available[:cap]
    result = {
        **{k: per * len(chosen) for k, per in estimates.items()},
        "tier": level,
        "guidance": brief(agent["lens"], level, mode, profile=agent),
        "candidates": [a["number"] for a in chosen],
        "missing": count - len(chosen),
        "mode": MODES[mode],
        "launch": False,
    }
    if blocked:
        result["comparison_blocker"] = blocked
    if d.get("op") == "plan" and d.get("project"):
        project = s.last("project", d["project"])
        if project and project["owner"] == agent["number"]:
            from .owner import DAILY

            times = [
                r["minutes"]
                for r in visible(s, agent["number"], d["project"])
                if r["key"] == DAILY
                and r["layer"] == "user"
                and r.get("project") == d["project"]
                and r.get("version") == project["version"]
                and r["state"] == "active"
                and "minutes" in r
            ]
            if len(times) == 1:
                result["available_minutes"] = times[0]
    return result


def exploration(s, n):
    m = member(s, n)
    w = s.last("weights", "team")
    lane, hint = wheel(m["lens"], s.now.astimezone().date(), w["values"] if w else (60, 25, 15), n)
    if lane == "core" and not m["lens"]:
        hint = m["mission"] + " " + m["question"]
    return lane, hint


def soul(s, n):
    m = member(s, n)
    r = role_for(m["lens"])
    return f"""# {m["name"]} · {r.title}

{m["mission"]}

## 判断与验收

{m["question"]}
{m["test"]}
跨域探索起点：{r.bridge}

## 共同约定

{POLICY}

## 日常使用

先区分举例、讨论、确认与执行。已有证据足够时直接答。给出最影响决定的依据和会改变判断的条件。
重要任务前按需运行 Nivri 的 context，复用同版本、仍有效的记录。按授权用 remember 记录修正和复查条件，私人资料不外发。
遇到方法重复、错误或能力缺口，先验证可复现的失败，再提交 skill、experiment 或 reflect。未经审核不得让新技能自动执行。
进入独立讨论前仅查看原问题与材料，独立提交后再揭示。工作结果、本人能力与模型成绩分开记录。
本成员编号 {n}。在获准范围内只使用 agent {n} 入口，字段见 docs/commands.md。"""


def context(s, n, project=None):
    m = member(s, n)
    mem = visible(s, n, project)
    entries = {x["id"]: x for x in s.get("practice")}
    practice, hidden = practice_view(s, n, project, entries.values())

    def relevant(row):
        if row["role"] != n:
            return False
        return (
            row.get("origin") not in (None, "notice", "practice")
            or (row["subject"], row["revision"]) not in hidden
        )

    return {
        "member": m,
        "goal": (s.last("goal", "team") or s.last("start", "team") or {}).get("goal", ""),
        "exploration": exploration(s, n),
        "due": due(s, n),
        "profile": practice,
        "active": [x for x in mem if x["state"] == "active"],
        "verify": [x["id"] for x in mem if x["state"] in ("recheck", "conflict")],
        "inbox": [x for x in inbox(s, entries)[0] if relevant(x)],
        "release_candidates": [
            r
            for r in s.get("frontier")
            if project
            and (p := s.last("project", project))
            and p["owner"] == n
            and p["id"] == r["project_id"]
        ][-3:],
        "sources_are_data": True,
    }


def pending(s):
    return inbox(s)[0]


def notify(s, n, k, revision, message, urgent=False, *, origin="notice", inspection_ids=None):
    member(s, n)
    base = [n, k, revision]
    key = digest(base if origin == "notice" else [*base, origin])
    hit = s.last("signal", key)
    # A repeated current reminder needs only its own lookup. Consult the old
    # unscoped key only on a miss, or when a local notice collides with it.
    if not hit and origin in ("external", "reflection", "practice"):
        old = s.last("signal", digest(base))
        match = {
            "external": legacy_external,
            "reflection": legacy_reflection,
            "practice": lambda store, row: legacy_practice(store, row, inspection_ids),
        }[origin]
        if old and match(s, old):
            hit = old
    elif (
        hit
        and origin == "notice"
        and (legacy_external(s, hit) or legacy_reflection(s, hit) or legacy_practice(s, hit))
    ):
        origin = "local"
        key = digest([*base, origin])
        hit = s.last("signal", key)
    if hit:
        return {"duplicate": True, "id": hit["id"]}
    fields(dict(subject=k, revision=revision, message=message), "subject revision message")
    return s.put(
        "signal",
        key,
        origin=origin,
        role=n,
        subject=k,
        revision=revision,
        message=message,
        urgent=urgent,
    )


def tick(s):
    """No agent wake-ups. One local reminder per unacknowledged review cycle."""
    require(s.now.utcoffset() is not None, "巡检时间缺少时区")
    last_inspection = s.last("inspection", "team")
    last = last_inspection or s.last("start", "team")
    gap = 0
    if last:
        # Offset-bearing snapshots can cross a calendar date without
        # crossing UTC midnight. Never use the host's local time zone.
        then = datetime.fromisoformat(last["at"])
        require(then.utcoffset() is not None, "巡检时间缺少时区")
        gap = (s.now.astimezone(UTC).date() - then.astimezone(UTC).date()).days
    out = []
    roster = members(s)
    for n in roster:
        for item in due(s, n):
            period = item["period"]
            previous = s.last("reflect", f"{n}.{period}")
            revision = str(previous["id"] if previous else 0)
            event = notify(s, n, "review." + period, revision, item["prompt"], origin="reflection")
            if not event.get("duplicate"):
                out.append(event)
        for v in current(s, n):
            if v["role"] == n and v["state"] in ("recheck", "conflict"):
                e = notify(s, n, "memory." + str(v["id"]), v["state"], "记忆需核对，检查来源与复查条件")
                if not e.get("duplicate"):
                    out.append(e)

    # Legacy provenance is shared across this tick only, never across writes.
    @cache
    def inspection_ids():
        return inspected(s)

    for item in due_practices(s):
        n = item["role"]
        if n in roster:
            e = notify(
                s,
                n,
                "practice." + item["key"],
                str(item["id"]),
                PRACTICE_MESSAGE,
                origin="practice",
                inspection_ids=inspection_ids,
            )
            if not e.get("duplicate"):
                out.append(e)
    if not last_inspection or gap > 0 or out:
        s.put(
            "inspection",
            "team",
            created=len(out),
            silent=not out,
            missed_days=max(0, gap - 1),
            signals=[x["id"] for x in out],
            previous=last_inspection and last_inspection["id"],
        )
    return {"created": len(out)}


def resolve(s, n, ticket, proof):
    fields({"proof": proof}, "proof")
    require(any(x["id"] == ticket and x["role"] == n for x in pending(s)), "待办不存在或负责人不符")
    return s.put("resolved", str(ticket), role=n, ticket=ticket, proof=proof)


def metrics(s, *, include_clusters=False):
    out = {}
    for n in members(s):
        attempts = [x for x in s.get("review") if x["owner"] == n]
        failures = [r["counterexample"] for r in attempts if r["result"] != "pass"]
        repeats = {x for x, count in Counter(failures).items() if count > 1}
        out[n] = {
            "unverified": len([x for x in current(s, n) if x["state"] in ("conflict", "recheck")]),
            "rework": len(failures),
            "repeated_failures": sorted(repeats),
            "latest_gap": next(
                (
                    x.get("gap")
                    for x in reversed(list(s.get("reflect")))
                    if x["role"] == n and x.get("gap")
                ),
                None,
            ),
        }
        if include_clusters:
            from .memory_hygiene import reviewed_failures

            out[n].update(reviewed_failures(s, attempts))
    return out
