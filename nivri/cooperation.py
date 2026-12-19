"""Read-only evidence for owner decisions. Never creates members or starts work."""

from collections import Counter

from . import profiles, response_evidence
from .evidence import locator
from .learning import paired_failures, text
from .store import digest, integer, require


def eligible(s, person, project):
    binding = profiles.route(s, person)
    if binding["mode"] == "legacy":
        return True  # A manual suggestion only.
    return bool(project and binding["mode"] == "adapter" and binding["project_id"] == project["id"])


def capacity(d, count):
    cap = min(integer(d.get("max_reviewers", count)), count)
    estimates = {}
    for unit in ("minutes", "cost_milli"):
        limit, per = "max_" + unit, "review_" + unit
        if limit in d or per in d:
            require(limit in d and per in d, "请同时填写总上限和每人预估投入")
            total = integer(d[limit])
            estimate = integer(d[per], 1 if unit == "minutes" else 0)
            if estimate:
                cap = min(cap, total // estimate)
            estimates["estimated_" + unit] = estimate
    return cap, estimates


def gaps(s, projects, members):
    missing = []
    for p in projects:
        if p["stage"] >= 6:
            continue
        excluded = {p["owner"], *p["contributors"]}
        if not any(n not in excluded and eligible(s, m, p) for n, m in members.items()):
            missing.append(p["key"])
    if not missing:
        return []
    return [
        dict(
            projects=missing,
            missing=1,
            launch=False,
            recurring=len(missing) > 1,
            alternatives=[
                "先调整后续任务分工，已参加实现的人仍不能自签。",
                "整理核验步骤，评估现有成员补学所需时间。",
                "暂缓交付，另估临时复核的费用和资料范围。未授权不外发。",
                "仅在缺口持续且其他方案成本更高时，再由本人评估增加成员。",
            ],
        )
    ]


def pressure(answers, decision, meeting):
    similar, contrasts = response_evidence.compare(answers)
    backends = {}
    for a in answers:
        if a.get("configuration"):
            backends.setdefault(a["configuration"], []).append(a["role"])
    return dict(
        same_evidence=similar,
        shared_links=response_evidence.shared_links(answers),
        differences=contrasts,
        source_matches=response_evidence.shared(answers, meeting),
        same_backend=[r for r in backends.values() if len(r) > 1],
        counterexamples=[
            dict(role=a["role"], test=a["falsifier"], unknown=a["unknowns"]) for a in answers
        ],
        alternative="先用最小样本检验推翻条件。若关键风险仍未知，保留暂缓选项。",
        decided=bool(decision),
    )


def checks(s, jobs, lessons):
    by_id = {x["id"]: x for x in jobs}
    counts = Counter()
    costs = {}
    # Store.get yields oldest first. Count even superseded locators as spent.
    for record in s.get("reuse_cost"):
        counts[locator(record["proof"])] += 1
        costs[record["key"]] = record
    approvals = {x["parent"]: x for x in jobs if x["parent"] and x["status"] == "accepted"}
    out = []
    for hint in lessons:
        source = by_id[hint["source"]]
        if source["parent"]:
            continue
        for pair in hint["pairs"]:
            if pair["after"] != "accepted" or pair["trial"] not in approvals:
                continue
            trial = by_id[pair["trial"]]
            review = approvals[trial["id"]]
            if (
                source["role"] in (trial["role"], review["role"])
                or source["id"] >= pair["control"]
                or trial["project_id"] != source["project_id"]
            ):
                continue
            a, b = (s.by_id("member", x["member_id"])["lens"] for x in (source, trial))
            if a == b:
                continue
            item = dict(
                source=source["id"],
                from_role=source["role"],
                to_role=trial["role"],
                project=trial["project"],
                project_id=trial["project_id"],
                control=pair["control"],
                trial=trial["id"],
                before=pair["before"],
                review=review["id"],
                net_minutes=None,
                improvement=None,
                verified_transfer=False,
            )
            cost = costs.get(str(trial["id"]))
            if cost and cost["context"] == digest(item):
                if counts[locator(cost["proof"])] > 1:
                    item.update(cost=cost, disputed=True)
                    out.append(item)
                    continue
                delta = cost["minutes_before"] - cost["minutes_after"] - cost["adaptation"]
                after = cost["errors_after"]
                missing = 0 < after <= cost["errors_before"] and cost.get("added_failures") is None
                improved = False
                if delta > 0 and after <= cost["errors_before"]:
                    improved = None if missing else not cost.get("added_failures")
                item.update(
                    net_minutes=delta, improvement=improved, missing_positions=missing, cost=cost
                )
            out.append(item)
    return out


def measure(s, d):
    from . import evolution, handoff

    fields = {"minutes_before", "minutes_after", "adaptation", "errors_before", "errors_after"}
    required = fields | {"op", "key", "role", "trial", "control", "proof", "limits"}
    detailed = {"cases", "old_failed_cases", "new_failed_cases"}
    require(
        set(d) in (required, required | detailed),
        "请核对成本字段",
    )
    values = {k: integer(d[k]) for k in fields}
    if "cases" in d:
        n = integer(d["cases"], 1)
        values.update(cases=n, **paired_failures(d, values["errors_before"], values["errors_after"], n))
    trial = integer(d["trial"], 1)
    control = integer(d["control"], 1)
    jobs = handoff.rows(s)
    related = checks(s, jobs, evolution.lessons(s, jobs))
    match = next(
        (
            x
            for x in related
            if x["project"] == d["key"]
            and x["to_role"] == d["role"]
            and x["trial"] == trial
            and x["control"] == control
        ),
        None,
    )
    require(match and not s.last("reuse_cost", str(trial)), "对照、独立复核或验收已变，或已经登记")
    data = text(d, "proof limits")
    key = locator(data["proof"])
    require(
        not any(locator(c["proof"]) == key for c in s.get("reuse_cost")),
        "此计时依据已用于其他试验，请核对独立记录",
    )
    return s.put(
        "reuse_cost",
        str(trial),
        context=digest(match),
        role=d["role"],
        control=control,
        **values,
        **data,
    )
