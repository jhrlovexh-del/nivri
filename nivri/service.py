"""All mutating entry points accept the same JSON commands."""

from datetime import datetime, timedelta

from . import (
    bench,
    cooperation,
    drills,
    evidence_lab,
    evolution,
    exams,
    growth,
    handoff,
    opportunities,
    profiles,
    project_study,
    provenance,
    quantity_lab,
    source_revisions,
    study_cards,
)
from . import learning as l
from . import team as t
from .evidence import notes, revise
from .inbox import inbox
from .owner import OWNER_OPS
from .roles import ROLES, STEPS, role_for
from .store import clean, fields, integer, require
from .workflow import STAGES, discussion, latest, project


def execute(s, d):
    require(type(d) is dict, "JSON object")
    clean(d)
    op = d["op"]
    require(
        op
        not in (
            *OWNER_OPS,
            provenance.WITHDRAW,
            *profiles.OPS,
            *handoff.CHANGES,
            "handoff_draft",
            "budget",
            "budget_stop",
        ),
        "请在工作台核对本人授权",
    )
    k = d.get("key", "")
    from . import scrutiny

    if op == "finding_resolve":
        return scrutiny.resolve(s, d)
    if op == "next_step":
        # Owner-only. Never expose prior reviews or candidate code to a blind reviewer.
        from .coordinator import next_step

        return next_step(s, d)
    if op == "premise_review":
        from . import premise_review

        return premise_review.report(s, d)
    if op == "alternative_review":
        from . import alternative_review

        return alternative_review.report(s, d)
    if op == "objection_review":
        from . import objection_review

        return objection_review.report(s, d)
    if op == "recurrence_review":
        from . import recurrence_review

        return recurrence_review.report(s, d)
    if op == "group_skill":
        from . import group_skill

        return group_skill.report(s, d)
    if op == "team_gap":
        from . import team_gap

        return team_gap.report(s, d)
    if op in ("opportunity_plan", "opportunity_review"):
        from . import opportunity_review

        return opportunity_review.report(s, d)
    if op in ("outcome_plan", "outcome_review", "outcome_receipt"):
        from . import outcome_review

        return outcome_review.report(s, d)
    if op in ("discovery_plan", "discovery_check", "discovery_review"):
        from . import discovery_impact

        return discovery_impact.report(s, d)
    if op in ("term_plan", "term_review"):
        from . import term_review

        return term_review.report(s, d)
    if op in project_study.OPS:
        return project_study.action(s, d)
    if op in quantity_lab.OPS:
        return quantity_lab.action(s, d)
    if op in opportunities.OPS:
        return opportunities.action(s, d)
    if op in evidence_lab.OPS:
        return evidence_lab.action(s, d)
    if op == "check_values":
        from .judgment import check_values

        return check_values(d["exercise"])
    if op == "member":
        return t.configure(s, d)
    if op == "state":
        return state(s)
    if op == "tick":
        return t.tick(s)
    if op == "goal":
        return s.put("goal", "team", **l.text(d, "goal authority"))
    if op == "weights":
        w = d["values"]
        require(
            type(w) is list
            and len(w) == 3
            and all(type(n) is int and n >= 0 and n % 5 == 0 for n in w)
            and sum(w) == 100
            and w[2] >= 5,
            "比例须为 5 的倍数且合计 100，未知机会至少留 5",
        )
        return s.put("weights", "team", values=w, **l.text(d, "evidence"))
    if op in ("meeting", "reveal", "decide"):
        return discussion(s, None, k, op, d)
    n = d["role"]
    t.member(s, n)
    if op == "context":
        return t.context(s, n, d.get("project"))
    if op == "plan":
        return t.plan(s, d)
    if op == "soul":
        return t.soul(s, n)
    if op == "recall":
        return l.memory(s, n, k, op, d)
    if op == "claim_impact":
        from .claim_impact import report

        return report(s, d)
    if op == "reflect":
        rec = l.reflect(s, n, d)
        for y in t.pending(s):
            if (
                y.get("origin") == "reflection"
                and y["role"] == n
                and y["subject"] == "review." + d["period"]
            ):
                t.resolve(s, n, y["id"], d["evidence"])
        return rec
    if op == "resolve":
        ticket = integer(d["ticket"], 1)
        row = next((x for x in t.pending(s) if x["id"] == ticket), None)
        require(
            row
            and row.get("origin") not in ("review_request", "review_result", "external", "reflection"),
            "请按来源完成复核、复盘或协作事项",
        )
        return t.resolve(s, n, ticket, d["proof"])
    if op == "exam":
        return exams.issue(s, n, d)
    if op == "council":
        require(n in d["panel"], "发起席位必须参会")
    fields(d, "key")
    if op in ("remember", "retire"):
        require(d.get("intent", "confirmed") == "confirmed", "举例和讨论不能直接变成事实")
        if op == "remember":
            require(d["layer"] in l.LAYERS, "无效记忆层")
        if op == "remember" and d["layer"] in ("identity", "user"):
            require(d.get("intent") == "confirmed", "请核对本人意图")
        return l.memory(s, n, k, op, d)
    if op == "reuse_cost":
        return cooperation.measure(s, d)
    if op == "reuse":
        entry = next(
            (
                v
                for v in l.visible(s, n, d.get("project"))
                if v["id"] == d["entry"] and v["state"] == "active"
            ),
            None,
        )
        require(
            entry and entry["key"] == k and entry.get("version") == d.get("version"),
            "仅复用可见、有效、同版的证据",
        )
        return s.put("reuse", k, role=n, entry=entry["id"], **l.text(d, "target proof"))
    if op == "signal":
        require(not k.startswith(("external.", "review.", "memory.")), "保留的事件名")
        return t.notify(s, n, k, d["revision"], d["message"], d.get("urgent") is True)
    if op == "outcome_exclude":
        from .allocation import exclude

        return exclude(s, n, k, d)
    if op == "outcome":
        return l.outcome(s, n, k, d)
    if op == "explore":
        data = l.text(d, "source version observation impact check")
        require(d["lane"] in ("core", "adjacent", "open"), "lane")
        hit = next(
            (
                v
                for v in s.get("explore", k)
                if (v["source"], v["version"]) == (data["source"], data["version"])
            ),
            None,
        )
        if "discovery" in d:
            from .discovery_impact import capture

            require(not hit, "首次发现时才可登记来路和原选择")
            data["discovery"] = capture(s, d)
        if hit:
            # Keep a single outcome target per material. Different checks can
            # disagree even when source and version are identical.
            if all(hit[field] == value for field, value in data.items()):
                return dict(id=hit["id"], duplicate=True)
            for note in s.get("explore_note", k):
                if note["parent"] == hit["id"] and all(
                    note[field] == value for field, value in data.items()
                ):
                    return dict(id=note["id"], duplicate=True)
            result = s.put("explore_note", k, role=n, parent=hit["id"], lane=d["lane"], **data)
        else:
            result = s.put("explore", k, role=n, lane=d["lane"], **data)
        if d.get("urgent") is True:
            t.notify(s, n, k, d["version"], data["impact"], True)
        return result
    if op == "revise_evidence":
        row = revise(s, n, k, d)
        scrutiny.note(s, row)
        from .incident import diagnose

        for run in s.get("run"):
            if run["project"] == k and d["replaces"] in run.get("evidence", []):
                diagnose(s, k, row["id"], {"scope": d["replaces"]}, context=dict(task=run["id"]))
                break
        return project_study.observe(s, k, row)
    if op == "note":
        require("memory_ids" not in d, "记录不发送记忆，请先保存待办，再单独预览派工")
        require(
            not {"replaces", "superseded_by", "latest", "withdrawn", "withdrawal_reason", "claims"}
            & d.keys(),
            "请本人使用证据更正入口",
        )
        current = s.last("project", k)
        require(current and current["id"] == d["expected"], "项目已更新，请先刷新")
        require(
            d["kind"] in ("note", "request", "evidence", "question", "proposal", "decision"), "kind"
        )
        body = l.text(d, "message")
        row = s.put(
            "note",
            k,
            role=n,
            note_type=d["kind"],
            project_id=current["id"],
            version=current["version"],
            **body,
        )
        scrutiny.note(s, row)
        if d["kind"] == "evidence":
            return project_study.observe(s, k, row)
        if d["kind"] == "request":
            t.notify(s, n, k, str(row["id"]), body["message"])
        return row
    if op in ("case", "check_case"):
        from .regression import regression

        return regression(s, n, k, op, d)
    if op == "exam_failure":
        return exams.fail(s, n, k, d)
    if op == "exam_open":
        return exams.open_exam(s, n, k)
    if op == "grade":
        return exams.grade(s, n, k, d)
    if op in ("project", "advance", "review"):
        return project(s, n, k, op, d)
    if op in ("council", "opinion", "challenge"):
        return discussion(s, n, k, op, d)
    if op == "route_review":
        return growth.route(s, n, k, d)
    if op == "practice":
        if d.get("project"):
            require(s.last("project", d["project"]), "项目不存在")
        return l.practice(s, n, k, d)
    if op == "skill_freeze":
        return bench.freeze(s, n, k, d)
    if op == "skill_trial":
        return bench.trial(s, n, k, d)
    if op == "skill":
        return l.skill(s, n, k, d)
    if op == "experiment":
        return l.experiment(s, n, k, d)
    if op == "adoption":
        exp = s.last("experiment", k)
        require(exp and exp["id"] == d["experiment"], "需要同轮实验")
        require(
            d["choice"] in ("adopt", "decline", "revert")
            and (d["choice"] != "adopt" or l.experiment_view(exp)["decision"] == "pilot"),
            "对照未通过",
        )
        return s.put(
            "adoption",
            k,
            role=n,
            experiment=exp["id"],
            **l.text(d, "choice authority evidence followup"),
        )
    if op == "history":
        out = {}
        for kind in (
            "project",
            "review",
            "skill",
            "experiment",
            "adoption",
            "reuse",
            "reflect",
            "practice",
            "grade",
            "check_case",
            "explore",
            "explore_note",
        ):
            out[kind] = [
                v
                for v in s.get(kind, k)
                if v.get("role", v.get("owner")) == n or (kind == "review" and v["owner"] == n)
            ]
        bench.report(s, out["skill"])
        l.flag_claims(out["skill"])
        if out["check_case"]:
            from .regression import active_lessons

            active_ids = active_lessons(s, n)
            for check in out["check_case"]:
                check["historical"] = check["entry"] not in active_ids
        return out
    raise ValueError("unknown operation")


def state(s):
    """Owner dashboard. Sealed opinions, exam keys and role-private facts stay out."""
    from .coordinator import attention
    from .meeting_task import feedback

    practice = {row["id"]: row for row in s.get("practice")}
    active, archive = inbox(s, practice)
    signals = {row["id"]: row for row in s.get("explore")}
    for note in s.get("explore_note"):
        parent = signals.get(note["parent"])
        if parent and parent["key"] == note["key"]:
            parent.setdefault("notes", []).append(note)
    jobs = handoff.rows(s)
    by_id = t.members(s)
    team = []
    gaps = t.metrics(s)
    grades = list(s.get("grade"))
    for n, m in by_id.items():
        lane, hint = t.exploration(s, n)
        stamp = profiles.exam_stamp(s, n)
        team.append(
            dict(
                **m,
                binding=profiles.route(s, m),
                lens_name=role_for(m["lens"]).title,
                explore=lane,
                hint=hint,
                due=t.due(s, n),
                gaps=gaps[n],
                latest_grade=next(
                    (r for r in reversed(grades) if r["role"] == n and profiles.same_exam(r, stamp)),
                    None,
                ),
            )
        )
    from . import comparison_review, scrutiny

    projects = latest(s, "project")
    comparisons = comparison_review.targets(s)
    for p in projects:
        if p["key"] in comparisons:
            p["comparison_review"] = comparison_review.describe(s, p, comparisons)
        alerts = scrutiny.findings(s, scrutiny.scope(s, p["key"]))
        if alerts:
            p["findings"] = alerts
        if p["stage"] == 7:
            row = practice.get(p.get("ability"))
            verified = (
                l.independent(row)
                and row.get("project") == p["key"]
                and p.get("previous", p["id"]) < row["id"] < p["id"]
            )
            p["achievement"] = (
                "team" if p.get("team_lesson") else "independent" if verified else "unverified"
            )
        rev = s.last("review", p["key"])
        p["review"] = rev if rev and rev["round"] == p["id"] else None
        p["stalled"] = p["stage"] != 7 and s.now - datetime.fromisoformat(p["at"]) >= timedelta(days=14)
    lessons = evolution.lessons(s, jobs)
    owned = [e for n in by_id for e in l.current(s, n) if e["role"] == n]
    facts = {e["id"]: e for e in owned if e["shared"] and e["state"] != "archived"}
    skills = bench.snapshot(s, jobs)
    l.flag_claims(skills["skills"])
    return dict(
        members=team,
        projects=projects,
        pending=active,
        archive=archive,
        stages=STAGES,
        tiers=STEPS,
        labels=exams.LABELS,
        goal=(s.last("goal", "team") or s.last("start", "team") or {}).get("goal", ""),
        meetings=[
            dict(discussion(s, None, v["key"], "meeting", {}), task=feedback(s, v["key"], jobs))
            for v in s.get("council")
        ],
        memories=list(facts.values()),
        practice=list(practice.values()),
        learning_review=growth.review(s, practice.values()),
        older_retests=growth.older_retests(s.now, practice.values(), s.get("project")),
        route_reviews=growth.routes(s),
        discovery=dict(
            offer=opportunities.scan(s, jobs),
            reports=opportunities.history(s),
            tracking=opportunities.tracking(s, jobs),
        ),
        studies=project_study.views(s),
        project_studies=study_cards.summaries(s),
        proof_lab=evidence_lab.snapshot(s),
        quantity_lab=quantity_lab.snapshot(s),
        **skills,
        experiments=[l.experiment_view(row) for row in s.get("experiment")],
        adoptions=list(s.get("adoption")),
        weights=(s.last("weights", "team") or {}).get("values", [60, 25, 15]),
        signals=list(signals.values()),
        balance=l.balance(s),
        outcomes=list(s.get("outcome")),
        lenses=[r.title for r in ROLES.values()],
        grades=grades,
        **exams.ledger(s, grades),
        inspection=s.last("inspection", "team"),
        reviews=list(s.get("review")),
        notes=provenance.annotate(source_revisions.attributed(s, notes(s)), owned),
        handoffs=jobs,
        attention=attention(jobs, projects, active),
        lessons=[*lessons, *drills.retests(s)],
        cross_checks=cooperation.checks(s, jobs, lessons),
        coverage_gaps=cooperation.gaps(s, projects, by_id),
        timeline=list(s.get("project")),
        reflections=list(s.get("reflect")),
    )
