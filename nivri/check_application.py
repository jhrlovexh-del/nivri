"""Owner-only application and lending of a scoped, independently replayable check."""

import hashlib
import subprocess
from pathlib import Path

from . import check_batches as batch
from . import check_search as search
from . import check_trial as trial
from .store import digest, integer, require

OPS = tuple("mission_measure_" + v for v in ("status", "preview", "run", "lend", "revoke"))
STALE = "工作范围或方法已变化。请重新核对本次输入、项目和方法。"
BAD = "找不到当前项目的核对记录。"


def build_id():
    return digest(
        [hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in (__file__, batch.__file__)]
    )


def live_project(s, number):
    p = s.by_id("project", number)
    return p if p and s.last("project", p["key"]) == p else None


def active(s, g):
    return not s.last("check_revoked", str(g["id"])) and not s.last("check_retire", g["stamp"])


def grantable(s, p, board):
    view = trial.state(s, p, board)
    if view["state"] == "ready" and not view["paused"] and batch.select(view["program"]) is not None:
        return view
    return None


def options(s, p, board):
    possible = [(p, None)]
    for row in s.get("check_grant", str(p["id"])):
        if active(s, row):
            other = live_project(s, row["source_id"])
            if other and other["id"] != p["id"]:
                possible.append((other, row))
    matched = []
    for source, loan in possible:
        info = grantable(s, source, board)
        if not info or (loan and loan["stamp"] != info["stamp"]):
            continue
        source_mode = s.last("check_mode", source["key"])
        token = digest([source["id"], p["id"], info["stamp"], loan, source_mode])
        matched.append(dict(source=source, method=info, loan=loan, token=token))
    return matched


def offer(s, p, board, cmd, plan):
    choices = options(s, p, board)
    latest = s.last("measurement", p["key"])
    methods = [
        dict(
            token=x["token"],
            borrowed=bool(x["loan"]),
            version=x["method"]["stamp"][:12],
            project=x["source"]["title"],
        )
        for x in choices
    ]
    proof = digest(
        [build_id(), p["id"], cmd["goal"], cmd["table"], plan, methods, latest and latest["id"]]
    )
    return choices, dict(
        proof=proof,
        rows=len(plan["rows"]),
        condition=plan["condition"],
        methods=methods,
        unit=plan["unit"],
        title=plan["title"],
        cutoff=plan["cutoff"],
        calls=0,
    )


def audited_program(s, entry, board):
    source = entry["source"]
    status, basis = trial.evidence(s, source, board)
    require(status == "available" and basis, STALE)
    lock, ticket, end = trial.chain(s, basis)
    require(lock and ticket and end and lock["seal"] == entry["method"]["stamp"], STALE)
    old = trial.exclusions(s, basis, ticket["id"])
    model = search.learn(basis.cases, old, basis.source)
    require(digest(model) == digest(lock["data"]), STALE)
    result = search.judge(model, digest(model), ticket["seed"], old)
    require(result["passed"] and digest(result) == digest(end["data"]["score"]), STALE)
    return model["program"]


def execute(s, p, board, cmd, plan, choices, preview):
    require(cmd["proof"] == preview["proof"], STALE)
    used = None
    outcome = None
    if cmd["method"] is not None:
        chosen = next((x for x in choices if x["token"] == cmd["method"]), None)
        require(chosen, STALE)
        used = dict(
            stamp=chosen["method"]["stamp"],
            source_id=chosen["source"]["id"],
            grant=chosen["loan"] and chosen["loan"]["id"],
        )
        try:
            code = audited_program(s, chosen, board)
            outcome = batch.measure(plan, code)
        except (*trial.ERRORS, subprocess.SubprocessError) as exc:
            outcome = dict(
                batch.measure(plan), mode="reverted", reason=batch.failure_reason(exc, "replay")
            )
        if outcome["mode"] == "reverted":
            s.put("check_retire", used["stamp"], reason=outcome["reason"], source_id=used["source_id"])
    if not outcome:
        outcome = batch.measure(plan)
    data = dict(
        project_id=p["id"],
        build=build_id(),
        goal=cmd["goal"],
        table=cmd["table"],
        used=used,
        mode=outcome["mode"],
        reason=outcome["reason"],
        digest=digest(outcome),
        proof=preview["proof"],
    )
    s.put("measurement", p["key"], **data, seal=digest(data))


def receipt(s, p, record, board):
    number = record["id"]
    try:
        data = {k: v for k, v in record.items() if k not in {"id", "at", "key", "seal"}}
        require(
            record["project_id"] == p["id"]
            and record["key"] == p["key"]
            and digest(data) == record["seal"],
            BAD,
        )
        plan = batch.prepare(data["goal"], data["table"])
        result = dict(batch.measure(plan), mode=data["mode"], reason=data["reason"])
        require(digest(result) == data["digest"], BAD)
        used = data["used"]
        live = data["build"] == build_id() and result["mode"] != "reverted"
        if used and live:
            source = live_project(s, used["source_id"])
            live = bool(
                source
                and any(
                    x["source"]["id"] == source["id"]
                    and x["method"]["stamp"] == used["stamp"]
                    and (x["loan"] and x["loan"]["id"]) == used["grant"]
                    for x in options(s, p, board)
                )
            )
        return dict(
            id=number,
            at=record["at"],
            result=result,
            goal=data["goal"],
            table=data["table"],
            live=live,
            status="closed",
            origin=used and used["stamp"][:12],
            seal=record["seal"],
        )
    except trial.ERRORS:
        return dict(id=number, status="blocked", live=False)


def state(s, p, board, selected=None):
    history = [r for r in s.get("measurement", p["key"]) if r.get("project_id") == p["id"]]
    current = history[-1] if history else None
    if selected is not None:
        number = integer(selected, 1)
        current = next((r for r in history if r["id"] == number), None)
        require(current, BAD)
    ready = grantable(s, p, board)
    loans = []
    targets = []
    for g in s.get("check_grant"):
        if g["source_id"] != p["id"] or not active(s, g):
            continue
        target = s.by_id("project", integer(int(g["key"]), 1))
        if target:
            loans.append(
                dict(
                    id=g["id"],
                    name=target["title"],
                    project=target["id"],
                    live=bool(ready and ready["stamp"] == g["stamp"] and live_project(s, target["id"])),
                )
            )
    if ready:
        seen = {x["project"] for x in loans if x["live"]}
        projects = {r["key"]: r for r in s.get("project")}
        targets = [
            dict(id=o["id"], name=o["title"], version=o["version"])
            for o in projects.values()
            if o["id"] != p["id"] and o["id"] not in seen
        ]
    return dict(
        history=[dict(id=r["id"], at=r["at"]) for r in reversed(history)],
        current=receipt(s, p, current, board) if current else None,
        targets=targets,
        loans=loans,
        stamp=ready and ready["stamp"],
    )


def action(s, p, board, cmd, base):
    op = cmd["op"]
    if op == "mission_measure_status":
        require(set(cmd) in (base, base | {"receipt"}), BAD)
        return state(s, p, board, cmd.get("receipt"))
    require(
        not board.active and not board.runtime.active and not board.runtime.mission_busy,
        "请等当前任务结束。",
    )
    if op == "mission_measure_lend":
        require(set(cmd) == base | {"project", "stamp"}, STALE)
        current = state(s, p, board)
        target = integer(cmd["project"], 1)
        require(
            current["stamp"]
            and cmd["stamp"] == current["stamp"]
            and target in {a["id"] for a in current["targets"]},
            STALE,
        )
        s.put("check_grant", str(target), stamp=cmd["stamp"], source_id=p["id"])
    elif op == "mission_measure_revoke":
        require(set(cmd) == base | {"grant"}, STALE)
        g = s.by_id("check_grant", integer(cmd["grant"], 1))
        require(g and active(s, g) and g["source_id"] == p["id"], STALE)
        s.put("check_revoked", str(g["id"]), reason="withdrawn")
    else:
        extra = set() if op == "mission_measure_preview" else {"proof", "method"}
        require(
            op in ("mission_measure_preview", "mission_measure_run")
            and set(cmd) == base | {"goal", "table"} | extra,
            STALE,
        )
        plan = batch.prepare(cmd["goal"], cmd["table"])
        choices, preview = offer(s, p, board, cmd, plan)
        if op == "mission_measure_preview":
            return preview
        execute(s, p, board, cmd, plan, choices, preview)
    return state(s, p, board)
