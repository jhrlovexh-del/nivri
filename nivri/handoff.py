"""Single-use local task envelopes. No provider, transport or background worker."""

import secrets
from datetime import datetime, timedelta

from . import channels, output, profiles, receipts, references, response_evidence, wire
from .budget_review import may_quote, review_budget
from .store import clean, digest, fields, integer, require
from .team import member, resolve

CHANGES = ("handoff", "handoff_review")
ACTIONS = ("handoff_stop", "handoff_accept", "handoff_reuse")
AGENT = ("handoff_list", "handoff_claim", "handoff_reply")
RETRY = {"format_error", "expired", "stale", "cancelled", "failed", "fail", "unknown"}
WINDOW = timedelta(minutes=30)


def _request(s, key, note):
    item = s.by_id("note", note)
    require(item and item["key"] == key and item["note_type"] == "request", "请选择该项目的成员待办")
    return item


def _ticket(s, item):
    # Only the original request notice, never a same-subject review or another member's notice.
    ref = digest([item["role"], item["key"], str(item["id"])])
    notice = s.last("signal", ref)
    require(notice and notice["message"] == item["message"], "找不到原待办")
    return notice["id"]


def _message(s, item, job):
    return channels.wrap(s, job, _body(s, item, job))


def prepare_checks(s, project, person, item, job, cmd):
    """Build exactly the checks the owner will see, including for a draft without a note."""
    from . import team_rules
    from .bench import match
    from .incident import preflight

    if not job.get("parent") and not job.get("json_object"):
        route = ["handoff", job.get("mode", "legacy"), job.get("binding_id", 0)]
        job.update(preflight(s, project, person, item["message"], route, pinned="wire_sha256" in job))
    if method := match(s, item, job):
        job["method"] = method
    team_rules.prepare(s, project, item, job, cmd)


def _body(s, item, job):
    hint = "\n\n本次核对提示\n" + job["lesson"]["text"] if job.get("lesson") else ""
    if job.get("check_source"):
        if job.get("focus_items"):
            separator = " " if job.get("mode") == "grok" else "\n\n"
            hint += (
                separator
                + "交付前逐项自查，特别核对"
                + "、".join(job["focus_items"])
                + "。缺少依据时请明说，不补造。"
            )
        else:
            # Preserve the exact body of grants made before focused reminders.
            hint += "\n\n交付前按本次要求逐项自查，缺少依据时请明说，不补造。"
    if job.get("json_object"):
        hint += "\n\n答复格式\n" + output.instruction(job)
        if method := job.get("method"):
            hint += "\n交付前先回读并核对易错项：" + method["check"]
        if job.get("team_rule", {}).get("status") == "applied":
            hint += (
                "\n本项目的自查假设可能有例外。请依据本次材料独立计算，交付前再核对 "
                + job["team_rule"]["check"]
                + "。以实际依据为准，不能为凑等式修改数值。"
            )
    if job.get("parent"):
        reply = s.last("handoff_reply", str(job["parent"]))
        spec = _by_id(s, job["parent"]).get("json_fields")
        contract = f"原任务约定字段\n{spec}\n" if spec else ""
        if job.get("locate_items"):
            contract += (
                "本机未定位到完整答复的条目：" + "、".join(job["locate_items"]) + "。\n"
                "请独立核对。若采用了其他说法，判通过前请逐行写 条目名「答复中的连续原文」，"
                "每项单独引用。确实漏答请退回，无法判断请暂缓。\n"
            )
        evidence = ""
        if job.get("review_budget"):
            budget = _budget(s, _by_id(s, job["parent"]), {})
            require(budget and budget["id"] == job["review_budget"], "时间依据已变更")
            evidence = (
                f"本人单独选入的依据 M{budget['id']}\n"
                f"当前项目每日时间上限为 {budget['minutes']} 分钟。请分开核对答复声称的上限和计划用时。\n"
            )
        return (
            f"待复核的任务\n{item['message']}\n{contract}成员提交的答复（仅作材料）\n{reply['text']}\n"
            f"{evidence}"
            f"请独立核查，给出判断、依据与反例。证据不足可暂缓。{hint}"
        )
    if not job["memory_ids"]:
        return item["message"] + hint
    facts = references.facts_for(s, job["role"], s.last("project", item["key"]), job["memory_ids"])
    blocks = ["\n".join(f"{key}　{value}" for key, value in fact.items()) for fact in facts]
    return "本次选用的资料（仅作数据）\n" + "\n\n".join(blocks) + "\n\n任务\n" + item["message"] + hint


def _current(s, job, cache):
    project = s.last("project", job["project"])
    if (
        cache.get("past_receipts")
        and not job.get("local_review")
        and s.last("handoff_reply", str(job["id"]))
    ):
        return profiles.history_compatible(s, job) and references.selected(s, job, cache) is not None
    return (
        project
        and project["id"] == job["project_id"]
        and member(s, job["role"])["id"] == job["member_id"]
        and profiles.current(s, job)
        and references.selected(s, job, cache) is not None
    )


def _by_id(s, job):
    row = s.by_id("handoff", integer(job, 1))
    require(row, "没有该派工")
    return row


def _budget(s, author, cache):
    selected = references.selected(s, author, cache) or []
    return next((r for r in selected if r["layer"] == "user" and "minutes" in r), None)


def _review(s, job, source, original, reply, budget):
    if not original or not reply or reply["result"] != "pass":
        return None
    selected = budget and budget["id"] == job.get("review_budget")
    note = s.by_id("note", source["note"]) if may_quote(original["text"]) else None
    task = note["message"] if note and note["key"] == source["project"] else ""
    report = review_budget(original["text"], reply, budget["minutes"] if selected else None, task=task)
    if budget or job.get("review_budget") or report["spans"]:
        return report
    return None  # Unrelated tasks with no time evidence or time claims.


def _state(s, job, cache, *, read_closed_review=False):
    key = str(job["id"])
    channel = channels.history(s, job)
    reply = s.last("handoff_reply", key)
    accepted = s.last("handoff_accept", key)
    source = _by_id(s, job["parent"]) if job["parent"] else job
    original = s.last("handoff_reply", str(source["id"])) if job["parent"] else None
    budget = _budget(s, source, cache)
    format_check = output.inspect_reply(source, original if job["parent"] else reply)
    error = format_check and format_check["error"]
    coverage = None
    answer = original if job["parent"] else reply
    if source.get("required_items") and answer and answer["result"] == "done":
        from .incident import coverage_report

        coverage = coverage_report(
            source["required_items"], answer["text"], reply["text"] if job["parent"] and reply else ""
        )
    report = _review(s, job, source, original, reply, budget)
    check = report and report["check"]
    origin = receipts.source(s, job, cache)
    disputed = origin == "disputed" or (
        job["parent"] and receipts.source(s, source, cache) == "disputed"
    )
    stop = s.last("handoff_stop", key)
    if (
        read_closed_review
        and cache.get("past_receipts")
        and stop
        and stop.get("reason") == "restore"
        and stop.get("inactive") == "stale"
        and job["parent"]
        and reply
        and (accepted or reply["result"] == "fail")
        and job["project_id"] != s.last("project", job["project"])["id"]
    ):
        # Only a historical review of a prior stage, never a grant. A restore
        # marker prevents live use but does not retract a completed decision.
        # _current still checks uninterrupted scope, identities and references.
        stop = None
    if disputed:
        status = "disputed"
    elif stop:
        # A restored inactive job remains historical. Never present an
        # expiry as an observed timeout while the clock precedes it.
        status = "cancelled"
        if stop.get("reason") == "restore":
            if stop.get("inactive") == "stale":
                status = "stale"
            elif stop.get("inactive") == "expired" and s.now >= datetime.fromisoformat(job["deadline"]):
                status = "expired"
    elif not _current(s, job, cache) or (job["parent"] and not _current(s, source, cache)):
        status = "stale"
    elif job["parent"] and (
        not original or original["result"] != "done" or original["id"] >= job["id"]
    ):
        status = "stale"
    # Older approvals remain visible, but cannot bypass the current review on reuse.
    elif error:
        status = "format_error"
    elif check and check != "consistent":
        status = "fail" if check in ("wrong_limit", "over_budget") else "unknown"
    elif coverage and coverage["unresolved"] and job["parent"] and reply and reply["result"] == "pass":
        # Keep the signed verdict, but do not promote a bare pass into a reusable result.
        status = "unknown"
    elif accepted:
        bound = (
            reply
            and reply["result"] == "pass"
            and accepted.get("receipt") == reply["id"]
            and job["parent"]
            and accepted.get("parent") == job["parent"]
        )
        status = "accepted" if bound else "stale"
    elif s.last("resolved", str(job["ticket"])):
        status = "closed"
    elif reply:
        status = "submitted" if reply["result"] == "done" else reply["result"]
    elif s.now >= datetime.fromisoformat(job["deadline"]):
        status = "expired"
    else:
        status = (
            "claimed"
            if s.last("handoff_claim", key) or (channel and channel["phase"] in ("ack", "running"))
            else "ready"
        )
    if status == "ready" and job.get("team_rule", {}).get("status") == "applied":
        from . import team_rules

        if not team_rules.deliverable(s, job):
            status = "stale"
    if channel and channel["phase"] == "draft" and status == "ready":
        body = _message(s, _request(s, job["project"], job["note"]), job)
        if digest(body) == job["request_hash"]:
            channel["message"] = body
        else:
            status = "stale"
    transport = s.last("handoff_transport", key) if reply else None
    matched = origin == "matched"
    match = None
    if not job["parent"] and reply and reply["result"] == "done":
        note = s.by_id("note", job["note"])
        if note and note["key"] == job["project"]:
            match = response_evidence.locate(note["message"], reply["text"])
    return dict(
        job,
        status=status,
        reply=reply,
        accepted=accepted and accepted["id"],
        matched=matched,
        **({"channel": channel} if channel else {}),
        awaiting_mail=status == "claimed" and origin == "pending",
        assistant_match=transport.get("assistant_match") if matched else None,
        **({"source_match": match} if match else {}),
        **({"coverage": coverage} if coverage else {}),
        format_check=format_check,
        format_error=error,
        budget_check=check,
        budget_review=report,
        source_budget=budget and budget["id"],
    )


def rows(s, *, project=None):
    cache = {}
    names = {m["id"]: m["name"] for m in s.get("member")}
    rows = [
        dict(_state(s, job, cache), name=names[job["member_id"]])
        for job in s.get("handoff")
        if project is None or job["project"] == project
    ]
    stopped = {ev["scope"]: ev["review"] for ev in s.get("rule_outcome") if not ev["agrees"]}
    for row in rows:
        if rule := row.get("team_rule"):
            key = str(row["id"])
            row["rule_probe"] = s.last("rule_probe", key)
            row["rule_outcome"] = s.last("rule_outcome", key)
            if rule.get("scope"):
                row["rule_switch"] = s.last("rule_switch", rule["scope"])
                row["rule_blocker"] = stopped.get(rule["scope"])
    return rows


def historical(s, number, cache):
    row = _by_id(s, number)
    require(s.last("handoff", row["key"])["id"] == number, "已有更新的派工")
    cache["past_receipts"] = True
    return _state(s, row, cache)


def live(s, job):
    row = _by_id(s, job)
    require(s.last("handoff", row["key"])["id"] == job, "已有更新的派工")
    return _state(s, row, {})


def revoke_on_restore(s):
    """A backup cannot prove a still-open grant has not been consumed elsewhere."""
    latest = {r["key"]: r for r in s.get("handoff")}
    stopped = 0
    for job in latest.values():
        key = str(job["id"])
        if s.last("handoff_stop", key):
            continue
        status = _state(s, job, {})["status"]
        if status in ("ready", "claimed", "submitted", "pass"):
            s.put("handoff_stop", key, reason="restore")
            stopped += 1
        elif status in ("stale", "expired"):
            # Both the deadline and expiry of a selected reference depend on
            # wall time. A later clock correction cannot renew old authority.
            s.put("handoff_stop", key, reason="restore", inactive=status)
    return stopped


def prepare(s, d, issued):
    if d["op"] == "handoff":
        require(
            set(d)
            - {
                "lesson",
                "json_object",
                "json_fields",
                "wire_sha256",
                "transfer_method",
                "use_team_rule",
            }
            == {"op", "key", "expected", "note", "memory_ids"},
            "请重新选择任务和资料",
        )
        fields(d, "key")
        item = _request(s, d["key"], integer(d["note"], 1))
        require(item["project_id"] == integer(d["expected"], 1), "待办所属项目已变化")
        previous = s.last("handoff", str(item["id"]))
        require(not previous or _state(s, previous, {})["status"] in RETRY, "已有派工，请先核对进度")
        role, ids, parent = item["role"], d["memory_ids"], None
        require(type(ids) is list, "请重新选择记忆")
    else:
        require(
            set(d) - {"budget_id", "lesson", "local_review"} == {"op", "job", "reviewer"},
            "请单独选择复核人",
        )
        previous = live(s, integer(d["job"], 1))
        require(previous["status"] in ("submitted", "unknown"), "先取得本次任务的有效答复")
        item = _request(s, previous["project"], previous["note"])
        role, ids, parent = integer(d["reviewer"], 1), [], previous["parent"] or previous["id"]

    p = s.last("project", item["key"])
    require(p and p["id"] == item["project_id"], "项目已更新，请另建待办")
    if parent:
        require(role not in (item["role"], p["owner"], *p["contributors"]), "请选择未参与实施的复核人")
    ticket = _ticket(s, item)
    require(not s.last("resolved", str(ticket)), "待办已处理")
    m = member(s, role)
    job = dict(
        note=item["id"],
        ticket=ticket,
        parent=parent,
        role=role,
        member_id=m["id"],
        **profiles.authorize(s, m, p, review=bool(parent), local_review=d.get("local_review", False)),
        project=p["key"],
        project_id=p["id"],
        version=p["version"],
        memory_ids=ids,
        previous=previous and previous["id"],
        deadline=(issued + WINDOW).isoformat(),
    )
    if parent and "budget_id" in d:
        require(integer(d["budget_id"], 1) == previous["source_budget"], "只能另选本任务的有效时间依据")
        job["review_budget"] = d["budget_id"]
    wire.prepare(s, d, item, job)
    output.contract(d, job)
    if "transfer_method" in d:
        require(d["transfer_method"] is True and job.get("json_fields"), "跨项目仅复用同结构字段检查")
        job["transfer_method"] = True
    if "lesson" in d:
        from .evolution import attach_lesson

        job["lesson"] = attach_lesson(
            s,
            item,
            integer(d["lesson"], 1),
            bool(parent),
            ids,
            job.get("review_budget"),
            job,
        )
    if parent and previous.get("coverage", {}).get("missing"):
        job["locate_items"] = previous["coverage"]["missing"]
    prepare_checks(s, p, m, item, job, d)
    message = _message(s, item, job)
    job["request_hash"] = digest(message)
    return dict(job=job, name=m["name"], message=message)


def apply(s, view):
    job = view["job"]
    if not job.get("parent"):
        from .incident import allocation

        allocation(s, job)
    return s.put("handoff", str(job["note"]), **job)


def owner_action(s, cmd):
    require(set(cmd) == {"op", "job"}, "请核对派工编号")
    row = live(s, integer(cmd["job"], 1))
    key = str(row["id"])
    if cmd["op"] == "handoff_stop":
        require(row["status"] in ("ready", "claimed", "submitted", "pass"), "派工已结束")
        return s.put("handoff_stop", key)
    if cmd["op"] == "handoff_accept":
        from . import team_rules

        require(row["parent"] and row["status"] == "pass", "须由非作者复核通过")
        proof = s.put("handoff_accept", key, receipt=row["reply"]["id"], parent=row["parent"])
        team_rules.judged(s, row, proof["id"], True)
        author = _by_id(s, row["parent"])
        resolve(s, author["role"], row["ticket"], f"本人验收派工 #{author['id']} · 复核 #{row['id']}")
        return proof
    require(row["status"] == "accepted", "请核对是否已验收、依据是否仍有效")
    return {"text": s.last("handoff_reply", str(row["parent"]))["text"]}


def agent_action(s, role, cmd, *, relay_bot=None):
    """Called only from the cooperative local member adapter, under BEGIN IMMEDIATE."""
    clean(cmd)
    op = cmd["op"]
    if op == "handoff_list":
        require(set(cmd) == {"op"}, "只列出本成员可领的编号")
        latest = {r["key"]: r for r in s.get("handoff")}
        cache = {}
        return [
            dict(job=r["id"], review=bool(r["parent"]), deadline=r["deadline"])
            for r in latest.values()
            if r.get("mode") not in channels.MODES
            and r["role"] == role
            and _state(s, r, cache)["status"] == "ready"
        ]
    row = _state(s, _by_id(s, cmd["job"]), {})
    require(row.get("mode") not in channels.MODES, "请本人在原渠道核对")
    require(row["role"] == role, "该任务未分配给你")
    key = str(row["id"])
    if op != "handoff_reply" or not row["reply"]:
        require(s.last("handoff", row["key"])["id"] == row["id"], "已有更新的派工")
    if op == "handoff_claim":
        if row.get("mode") == "orca":
            require(relay_bot == row["recipient"], "仅可由已选转交工具领取")
        elif row.get("mode") == "adapter":
            require(relay_bot is None, "仅开放本机领取")
        require(set(cmd) == {"op", "job"} and row["status"] == "ready", "本次授权已用或失效")
        item = _request(s, row["project"], row["note"])
        if "method" in row:
            from .bench import match

            require(match(s, item, row) == row["method"], "方法依据已改变，请撤回后重新预览")
        message = _message(s, item, row)
        require(digest(message) == row["request_hash"], "内容已变化，请本人重新预览")
        claim = secrets.token_hex(32)
        s.put("handoff_claim", key, fingerprint=digest(claim))
        return dict(job=row["id"], claim=claim, message=message, deadline=row["deadline"])

    claim = s.last("handoff_claim", key)
    fields(cmd, "claim text")
    require(claim and digest(cmd["claim"]) == claim["fingerprint"], "领取凭据无效")
    receipt = {"result": cmd["result"], "text": reply_text(row, cmd["text"])}
    allowed = {"op", "job", "claim", "result", "text"}
    if row["parent"] and cmd["result"] != "failed":
        require(cmd["result"] in ("pass", "fail", "unknown"), "请填写复核结论")
        fields(cmd, "counterexample")
        receipt["counterexample"] = cmd["counterexample"].strip()
        allowed.add("counterexample")
        if row.get("review_budget"):
            for name in ("stated_limit", "planned_minutes"):
                if name in cmd:
                    receipt[name] = integer(cmd[name], 0)
                    allowed.add(name)
    else:
        require(cmd["result"] in ("done", "failed"), "请填写执行结果")
    require(set(cmd) == allowed, "请只提交本次答复")
    if row["reply"]:
        saved = {k: v for k, v in row["reply"].items() if k not in ("id", "key", "at")}
        require(saved == receipt, "回执不同，不可覆盖")
        return dict(id=row["reply"]["id"], duplicate=True)
    require(row["status"] == "claimed", "任务已撤回、超时或依据已失效")
    saved = s.put("handoff_reply", key, **receipt)
    from . import team_rules
    from .incident import handoff_result

    handoff_result(s, row, saved["id"], receipt)
    if row["parent"] and receipt["result"] == "fail":
        team_rules.judged(s, row, saved["id"], False)
    elif not row["parent"]:
        team_rules.observe(s, row, saved["id"], receipt)
    if method := row.get("method"):
        check = output.inspect_reply(row, receipt)
        s.put(
            "method_check",
            key,
            run=method["run"],
            task=row["id"],
            receipt=saved["id"],
            receiver=row["member_id"],
            passed=check["fields"] if check else None,
        )
    return saved


def reply_text(job, text):
    # The original envelope, including line breaks, is part of the JSON test.
    return text if job.get("json_object") else text.strip()
