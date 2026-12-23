"""Bind a public run to a local project. Do not transmit project state or create tickets."""

from . import dispatch, service, team
from . import workshop as w
from .store import database, require


def current(s, key):
    project = s.last("project", key)
    require(project, "请先建立项目")
    decision = service.execute(s, dict(op="next_step", key=key, expected=project["id"]))
    require(
        decision["action"] in ("assess", "learn", "design", "implement", "selfcheck"),
        "请先解决项目当前的待办、独立练习或预算限制",
    )
    return project


def binding(db, key):
    require(db.is_file(), "缺少项目库")
    with database(db) as s:
        project = current(s, key)
        return w.digest([project, team.member(s, project["owner"])])


def attach(db, key, root, seal, result):
    """Store local evidence once. Do not advance a gate or attribute a reply to a bot."""
    protocol = w.load(root / "protocol.json")
    folder = root / str(result["index"])
    package = protocol["projects"][result["index"]]
    receipt = w.load(folder / "outcome.json")
    require(receipt["digest"] == result["digest"] and receipt["state"] == result["state"], "结果变化")
    accepted = result["state"] == "verified"
    evidence = w.digest(receipt)
    state = "限定样例通过，待复核" if accepted else "未通过，保留停止记录"
    message = f"Nivri 本机研究 · {package} · {state}。用时 {result['seconds']:.1f} 秒。封存 {seal}，目录编号 {result['index']}，结果摘要 {evidence}。未外发。"
    with database(db) as s:
        p = current(s, key)
        require(
            w.digest([p, team.member(s, p["owner"])]) == protocol["project_binding"], "项目或主责已变化"
        )
        row = next(
            (
                r
                for r in s.get("note", key)
                if r["project_id"] == p["id"]
                and r["message"] == message
                and r["note_type"] == "evidence"
            ),
            None,
        )
        if not row:
            row = service.execute(
                s,
                dict(
                    op="note",
                    key=key,
                    expected=p["id"],
                    kind="evidence",
                    role=p["owner"],
                    message=message,
                ),
            )
        info = dict(note=row["id"], sent=False)
        if accepted:
            plan = team.plan(
                s, dict(role=p["owner"], kind="critical", project=key, mode=p["mode"], max_reviewers=1)
            )
            info.update(tier=plan["tier"], review="unavailable")
            for number in plan["candidates"]:
                request = dict(
                    op="handoff_draft",
                    key=key,
                    expected=p["id"],
                    role=number,
                    memory_ids=[],
                    message=f"请独立核查公开项目 {package} 的输入范围、正常用例与反例。先提交可复现依据和停止条件。资料摘要 {result['digest']}。",
                )
                try:
                    preview = dispatch.preview(s, request, s.now)
                except ValueError:
                    continue
                info.update(review="preview", role=number, request=preview["message"])
                break
        return info


def engineering_preview(db, key, report, inventory):
    """Plan isolated judgments only. An inventory never grants authority to dispatch."""
    roster = {r["position"]: r["identity"] for r in inventory["members"]}
    require(len(roster) == len(inventory["members"]) and inventory["reachable"], "目录不可用")
    with database(db) as s:
        p = current(s, key)
        blocked = {n for n in team.members(s) if roster.get(n) != "match"}
        if inventory.get("extra_cost_verified") is not True:
            blocked.add(6)
        require(p["owner"] not in blocked, "请核对主责身份与费用")
        plan = team.plan(
            s,
            dict(
                role=p["owner"],
                kind="critical",
                project=key,
                mode=p["mode"],
                contributors=sorted(blocked),
                max_reviewers=1,
            ),
        )
        message = (
            f"Nivri 本机实现候选 · {report['package']} {report['version']} · {report['api']}。"
            f"原版 {w.pack(report['failure']['before'])}，修订 {w.pack(report['after'])}。"
            f"留出 {report['unseen']} 项，回退已核对。补丁 {report['artifact']}，摘要 {report['patch']}。"
            f"记录模型调用 {report['model']['calls']} 次。尚未独立签收、采用或外发。"
        )
        previous = next(
            (
                n
                for n in s.get("note", key)
                if n["project_id"] == p["id"]
                and n["message"] == message
                and n["note_type"] == "evidence"
            ),
            None,
        )
        note = previous or service.execute(
            s,
            dict(
                op="note", key=key, expected=p["id"], kind="evidence", role=p["owner"], message=message
            ),
        )
        result = dict(
            note=note["id"],
            tier=plan["tier"],
            excluded=sorted(blocked),
            owner=p["owner"],
            project_version=p["version"],
            receipt=report["receipt"],
            sent=False,
            requests=[],
            blockers=["new authorization", "independent contexts", "zero incremental cost"],
        )
        if inventory.get("sender") != "mailbox_available":
            result["blockers"].append("sender")
        lesson = report.get("lesson")
        if lesson and lesson["enabled"]:
            key_id = "boundary-" + report["patch"][:12]
            skill = s.last("skill", key_id)
            if not skill:
                skill = service.execute(
                    s,
                    dict(
                        op="skill",
                        key=key_id,
                        role=p["owner"],
                        stage=0,
                        version=report["patch"],
                        proof=w.pack(lesson),
                    ),
                )
            result["lesson"] = skill["id"]
        for number in plan["candidates"]:
            request = dict(
                op="handoff_draft",
                key=key,
                expected=p["id"],
                role=number,
                memory_ids=[],
                message=f"独立核对 {report['package']} {report['version']} 的 {report['api']} 文档约定与边界。先给能推翻自己结论的公开输入和依据，暂不查看候选。资料 {report['plan']}。",
            )
            try:
                preview = dispatch.preview(s, request, s.now)
            except ValueError:
                continue
            result["requests"].append(
                dict(
                    role=number,
                    request_id=w.digest([p["id"], report["receipt"], number, request]),
                    message=preview["message"],
                )
            )
        return result
