"""Local owner records. Never infer the learner's performance from a project result."""

from bisect import bisect_left
from datetime import datetime, timedelta

from .attempts import family
from .evidence import locator
from .learning import current_practice, due_by_scope, independent, releases, reported_unaided, text
from .store import integer, require

USES = ("course", "research", "engineering", "competition")
WINDOW = timedelta(days=180)


def moment(item):
    return datetime.fromisoformat(item["at"])


_SOFT_HYPHEN = "\u00ad"
_COMPARE = ("exercise", "proof")


def _material(value):
    # Ignore optional hyphenation only for practice independence. Keep source
    # text, literal quotes, prior trials and member scores untouched.
    return family(value.replace(_SOFT_HYPHEN, ""))


def _legacy_rechecks(items):
    if not any(_SOFT_HYPHEN in row[k] for row in items for k in _COMPARE):
        return {}
    seen = set()
    discretionary = set()
    flags = {}
    for row in items:
        for k in _COMPARE:
            raw = row[k]
            key = (k, _material(raw))
            soft = _SOFT_HYPHEN in raw
            if (soft and not raw.replace(_SOFT_HYPHEN, "").strip()) or (
                row.get("retest_of") and (key in discretionary or (soft and key in seen))
            ):
                flags.setdefault(row["id"], []).append(k)
            seen.add(key)
            if soft:
                discretionary.add(key)
    return flags


def attach(s, role, key, d, data, level):
    for k in _COMPARE:
        require(data[k].replace(_SOFT_HYPHEN, "").strip(), "题目和依据不能只包含软连字符或空白")
    project = d.get("project")
    if project is not None:
        p = s.last("project", project)
        require(p, "请核对练习项目")
        data.update(project_id=p["id"], project_version=p["version"])
    if "retest_of" not in d:
        return
    first = s.by_id("practice", integer(d["retest_of"], 1))
    require(
        first
        and first["level"] == level
        and first["role"] == role
        and first["key"] == key
        and first.get("project") == project
        and first.get("project_version") == data.get("project_version")
        and current_practice(first, releases(s.get("project", project))),
        "练习、等级、成员或项目版本不匹配",
    )
    require(independent(first) and independent(dict(level=level, **data)), "两次均需无提示独立完成")
    require(s.now >= deadline(first), "尚未到延迟复测日，可作为普通练习另存")
    exercise, proof = (_material(data[k]) for k in _COMPARE)
    for r in s.get("practice"):
        require(r.get("retest_of") != first["id"], "已有复测，请从最近一次继续")
        require(
            _material(r["exercise"]) != exercise and _material(r["proof"]) != proof,
            "请使用新变式和单独的作答凭据。仅改变软连字符或标点不能证明独立。",
        )
    data["retest_of"] = first["id"]


def deadline(item):
    return max(moment(item) + timedelta(days=7), datetime.fromisoformat(item["again"]))


def older_retests(now, items, projects):
    """Offer only actionable overdue tails outside the owner's review window."""
    versions = releases(projects)
    occupied = {x["retest_of"] for x in items if x.get("retest_of")}
    return [
        row["id"]
        for row in due_by_scope(now, versions, items)
        if independent(row)
        and now - moment(row) > WINDOW
        and row["id"] not in occupied
        and now >= deadline(row)
    ]


def review(s, all_items=None):
    if all_items is None:
        all_items = list(s.get("practice"))
    warnings = _legacy_rechecks(all_items)
    scopes = releases(s.get("project"))
    goals = None
    later = {x["retest_of"]: x for x in all_items if x.get("retest_of")}
    recent = {x["id"] for x in all_items if timedelta(0) <= s.now - moment(x) <= WINDOW}
    rows = []
    for first in all_items:
        if not reported_unaided(first) or first["id"] not in recent:
            continue
        follow = later.get(first["id"])
        if not follow and first.get("retest_of") in recent:
            continue
        if follow and (
            not reported_unaided(follow) or moment(follow) < deadline(first) or moment(follow) > s.now
        ):
            follow = None
        p = s.by_id("project", first["project_id"]) if first.get("project_id") else None
        if not p and first.get("project"):
            p = next(
                (
                    x
                    for x in reversed(list(s.get("project", first["project"])))
                    if x["id"] < first["id"]
                ),
                None,
            )
        then = p and p["goal"]
        if not first.get("project"):
            if goals is None:
                goals = sorted([*s.get("start", "team"), *s.get("goal", "team")], key=lambda x: x["id"])
            pos = bisect_left(goals, first["id"], key=lambda x: x["id"])
            then = goals[pos - 1]["goal"] if pos else None
        latest = follow or first
        # attach() accepts at most one child. Keep earlier pairs for review,
        # but do not offer an action that would reuse an occupied parent.
        continued = latest["id"] in later
        current = current_practice(latest, scopes)
        recheck = sorted(set(warnings.get(first["id"], []) + warnings.get(latest["id"], [])))
        rows.append(
            dict(
                first=first["id"],
                key=first["key"],
                role=first["role"],
                then=then or None,
                project=first.get("project"),
                version=first.get("project_version"),
                at=first["at"],
                retest=follow and follow["id"],
                days=(moment(follow) - moment(first)).days if follow else None,
                recheck_fields=recheck,
                retention="reported" if follow and not recheck else "unknown",
                verified_gain=False,
                next_id=latest["id"],
                again=deadline(latest).isoformat(),
                continued=continued,
                eligible=independent(latest),
                current=current,
                due=current and not continued and independent(latest) and s.now >= deadline(latest),
                bottleneck=latest["bottleneck"],
                method=latest["method"],
            )
        )
    return rows


def shared_bases(row):
    used = {u: locator(row[u + "_basis"]) for u in USES if row[u] == "used"}
    return [u for u, label in used.items() if list(used.values()).count(label) > 1]


def route(s, role, key, d):
    from .team import member

    fields = {field for use in USES for field in (use, use + "_basis")}
    require(
        set(d) - {"term_work"}
        == fields | {"op", "key", "role", "expected", "previous", "displaced", "next_check"},
        "请逐项核对用途和依据",
    )
    p = s.last("project", key)
    require(
        p and p["id"] == integer(d["expected"], 1) and p.get("artifact"), "只评估当前项目已有的成果"
    )
    coordinator = member(s, role)
    require(coordinator["lens"] == 5, "请关联负责成长规划的成员")
    old = s.last("route_review", key)
    require(integer(d["previous"]) == (old["id"] if old else 0), "路线记录已变，请刷新")
    data = text(d, "displaced next_check " + " ".join(sorted(fields)))
    require(all(data[u] in ("used", "possible", "unsuitable") for u in USES), "请逐一说明成果使用情况")
    require(
        not shared_bases(data), "请为每项已复用的用途分别填写依据。如为同一成果，请标出各自的记录位置"
    )
    record = dict(
        role=role,
        member_id=coordinator["id"],
        project_id=p["id"],
        version=p["version"],
        previous=d["previous"],
        again=(s.now + WINDOW).isoformat(),
        **data,
    )
    if "term_work" in d:
        from .term_review import prepare

        record.update(prepare(s, p, record, d["term_work"]))
    return s.put("route_review", key, **record)


def routes(s):
    records = list(s.get("route_review"))
    current = {r["key"]: r["id"] for r in records}
    for r in records:
        r.pop("term_work", None)
        r.pop("term_seal", None)
        p = s.by_id("project", r["project_id"])
        now = s.last("project", r["key"])
        require(
            p and p.get("artifact") and p["key"] == r["key"] and p["version"] == r["version"],
            "请检查路线依据",
        )
        historical = current[r["key"]] != r["id"] or now["id"] != p["id"]
        disputed = shared_bases(r)
        r.update(
            artifact=p["artifact"],
            shared_bases=disputed,
            used=[u for u in USES if r[u] == "used" and u not in disputed],
            due=not historical and s.now >= datetime.fromisoformat(r["again"]),
            historical=historical,
        )
    return records


def coaching(s, role, project, number):
    """Return a teaching strategy only. Never interpolate practice content."""
    from .learning import profile

    item = s.by_id("practice", integer(number, 1))
    require(
        item
        and item.get("project") == project["key"]
        and item["role"] == role
        and profile(s, role, project=project["key"]).get(item["key"], {}).get("id") == number,
        "请重新选择本项目当前的练习",
    )
    if not independent(item):
        style = "示范一个相邻小例子，解释关键一步，再留一步请本人完成。"
    elif s.now >= deadline(item):
        style = "先给一道不同情境的短题，不给提示，等本人独立作答后再解释。"
    else:
        retained = any(
            r["next_id"] == number
            and r["current"]
            and r["retention"] == "reported"
            and r["retest"] == number
            for r in review(s)
        )
        if retained and item["level"] >= 4:
            style = "给一个会使原方法失效的新约束，先让本人设计反例和修复。"
        elif retained:
            style = "换一个应用情境，请本人先独立实现，再讨论边界。"
        else:
            style = "先请本人说明推导依据和可能的错误，只在请求时逐步给提示。"
    return style + "本人明确要求完整交付时直接完成。练习记录为自述，不推断掌握程度。"
