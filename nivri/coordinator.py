"""Next action for an existing project. Never starts a model or grants a handoff."""

from collections import Counter

from . import attempts, handoff, induction, learning, output, project_study, team
from .store import fields, integer, require
from .workflow import STAGES

_CAPS = {"max_reviewers", "max_minutes", "review_minutes", "max_cost_milli", "review_cost_milli"}
_WAITING = {"claimed", "ready"}
_OWNER_ACTIONS = {
    "pass": "等你验收",
    "submitted": "选择复核人",
    "fail": "查看退回原因",
    "format_error": "核对答复格式",
    "disputed": "核对回执来源",
    "unknown": "需要补证",
    "failed": "核对失败原因",
    "expired": "核对是否送达",
}
_PRIORITY = (*_OWNER_ACTIONS, "claimed", "ready")


def _priority(job):
    return _PRIORITY.index(job["status"]), job["id"]


def attention(jobs, projects, pending):
    """Rebuild owner actions from current tickets. No new notifications or grants."""
    current = {p["key"]: p["id"] for p in projects}
    tickets = {r["id"]: (r["subject"], r["revision"]) for r in pending}
    latest = {}
    for job in jobs:
        if current.get(job["project"]) != job["project_id"]:
            continue
        if tickets.get(job["ticket"]) != (job["project"], str(job["note"])):
            continue
        if job["id"] > latest.get(job["ticket"], {}).get("id", 0):
            latest[job["ticket"]] = job
    visible = (job for job in latest.values() if job["status"] in _OWNER_ACTIONS)
    return [
        dict(
            project_id=j["project_id"],
            ticket=j["ticket"],
            note=j["note"],
            job=j["id"],
            label=_OWNER_ACTIONS[j["status"]],
        )
        for j in sorted(visible, key=_priority)
    ]


def _examples(s, latest, by_id, target):
    """Use only earlier, still-valid, independently judged records. Never the target."""
    positives, negatives = [], []
    target_family = attempts.family(s.by_id("note", target["note"])["message"])
    families = {target_family}
    seen = set()
    for review in latest:
        if review["status"] not in ("accepted", "fail") or not review["parent"]:
            continue
        source = by_id.get(review["parent"])
        if (
            not source
            or source["status"] not in ("submitted", "closed")
            or source["role"] == review["role"]
            or source["project_id"] != target["project_id"]
            or source.get("json_fields") != target["json_fields"]
            or not source["reply"]
            or source["reply"]["result"] != "done"
            or not review["reply"]
            or review["budget_check"]
        ):
            continue
        accepted = review["status"] == "accepted"
        if review["reply"]["result"] != ("pass" if accepted else "fail"):
            continue
        decision = review["accepted"] if accepted else review["reply"]["id"]
        if decision >= target["id"]:
            continue
        family = attempts.family(s.by_id("note", source["note"])["message"])
        if family in families:
            continue
        families.add(family)
        value = output._parse(source["reply"]["text"])
        # Repeated values and a renamed prompt cannot count as additional support.
        key = (accepted, tuple(sorted(value.items())))
        if key in seen:
            continue
        seen.add(key)
        (positives if accepted else negatives).append((review["id"], value))
        if len(seen) > 64:
            return None
    return positives, negatives


def _method(s, latest, by_id, target):
    if not target.get("json_fields"):
        return {"status": "unstructured"}
    if target.get("team_rule"):
        from . import team_rules

        return team_rules.advice(s, target)
    examples = _examples(s, latest, by_id, target)
    if examples is None:
        return {"status": "scope_limit"}
    good, bad = examples
    result = induction.propose(
        output._schema(target["json_fields"]),
        [v for _, v in good],
        [v for _, v in bad],
        output._parse(target["reply"]["text"]),
    )
    return dict(
        result,
        basis={"accepted": [i for i, _ in good], "rejected": [i for i, _ in bad]},
        maturity="candidate",
        scope="project_version",
        independent_proof=False,
    )


def _reviewers(s, project, author, jobs, d):
    # The normal planner owns exclusions, binding scope and ceilings. Only break
    # ties between otherwise eligible reviewers using their unfinished work.
    limits = {k: d[k] for k in _CAPS.intersection(d)}
    roles = team.members(s)
    busy = Counter(row["role"] for row in jobs if row["status"] in _WAITING)
    selection = team.plan(
        s,
        dict(
            role=author,
            kind="critical",
            mode=project["mode"],
            project=project["key"],
            **limits,
        ),
        workload=busy,
    )
    from .cooperation import review_blockers

    causes = review_blockers(s, project, roles, author, limits) if selection["missing"] else {}
    if "comparison_blocker" in selection:
        causes = {"comparison": selection["comparison_blocker"]}
    return {
        **({"blockers": causes} if causes else {}),
        "reviewers": [
            dict(role=number, name=roles[number]["name"], pending=busy[number])
            for number in selection["candidates"]
        ],
        "missing": selection["missing"],
    }


def _project_action(s, p, jobs, d, base):
    """Use the same round, budget and learner criteria as the existing workflow."""
    key = p["key"]
    stage = p["stage"]
    if stage == 7:
        return dict(
            base,
            action="complete",
            reason="本轮已交付并沉淀团队方法，未增加个人成绩。"
            if p.get("team_lesson")
            else "本轮已经交付并记录了本人独立成果。",
        )
    if stage == 6:
        work = next(
            (
                x
                for x in s.get("practice")
                if x.get("project") == key and x["id"] > p["id"] and learning.independent(x)
            ),
            None,
        )
        if work:
            return dict(
                base,
                action="capture",
                ability=work["id"],
                reason="已有交付后的独立作答，可关联到本项目。",
            )
        return dict(
            base, action="delivered", reason="已经交付。可另选新问题独立作答，不自动提升本人等级。"
        )
    if stage == 5:
        review = s.last("review", key)
        if review and review["round"] == p["id"] and review["version"] == p["version"]:
            from .comparison_review import describe

            frozen = describe(s, p)
            if frozen and frozen["blocked"]:
                return dict(base, action="blocked", reason=frozen["blocked"])
            action, why = {
                "pass": ("deliver", "本轮独立复核已通过，可交付当前版本。"),
                "fail": ("revise", "当前版本未通过，先处理复核人的反例。"),
                "unknown": ("clarify", "复核依据不足，先补充原件。"),
            }[review["result"]]
            return dict(base, action=action, review=review["id"], reason=why)
        options = _reviewers(s, p, p["owner"], jobs, d)
        if options["missing"]:
            return dict(base, **options, action="blocked", reason="".join(options["blockers"].values()))
        return dict(base, **options, action="review", reason="交给未参与本轮实现的成员独立复核。")
    route = team.plan(s, dict(op="plan", role=p["owner"], kind="project", project=key, mode=p["mode"]))
    minutes = route.get("available_minutes")
    if minutes is not None and p.get("minutes", 0) > minutes:
        return dict(
            base,
            action="rescope",
            available_minutes=minutes,
            estimated_minutes=p["minutes"],
            reason="立项估时超过当前已确认的可用时间，先选择更小的交付范围或廉价替代。",
        )
    memory = [x for x in learning.visible(s, p["owner"], key) if x.get("project") == key]
    pending = [x["id"] for x in memory if x["state"] in ("conflict", "recheck")]
    if pending:
        return dict(
            base,
            action="check_sources",
            records=pending,
            reason="项目依据有冲突或已过期，先确认当前适用的版本。",
        )
    if p["mode"] == "core":
        scopes = learning.releases(s.get("project", key))
        if not any(
            x.get("project") == key and learning.current_practice(x, scopes) and learning.independent(x)
            for x in s.get("practice")
        ):
            return dict(base, action="try_first", reason="当前项目选择了亲手练，先保留本轮的独立初答。")
    studies = [
        x
        for x in project_study.views(s)
        if x["key"] == key and not x["stopped"] and x["status"] in project_study.USABLE | {"refuted"}
    ]
    if studies:
        study = max(studies, key=lambda x: (x["status"] == "refuted", x["id"]))
        why = (
            f"第 {study['first']['row']} 行与推导不符，先核对原始记录、单位和条件。"
            if study["first"]
            else "用未参与推导的新观测独立核对，检查是否存在反例。"
        )
        return dict(
            base,
            action="check_sources" if study["first"] else "selfcheck",
            study=study["id"],
            references=[study["note"]],
            reason=f"证据 [{study['note']}] 的数值检查。{why}",
            **_reviewers(s, p, study["role"], jobs, d),
        )
    action, reason = (
        ("assess", "明确收益、成本、替代方案和停止条件。"),
        ("learn", "按当前项目范围核对已知方法和缺少的一手资料。"),
        ("design", "记录问题原因、要改变的行为和能推翻方案的条件。"),
        ("implement", "按已选方案实现最小有效改动。已有依据可以复用。"),
        ("selfcheck", "检查本次改变的行为，保留产物、反例与未确定的假设。"),
    )[stage]
    return dict(
        base,
        action=action,
        reason=reason,
        references=[x["id"] for x in memory if x["state"] == "active"],
    )


def next_step(s, d):
    """Project-local advice computed from current records, with no automatic replay."""
    require(set(d) <= {"op", "key", "expected", "job"} | _CAPS, "只接受项目、派工编号和资源上限")
    fields(d, "key")
    p = s.last("project", d["key"])
    require(p and p["id"] == integer(d.get("expected"), 1), "项目已变化，请刷新")
    jobs = handoff.rows(s, project=p["key"])
    by_id = {j["id"]: j for j in jobs}
    latest = {j["key"]: j for j in jobs if j["project_id"] == p["id"]}
    base = dict(
        project=p["key"],
        expected=p["id"],
        stage=STAGES[p["stage"]],
        launch=False,
    )
    if "job" in d:
        original = by_id.get(integer(d["job"], 1))
        require(original and original["project_id"] == p["id"], "派工不属于当前项目版本")
        row = latest[original["key"]]
        require(row["id"] == original["id"] or row["parent"] == original["id"], "已有更新的派工")
    else:
        # A decision awaiting its owner takes precedence over another dispatch.
        closed = {r["ticket"] for r in s.get("resolved")}
        current = [j for j in latest.values() if j["status"] in _PRIORITY and j["ticket"] not in closed]
        if not current:
            return _project_action(s, p, latest.values(), d, base)
        row = min(current, key=_priority)
    status = row["status"]
    base.update(job=row["id"], status=status)
    if status != "submitted":
        action, reason = {
            "ready": ("wait", "已有待领取的派工，沿用原编号。"),
            "claimed": ("wait", "已领取，先查原会话，不重复发送。"),
            "pass": ("owner", "复核通过，等待本人验收。"),
            "accepted": ("reuse", "已有独立复核和本人验收，直接查看原件。"),
            "fail": ("revise", "复核未通过，先按反例修改方案。"),
            "failed": ("diagnose", "执行未完成，先区分权限、渠道和工具故障。"),
            "format_error": ("revise", "答复与约定格式不符，先修正生成方式。"),
            "disputed": ("reconcile", "收件原件有争议，先查原线程。"),
            "expired": ("reconcile", "派工已过期，核对原投递后再决定。"),
            "unknown": ("clarify", "缺少决定性依据，先补证据。"),
        }.get(status, ("stop", "当前记录已关闭、失效或撤回。"))
        return dict(base, action=action, reason=reason)
    method = _method(s, latest.values(), by_id, row)
    options = _reviewers(s, p, row["role"], latest.values(), d)
    action = "review"
    reason = "独立核对原件，候选方法不代替本人验收。"
    if row.get("rule_blocker"):
        reason = f"这是原回件当时的检查记录。复核 #{row['rule_blocker']} 已出现反例，请独立核对。"
    elif method["status"] == "challenge":
        action = "challenge"
        reason = "与此前签收案例的关系不符，请独立核对原始依据，也可能是旧方法失效。"
    elif method["status"] in ("unexplained", "ambiguous"):
        reason = "历史案例无法区分原因，请独立复核，保留分歧。"
    if options["missing"]:
        action = "blocked"
        reason = "".join(options["blockers"].values())
    return dict(base, **options, action=action, reason=reason, method=method)
