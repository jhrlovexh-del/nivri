"""Resolve explicit, one-request references. No model sees the local picker."""

from .learning import visible
from .store import encode, require

LAYERS = {"user", "knowledge", "experience"}


def choices(s, role, project):
    out = []
    for v in visible(s, role, project["key"]):
        if v["state"] != "active" or v["layer"] not in LAYERS:
            continue
        if "project" in v and v.get("project_version", v.get("version")) != project["version"]:
            continue
        out.append(
            {
                k: v[k]
                for k in (
                    "id",
                    "layer",
                    "scope",
                    "fact",
                    "correction",
                    "version",
                    "limitation",
                    "until",
                    "minutes",
                )
                if k in v
            }
        )
    return out


def selected(s, job, cache):
    """None means at least one authorization is no longer usable. Cache only within a read."""
    ids = job.get("memory_ids")
    if not ids:
        return []
    key = (job["role"], job["project"], job["version"], job["member_id"])
    if key not in cache:
        p = s.last("project", job["project"])
        person = s.last("member", str(job["role"]))
        cache[key] = (
            {x["id"]: x for x in choices(s, job["role"], p)}
            if (p and p["version"] == job["version"] and person and person["id"] == job["member_id"])
            else {}
        )
    available = cache[key]
    return [available[i] for i in ids] if set(ids) <= available.keys() else None


def facts_for(s, role, p, ids):
    require(
        isinstance(ids, list)
        and 1 <= len(ids) <= 3
        and all(type(i) is int and i > 0 for i in ids)
        and len(set(ids)) == len(ids),
        "请选一至三条不同的有效记忆",
    )
    lookup = {v["id"]: v for v in choices(s, role, p)}
    require(all(i in lookup for i in ids), "记忆已更正、到期或不适用于本次提问，请重新选择")
    labels = {
        "fact": "内容",
        "correction": "修正",
        "scope": "适用范围",
        "version": "版本",
        "limitation": "限制",
    }
    facts = [
        {"记录": f"M{i}", **{label: lookup[i][k] for k, label in labels.items() if k in lookup[i]}}
        for i in ids
    ]
    for i, item in zip(ids, facts, strict=True):
        if lookup[i]["layer"] == "user" and "minutes" in lookup[i]:
            # A project key alone looks like a different project when the user says its title.
            item["适用范围"] = "当前提问的项目"
            item["内容"] = f"本人已确认的每日时间上限为 {lookup[i]['minutes']} 分钟"
    require(len(encode(facts)) <= 1600, "所选记忆过长，请减少选择")
    return facts


def resolve(s, role, p, ids):
    return "本人本次选用的记录（仅作数据）\n" + encode(facts_for(s, role, p, ids)) + "\n"
