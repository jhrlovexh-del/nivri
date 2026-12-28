"""Versioned memory, practice evidence and reversible learning decisions."""

from datetime import datetime, timedelta

from . import provenance
from .store import fields, integer, require

LAYERS = ("identity", "user", "project", "knowledge", "experience", "skill")
LEVELS = ("未接触", "识别用途", "独立解释", "跟做", "独立实现与排错", "改进并教学")
CADENCE = {"daily": 1, "weekly": 7, "monthly": 30, "term": 180}
PROMPTS = {
    "daily": "核对重要变化、临近窗口和过期事实。无新证据保持安静。",
    "weekly": "选一次错误或重复，定位根因，补反例题；复测最容易忘的知识。",
    "monthly": "检查角色遗漏、工具替代、重复步骤与技能退化。身份、模型和费用调整交本人决定。",
    "term": "用本人作品、课程压力与目标复核路线。说明应停、应保留和应新试的一件事。",
}


def text(d, names):
    fields(d, names)
    return {k: d[k].strip() for k in names.split()}


def release_changes(projects):
    """Yield the first event of each uninterrupted project version, including returns."""
    versions = {}
    for p in projects:
        key = p["key"]
        if key not in versions or versions[key] != p["version"]:
            versions[key] = p["version"]
            yield p


def releases(projects):
    """Version and first event of each project's uninterrupted run."""
    return {p["key"]: (p["version"], p["id"]) for p in release_changes(projects)}


def _current_release(s, key):
    return releases(s.get("project", key)).get(key, (None, 0))


def current_practice(row, scopes):
    project = row.get("project")
    if project is None:
        return True
    version, start = scopes.get(project, (None, 0))
    return bool(start and row.get("project_version") == version and row["id"] > start)


def current(s, role):
    items = {e["id"]: e for e in s.get("remember")}
    for e in s.get("retire"):
        if e["target"] in items:
            item = items[e["target"]]
            item["inactive"] = e["why"] if item["role"] == role else "已停用"
    groups = {}
    for v in items.values():
        if v["role"] != role and not v["shared"]:
            continue
        v["state"] = (
            "archived"
            if "inactive" in v
            else ("recheck" if datetime.fromisoformat(v["until"]) <= s.now else "active")
        )
    shown = [v for v in items.values() if "state" in v]
    # A time allowance belongs to the release confirmed by the owner.
    versions = {}
    for item in shown:
        if item["layer"] == "user" and item.get("project") and item["state"] == "active":
            key = item["project"]
            if key not in versions:
                versions[key] = _current_release(s, key)
            version, start = versions[key]
            if not version or item.get("version") != version:
                item["state"] = "recheck"
            elif item["id"] < start:
                item.update(state="recheck", version_returned=True)
    provenance.check_links(s, shown)
    for v in shown:
        if v["state"] == "active":
            groups.setdefault((v["layer"], v["key"], v["scope"], v.get("project")), []).append(v)
    for group in groups.values():
        if len({v["fact"] for v in group}) > 1:
            for v in group:
                v["state"] = "conflict"
        else:
            for v in group:
                if "conflict_with" in v:
                    v["state"] = "recheck"
    return shown


def visible(s, role, project=None):
    """Project-bound personal facts need an explicit matching project."""
    return [v for v in current(s, role) if "project" not in v or v["project"] == project]


def memory(s, role, k, op, d):
    if op == "recall":
        if d.get("hygiene") is True:
            from .memory_hygiene import recall

            return recall(
                s,
                role,
                key=k,
                project=d.get("project"),
                history=d.get("history") is True,
                recorded_at=d.get("recorded_at"),
                valid_at=d.get("valid_at"),
            )
        view = [v for v in visible(s, role, d.get("project")) if not k or v["key"] == k]
        return {
            "usable": [v for v in view if v["state"] == "active"],
            "verify": [v for v in view if v["state"] in ("conflict", "recheck")],
            "archive": [v for v in view if v["state"] == "archived"]
            if d.get("history") is True
            else [],
        }
    change = prepare_memory(s, role, k, op, d, s.now)
    require((change["after"] or change["before"])["layer"] != "user", "请在工作台预览并由本人确认")
    if "valid_at" in d:
        from .memory_hygiene import effective_date

        require(
            op == "remember" and change["after"]["layer"] in ("project", "knowledge", "experience"),
            "仅事实和经验可提供生效日期。",
        )
        change["after"]["valid_at"] = effective_date(d["valid_at"], s.now)
    return apply_memory(s, role, k, change)


def prepare_memory(s, role, k, op, d, issued):
    """Validate the complete change without retiring the previous version."""
    old = d.get("replaces")
    prev = why = None
    if op == "retire" or old is not None:
        integer(old, 1)
        prev = next((v for v in current(s, role) if v["id"] == old), None)
        require(
            prev and prev["key"] == k and prev["role"] == role and prev["state"] != "archived",
            "not an active owned record",
        )
        why = text(d, "why")["why"]
        if op == "retire":
            return dict(before=prev, after=None, why=why)
        require((prev["layer"], prev["scope"]) == (d["layer"], d["scope"].strip()), "scope changed")
    data = text(d, "layer scope fact source confidence recheck")
    require(
        data["layer"] in LAYERS and data["confidence"] in ("low", "medium", "high"), "layer/confidence"
    )
    shared = d.get("shared", False)
    require(type(shared) is bool, "shared must be a boolean")
    if data["layer"] in ("identity", "user") or shared:
        data.update(text(d, "authority"))
    if data["layer"] == "experience":
        data.update(text(d, "cause correction regression"))
    if data["layer"] == "knowledge":
        data.update(text(d, "version limitation"))
    provenance.bind(s, d, prev, data)
    ttl = integer(d["days"], 1, 730)
    data.update(shared=shared, until=(issued + timedelta(days=ttl)).isoformat(), replaces=old)
    return dict(before=prev, after=data, why=why)


def apply_memory(s, role, k, change):
    if not change["before"]:
        return s.put("remember", k, role=role, **change["after"])
    # A caller can catch a validation error inside a longer transaction.
    # Never leave the first half of a correction in that transaction.
    s.conn.execute("SAVEPOINT replace_memory")
    try:
        receipt = s.put("retire", k, role=role, target=change["before"]["id"], why=change["why"])
        if change["after"]:
            receipt = s.put("remember", k, role=role, **change["after"])
    except BaseException:
        s.conn.execute("ROLLBACK TO replace_memory")
        raise
    finally:
        s.conn.execute("RELEASE replace_memory")
    return receipt


def practice(s, role, k, d):
    level = integer(d["level"], 0, 5)
    data = text(d, "exercise proof help bottleneck method")
    require(d["actor"] == "human", "AI output is not learner evidence")
    if level == 2:
        require(data["help"] == "none", "独立解释必须无提示")
    if level >= 4:
        require(data["help"] == "none", "independent attempt required")
        data.update(text(d, "counterexample fix"))
    if level == 5:
        data.update(text(d, "improvement teaching"))
    from .growth import attach

    attach(s, role, k, d, data, level)
    days = integer(d.get("days", 7), 1, 365)
    return s.put(
        "practice",
        k,
        role=role,
        project=d.get("project"),
        level=level,
        again=(s.now + timedelta(days=days)).isoformat(),
        **data,
    )


def reported_unaided(item):
    # L3 is a walkthrough, not a stronger form of L2.
    return bool(item and item.get("level") in (2, 4, 5) and item.get("help") == "none")


def independent(item):
    return reported_unaided(item) and all(
        item.get(k, "").replace("\u00ad", "").strip() for k in ("exercise", "proof")
    )


def due_practices(s):
    """One current exercise per member, project and name. Keep global work separate."""
    versions = releases(s.get("project"))
    return due_by_scope(s.now, versions, s.get("practice"))


def due_by_scope(now, versions, items):
    latest = {}
    for row in items:
        project = row.get("project")
        if not current_practice(row, versions):
            continue
        latest[row["role"], project, row["key"]] = row
    return [row for row in latest.values() if datetime.fromisoformat(row["again"]) <= now]


def profile(s, role, *, project=...):
    return practice_view(s, role, project)[0]


def practice_view(s, role, project, items=None):
    """Resolve the profile and its hidden reminder references in one pass."""
    # An omitted scope is the owner's review across projects, not member context.
    scopes = releases(s.get("project", project)) if isinstance(project, str) else {}
    latest = {}
    specific = {}
    references = set()
    for row in s.get("practice") if items is None else items:
        if row["role"] != role:
            continue
        references.add(("practice." + row["key"], str(row["id"])))
        if project is ... or not row.get("project"):
            latest[row["key"]] = row
        elif row["project"] == project and current_practice(row, scopes):
            specific[row["key"]] = row
    # Compare recency within each scope. A later general example cannot
    # silently override a method recorded for this release.
    latest.update(specific)
    for item in latest.values():
        item["meaning"] = LEVELS[item["level"]]
        item["review_due"] = datetime.fromisoformat(item["again"]) <= s.now
        references.discard(("practice." + item["key"], str(item["id"])))
    return latest, references


def claim_conflicts(receipts):
    """Return positions only. Never infer cross-field equality or rewrite an old claim."""
    from .evidence import locator

    if not isinstance(receipts, list) or not 2 <= len(receipts) <= 10:
        return [{"field": "unknown"}]
    collisions = []
    for field in ("task", "evidence"):
        first = {}
        for position, r in enumerate(receipts, 1):
            if not isinstance(r, dict) or not isinstance(r.get(field), str) or not r[field].strip():
                return [{"field": "unknown"}]
            token = locator(r[field])
            if token in first:
                collisions.append(dict(field=field, first=first[token], again=position))
            else:
                first[token] = position
    return collisions


def flag_claims(items):
    for row in items:
        if row["stage"] == 4 and (issues := claim_conflicts(row.get("receipts"))):
            row["claim_conflicts"] = issues


def skill(s, role, k, d):
    """Declarations only. Verification is derived separately from the local checker."""
    prev = next((e for e in reversed(list(s.get("skill", k))) if e["role"] == role), None)
    if prev:
        require(prev["role"] == role, "different maintainer")
    n = integer(d["stage"], 0, 4)
    data = text(d, "version proof")
    if not prev or prev["version"] != data["version"]:
        require(n == 0, "start each version at S0")
    else:
        require(n <= prev["stage"] + 1, "no skipping maturity stages")
        if n < prev["stage"]:
            data.update(text(d, "reason"))
    if n == 1:
        data.update(text(d, "method"))
    if n == 2:
        data.update(text(d, "procedure limits"))
    if n == 3:
        data.update(text(d, "tool tests rollback"))
        require(d.get("passed") is True, "tool test failed")
        data["passed"] = True
    if n == 4:
        receipts = d["receipts"]
        require(type(receipts) is list and 2 <= len(receipts) <= 10, "two field uses required")
        data["receipts"] = [text(row, "task evidence") for row in receipts]
        require(not claim_conflicts(data["receipts"]), "distinct field receipts required")
        require(
            all(r.get("real") is True and r.get("passed") is True for r in receipts),
            "real, successful use required",
        )
        for receipt in data["receipts"]:
            receipt.update(real=True, passed=True)
    require(
        not ({"verified_stage", "reported_stage", "verification", "run"} & d.keys()),
        "不能自行指定核验结果",
    )
    return s.put("skill", k, role=role, stage=n, **data) | dict(
        reported_stage=n, verified_stage=None, verification="declared"
    )


def _failed_cases(d, key, count, size):
    if key not in d:
        return None if count else []
    values = d[key]
    require(
        isinstance(values, list)
        and len(values) == count
        and all(type(i) is int and 1 <= i <= size for i in values)
        and len(set(values)) == count,
        "错项须按同一批样本从 1 编号，不重复、不超范围，数量与错误数一致",
    )
    return sorted(values)


def paired_failures(d, a, b, n):
    before = _failed_cases(d, "old_failed_cases", a, n)
    after = _failed_cases(d, "new_failed_cases", b, n)
    added = None
    if not b:
        added = []
    elif before is not None and after is not None:
        added = sorted(set(after).difference(before))
    return dict(old_failed_cases=before, new_failed_cases=after, added_failures=added)


def experiment_view(row):
    """Keep historical decisions intact while applying the paired safeguard."""
    if not row.get("new_errors"):
        return row
    if row.get("old_failed_cases") is None or row.get("new_failed_cases") is None:
        return row | {
            "missing_positions": True,
            "recorded_decision": row["decision"],
            "decision": "hold" if row["decision"] == "pilot" else row["decision"],
        }
    return row


def experiment(s, role, k, d):
    """Smaller time and error counts are better. Proposals never trigger installation."""
    data = text(d, "candidate baseline sample metric source risk rollback")
    old = integer(d["old_ms"], 1)
    new = integer(d["new_ms"], 1)
    a = integer(d["old_errors"])
    b = integer(d["new_errors"])
    n = integer(d["cases"], 1)
    require(max(a, b) <= n, "errors exceed cases")
    pairing = paired_failures(d, a, b, n)
    added = pairing["added_failures"]
    safe = d.get("safe") is True
    disposition = "hold"
    if b > a or not safe or added:
        disposition = "reject"
    elif added is not None and n >= 3 and new <= old and (b < a or new < old):
        disposition = "pilot"
    receipt = s.put(
        "experiment",
        k,
        role=role,
        decision=disposition,
        cases=n,
        old_ms=old,
        new_ms=new,
        old_errors=a,
        new_errors=b,
        safe=safe,
        **pairing,
        **data,
    )
    return receipt | {"decision": disposition, "added_failures": added}


def due(s, role):
    out = []
    for period, days in CADENCE.items():
        prev = s.last("reflect", f"{role}.{period}") or s.last("start", "team")
        if not prev or s.now >= datetime.fromisoformat(prev["at"]) + timedelta(days=days):
            out.append({"period": period, "prompt": PROMPTS[period]})
    return out


def reflect(s, role, d):
    period = d["period"]
    require(period in CADENCE, "period")
    data = text(d, "observation evidence next_check")
    if period != "daily":
        data.update(text(d, "gap change test"))
    return s.put("reflect", f"{role}.{period}", role=role, **data)


def outcome(s, role, k, d):
    from .allocation import latest_notes

    entry = integer(d["entry"], 1)
    source = next((x for x in s.get("explore", k) if x["id"] == entry and x["role"] == role), None)
    require(source, "探索与成员不符")
    if "source_revision" in d:
        revision = max(
            row["id"]
            for kind in ("explore", "explore_note")
            for row in s.get(kind, k)
            if row["source"] == source["source"]
        )
        require(
            integer(d["source_revision"], 1) == revision,
            "同一来源的观察已变化，请刷新后重新核对版本",
        )
    if "previous" in d:
        previous = integer(d["previous"])
        latest_result = next(
            (r for r in reversed(list(s.get("outcome", k))) if r["entry"] == entry), None
        )
        require(
            previous == (latest_result["id"] if latest_result else 0), "核对结果已更新，请刷新后再提交"
        )
    latest = latest_notes(s, k).get(entry)
    reviewed = d.get("reviewed_note")
    require(
        (reviewed is None or type(reviewed) is int) and reviewed == latest,
        "补充观察已更新，请刷新并核对原文后再提交",
    )
    require(type(d["used"]) is bool, "used")
    extra = {}
    if "decision" in d:
        from .discovery_impact import decision

        extra["decision"] = decision(s, source, d)
    return s.put(
        "outcome",
        k,
        entry=entry,
        role=role,
        lane=source["lane"],
        **({"reviewed_note": latest} if latest is not None else {}),
        minutes=integer(d["spent"], 1),
        used=d["used"],
        **extra,
        **text(d, "proof"),
    )


def balance(s):
    from .allocation import assess

    return assess(s)
