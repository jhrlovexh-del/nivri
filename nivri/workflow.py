"""Versioned gates and two-phase discussions. Humans remain responsible for evidence."""

from secrets import token_hex

from . import profiles, work_records
from .cooperation import pressure
from .learning import independent, text
from .store import digest, integer, require
from .team import member, notify, plan

STAGES = ["发现", "评估", "学习", "最小验证", "实现", "独立复核", "交付", "能力沉淀"]


def latest(s, kind):
    return list({x["key"]: x for x in s.get(kind)}.values())


def project(s, role, key, op, d, *, research=None):
    old = s.last("project", key)
    if op == "project":
        require(not old, "项目键已存在")
        contributors = d.get("contributors", [])
        require(type(contributors) is list, "contributors")
        for n in contributors:
            member(s, n)
        data = text(d, "title version goal")
        created = s.put(
            "project",
            key,
            owner=role,
            stage=0,
            contributors=contributors,
            mode=d.get("mode", "collab"),
            route=plan(s, {**d, "kind": "project", "role": role}),
            **data,
        )
        from .scrutiny import observe

        observe(s, key, "project", created["id"], data["goal"], instruction=data["goal"])
        return created
    require(old and old["id"] == d.get("expected"), "项目版本已变化，请重新查看")
    i = old["stage"]
    if op == "review":
        require(i == 5 and d.get("version") == old["version"], "必须复核当前轮次和版本")
        require(role not in [old["owner"], *old["contributors"]], "作者或实施人不能签署独立复核")
        require(d["result"] in ("pass", "fail", "unknown"), "result")
        if d["result"] == "pass":
            work_records.verify_delivery(s, old)
        data = text(d, "claim counterexample proof result version")
        if "assessment" in d:
            from .opportunity_review import PLAN, assessment
            from .opportunity_review import independent as independent_reviewer

            opportunity = s.last(PLAN, key)
            require(opportunity, "请先在立项时登记质量门槛")
            independent_reviewer(s, opportunity, role)
            data["assessment"] = assessment(d["assessment"])
        receipt = s.put("review", key, role=role, owner=old["owner"], round=old["id"], **data)
        verdict = {"pass": "通过", "fail": "未通过", "unknown": "证据不足"}[d["result"]]
        notify(
            s,
            old["owner"],
            key,
            str(receipt["id"]),
            f"{old['title']} · 复核{verdict}",
            d["result"] == "fail",
            origin="review_result",
        )
        if d["result"] == "fail":
            from .incident import diagnose

            diagnose(s, key, receipt["id"], {"review": receipt["id"]}, context=dict(task=old["id"]))
        if d["result"] == "fail" and old.get("research"):
            link = old["research"]
            s.put("forge_reject", str(link["tool"]), review=receipt["id"], run=link["run"])
            revision = project(
                s,
                old["owner"],
                key,
                "advance",
                dict(
                    expected=old["id"],
                    stage=4,
                    version=old["version"],
                    reason=data["counterexample"],
                    proof=data["proof"],
                ),
            )
            receipt.update(rework=revision["id"])
            if link.get("meeting"):
                s.put(
                    "meeting_rework",
                    link["meeting"],
                    run=link["run"],
                    review=receipt["id"],
                    proof=data["proof"],
                )
        return receipt
    require(role == old["owner"], "只有主责可以推进阶段")
    j = integer(d.get("stage", i + 1), 0, len(STAGES) - 1)
    require(j == i + 1 or j <= min(i, 4), "不可跳过阶段")
    require("work_event" not in d or j == 5, "只能在提交复核时关联候选")
    version = text(d, "version")["version"]
    new = {
        k: v
        for k, v in old.items()
        if k not in ("id", "at", "key", "stage", "proof", "version", "previous", "review_id", "ability")
        and k != "opportunity_seal"
    }
    data = text(d, "proof")
    if j <= i:
        data.update(text(d, "reason"))
        new.pop("research", None)
        new.pop("team_lesson", None)
        if new.pop("work", None):
            new["contributors"] = new.pop("original_contributors")
        for field in ("failure_case", "selfcheck", "unknowns", "assumption", "artifact"):
            new.pop(field, None)
    if j == 1:
        data.update(text(d, "value alternative displaced why_now stop salvage cost test"))
        data["minutes"] = integer(d["minutes"], 1)
    if j == 5:
        require(version == old["version"], "版本改变先返回实现")
        data.update(text(d, "selfcheck failure_case assumption unknowns"))
        if research:
            data["research"] = research
        if "work_event" in d:
            link = work_records.candidate(s, key, old["id"], d["work_event"])
            data["work"] = link
            data["artifact"] = (
                f"候选 #{link['event']} · {link['files']['wheel'][0]} · 随包测试{link['suite']}"
            )
            data["original_contributors"] = old["contributors"]
            data["contributors"] = sorted(set(old["contributors"] + link["participants"]))
        else:
            data.update(text(d, "artifact"))
    if j >= 6:
        require(version == old["version"], "改版后须退回实现并复核")
        if j == 6:
            rev = s.last("review", key)
            require(
                rev
                and rev["round"] == old["id"]
                and rev["version"] == version
                and rev["result"] == "pass",
                "本轮尚无通过凭据",
            )
            work_records.verify_delivery(s, old)
            data["review_id"] = rev["id"]
        elif d.get("track") == "team":
            from .research_flow import team_lesson

            data.update(team_lesson=team_lesson(s, old, d), review_id=old["review_id"])
        else:
            exam = next(
                (
                    x
                    for x in s.get("practice")
                    if x["id"] == integer(d.get("ability"), 1) and x["id"] > old["id"]
                ),
                None,
            )
            require(
                independent(exam) and exam.get("project") == key,
                "需要交付后本项目无提示的独立解释、排错或教学凭据（L2、L4、L5），L3 跟做只计练习",
            )
            data.update(ability=exam["id"], review_id=old["review_id"])
    new.update(data)
    if j == 6 and (opportunity := s.last("opportunity_plan", key)):
        from .opportunity_review import seal

        signed = dict(new, key=key, stage=j, version=version, previous=old["id"], at=s.now.isoformat())
        new["opportunity_seal"] = seal(opportunity, old, rev, signed)
    result = s.put("project", key, stage=j, version=version, previous=old["id"], **new)
    if j == 5:
        route = plan(s, dict(role=role, kind="critical", project=key, contributors=new["contributors"]))
        if route["candidates"]:
            notify(
                s,
                route["candidates"][0],
                key,
                str(result["id"]),
                old["title"] + " · 待独立复核",
                origin="review_request",
            )
        result.update(route=route)
    return result


def discussion(s, n, k, op, d):
    meeting = s.last("council", k)
    if op == "council":
        require(not meeting, "议题已存在，请换轮次")
        panel = d["panel"]
        require(
            type(panel) is list and len(panel) >= 2 and len(panel) == len(set(panel)),
            "至少需要两位不同成员",
        )
        for r in panel:
            member(s, r)
        return s.put("council", k, panel=panel, **text(d, "question material"))
    require(meeting, "议题不存在")
    panel = meeting["panel"]
    answers = list(s.get("opinion", k))
    answered = {x["role"] for x in answers}
    if op == "opinion":
        require(n in panel and n not in answered, "不在名单内或已经提交")
        entry = dict(role=n, salt=token_hex(16), **text(d, "position evidence falsifier unknowns"))
        commitment = digest(entry)
        route = profiles.route(s, member(s, n))
        if route["mode"] == "model":
            entry["configuration"] = digest([meeting["id"], route["target"]])
        return s.put("opinion", k, **entry, commitment=commitment) | {"commitment": commitment}
    revealed = s.last("reveal", k)
    if op == "reveal":
        require(d.get("chair") is True and answered == set(panel), "由本人在所有人提交后揭示")
        if not revealed:
            revealed = s.put("reveal", k, count=len(panel))
            from . import scrutiny

            scrutiny.reveal(s, meeting, answers, revealed)
    if op in ("challenge", "decide"):
        require(revealed and not s.last("decide", k), "尚未公开或已收束")
        if op == "challenge":
            target = integer(d.get("target"), 1)
            require(n in panel and target in panel and n != target, "请核对发言席位")
            return s.put("challenge", k, role=n, target=target, **text(d, "reason evidence"))
        require(d.get("chair") is True, "仅本人决定")
        from . import scrutiny

        area = scrutiny.scope(s, k, True)
        ids = [f["id"] for f in scrutiny.findings(s, area) if not f["expired"]]
        decision = s.put("decide", k, **text(d, "decision dissent reopen"))
        if ids:
            s.put("finding_decision", area, decision=decision["id"], findings=ids)
        return decision
    result = dict(
        meeting=meeting, submitted=sorted(answered), commitments=[v["commitment"] for v in answers]
    )
    if revealed:
        for v in answers:
            require(
                digest(
                    {k: v[k] for k in ("role", "salt", "position", "evidence", "falsifier", "unknowns")}
                )
                == v["commitment"],
                "提交摘要不符",
            )
        from . import scrutiny

        alerts = scrutiny.findings(s, scrutiny.scope(s, k, True))
        if alerts:
            result["findings"] = alerts
        result.update(
            opinions=[{k: v for k, v in r.items() if k != "configuration"} for r in answers],
            challenges=list(s.get("challenge", k)),
            decision=s.last("decide", k),
            pressure=pressure(answers, s.last("decide", k), meeting),
        )
    return result
