"""Append-only handoff from verified member failures to an optional local checker."""

import secrets
import subprocess
from dataclasses import dataclass

from . import blind_cases as bc
from . import blind_followup as followup
from . import blind_report as report
from . import check_search as search
from .store import database, digest, integer, require

OPS = ("mission_check_pause", "mission_check_allow", "mission_check_build")
STALE = "证据、绑定或检查版本已变化，不沿用本次试用。"
STOP = "该轮已经完成或不符合本机检查条件。不会重发考题。"
ERRORS = (*report.ERRORS, OSError, RecursionError)


@dataclass(frozen=True)
class Basis:
    number: int
    runs: list
    source: str
    cases: list
    reasons: list

    @property
    def key(self):
        return str(self.number)


def paused(s, p):
    flag = s.last("check_mode", p["key"])
    return bool(flag and flag["paused"])


def on_restore(s):
    for grant in s.get("check_grant"):
        if not s.last("check_revoked", str(grant["id"])):
            s.put("check_revoked", str(grant["id"]), reason="backup")
    for key in {r["key"] for r in s.get("blind_plan")}:
        s.put("check_restore", key, reason="backup")
        s.put("check_mode", key, paused=True)


def evidence(s, p, board):
    from .blind_session import select

    plans = [r for r in s.get("blind_plan", p["key"]) if r["project_id"] == p["id"]]
    if len(plans) < 2:
        return "waiting", None
    a, b = plans[-2:]
    old = s.last("check_restore", p["key"])
    if old and old["id"] >= a["id"]:
        return "archived", None
    if not followup.comparable(a, b):
        return "waiting", None
    both = [report.view(s, r, None) for r in (a, b)]
    if any(r["status"] != "complete" for r in both):
        return ("blocked" if any(r["status"] == "blocked" for r in both) else "waiting"), None
    if select(s, p, board) != b["seats"]:
        return "stale", None
    items = a["cases"] + b["cases"]
    require(len({bc.identity(c) for c in items}) == 12, STALE)
    issues = followup.summarize(both)["repeated"]
    if not issues:
        return "quiet", None
    ends = [s.last("blind_end", str(r["id"])) for r in (a, b)]
    require(ends[0]["id"] < b["id"], STALE)
    source = digest([p["key"], p["id"], ends, issues, search.VERSION])
    return "available", Basis(b["id"], [a["id"], b["id"]], source, items, issues)


def exclusions(s, basis, until=None):
    used = {bc.identity(c) for r in s.get("blind_plan") if r["id"] <= basis.number for c in r["cases"]}
    for row in s.get("check_seed"):
        if until and row["id"] >= until:
            break
        used.update(row["ids"])
    return used


def read(s, kind, key):
    record = s.last(kind, key)
    if not record:
        return None
    require(
        isinstance(record.get("data"), dict)
        and record.get("seal") == digest([kind, key, record["data"]])
        and next(s.get(kind, key))["id"] == record["id"],
        STALE,
    )
    return record


def record(s, kind, key, data):
    require(not s.last(kind, key), STOP)
    item = s.put(kind, key, data=data, seal=digest([kind, key, data]))
    return s.by_id(kind, item["id"])


def chain(s, basis):
    locked = read(s, "check_lock", basis.key)
    ticket = s.last("check_seed", basis.key)
    result = read(s, "check_result", basis.key)
    if not locked:
        require(not ticket and not result, STALE)
        return None, None, None
    code = locked["data"]
    require(
        code["source"] == basis.source
        and code["engine"] == search.engine()
        and locked["id"] > s.last("blind_end", basis.key)["id"],
        STALE,
    )
    if ticket:
        require(next(s.get("check_seed", basis.key))["id"] == ticket["id"], STALE)
        require(
            locked["id"] < ticket["id"]
            and ticket["lock"] == locked["seal"]
            and len(set(ticket["ids"])) == search.SIZE
            and ticket["seal"] == digest([locked["seal"], ticket["seed"], ticket["ids"]]),
            STALE,
        )
    if result:
        data = result["data"]
        require(
            result["id"] > (ticket or locked)["id"]
            and data["lock"] == locked["seal"]
            and data["ticket"] == (ticket and ticket["seal"]),
            STALE,
        )
        if data["outcome"] == "scored":
            score = data["score"]
            require(
                ticket
                and code["state"] == "unique"
                and score["seed"] == ticket["seed"]
                and score["total"] == search.SIZE
                and score["passed"] == (not score["failed"])
                and score["passed"] == (score["reference"] == score["answers"]),
                STALE,
            )
        else:
            require(data["outcome"] in ("declined", "failed"), STALE)
    return locked, ticket, result


def state(s, p, board):
    view = dict(paused=paused(s, p), calls=0, adopted=False)
    try:
        status, basis = evidence(s, p, board)
        if not basis:
            return dict(view, state=status)
        view.update(runs=basis.runs, reasons=basis.reasons, run=basis.number)
        locked, _, result = chain(s, basis)
        if not locked:
            interrupted = s.last("check_wait", basis.key)
            if interrupted and interrupted["project_id"] == p["id"]:
                return dict(view, state="interrupted", reason=interrupted["reason"])
            return dict(view, state="available")
        code = locked["data"]
        view.update(
            asked=len(code["examples"]),
            before=code["before"],
            after=code["after"],
            stamp=locked["seal"],
        )
        if not result:
            return dict(view, state="interrupted")
        data = result["data"]
        if data["outcome"] != "scored":
            return dict(view, state=data["outcome"])
        score = data["score"]
        view.update(total=score["total"], passed=score["total"] - len(score["failed"]))
        if not score["passed"]:
            return dict(view, state="rejected")
        retired = s.last("check_retire", locked["seal"])
        if retired:
            return dict(view, state="retired", reason=retired["reason"])
        view.update(program=code["program"], examples=code["examples"])
        return dict(view, state="ready")
    except ERRORS:
        return dict(view, state="blocked")


def check_context(s, key, expected, board, run):
    p = s.last("project", key)
    require(p and p["id"] == expected and not paused(s, p), STOP)
    _, basis = evidence(s, p, board)
    require(basis and basis.number == run, STOP)
    return p, basis


def conclude(s, basis, lock, ticket, outcome, score=None):
    record(
        s,
        "check_result",
        basis.key,
        dict(lock=lock["seal"], ticket=ticket and ticket["seal"], outcome=outcome, score=score),
    )


def build(path, board, key, expected, run):
    # Each transition commits before the next phase. A restart can only reuse that exact draw.
    with database(path) as s:
        p, basis = check_context(s, key, expected, board, run)
        lock, ticket, verdict = chain(s, basis)
        require(not verdict, STOP)
        if not lock:
            code = search.learn(basis.cases, exclusions(s, basis), basis.source)
            lock = record(s, "check_lock", basis.key, code)
        if lock["data"]["state"] != "unique":
            conclude(s, basis, lock, None, "declined")
            return state(s, p, board)
    with database(path) as s:
        _, basis = check_context(s, key, expected, board, run)
        lock, ticket, verdict = chain(s, basis)
        require(lock and not verdict, STOP)
        if not ticket:
            used = exclusions(s, basis)
            seed = secrets.token_hex(16)
            ids = [bc.identity(c) for c in search.unseen(seed, used)]
            require(len(set(ids) - used) == search.SIZE, STALE)
            s.put(
                "check_seed",
                basis.key,
                seed=seed,
                lock=lock["seal"],
                ids=ids,
                seal=digest([lock["seal"], seed, ids]),
            )
    with database(path) as s:
        p, basis = check_context(s, key, expected, board, run)
        lock, ticket, verdict = chain(s, basis)
        require(lock and ticket and not verdict, STOP)
        used = exclusions(s, basis, ticket["id"])
        require(ticket["ids"] == [bc.identity(c) for c in search.unseen(ticket["seed"], used)], STALE)
        code = lock["data"]
        try:
            score = search.judge(code, digest(code), ticket["seed"], used)
        except ERRORS:
            conclude(s, basis, lock, ticket, "failed")
        else:
            conclude(s, basis, lock, ticket, "scored", score)
        return state(s, p, board)


def note_interruption(path, project, run, error):
    cause = error.__cause__ or error
    reason = (
        "timeout"
        if isinstance(cause, subprocess.TimeoutExpired)
        else "worker"
        if isinstance(cause, (subprocess.SubprocessError, OSError))
        else "input"
    )
    with database(path) as s:
        if not s.last("check_wait", str(run)) and s.last("blind_end", str(run)):
            s.put("check_wait", str(run), project_id=project["id"], reason=reason)


def after_seal(path, board, project, run):
    # A complete pair of independent answers remains valid even if local learning fails.
    with database(path) as s:
        p = s.last("project", project["key"])
        if not p or p["id"] != project["id"] or paused(s, p):
            return
        info = state(s, p, board)
    if info["state"] == "available" and info["run"] == run:
        build(path, board, p["key"], p["id"], run)


def command(path, board, cmd, base):
    op = cmd["op"]
    require(
        not board.active and not board.runtime.active and not board.runtime.mission_busy,
        "有任务正在执行，完成后再核对。",
    )
    expected = integer(cmd["expected"], 1)
    if op == "mission_check_build":
        require(set(cmd) == base | {"run"}, STOP)
        try:
            return build(path, board, cmd["key"], expected, integer(cmd["run"], 1))
        except (KeyError, IndexError, TypeError, ArithmeticError, RecursionError) as exc:
            raise ValueError(STALE) from exc
    require(set(cmd) == base and op in ("mission_check_pause", "mission_check_allow"), STALE)
    with database(path) as s:
        p = s.last("project", cmd["key"])
        require(p and p["id"] == expected, STALE)
        stop = op == "mission_check_pause"
        if paused(s, p) != stop:
            s.put("check_mode", p["key"], paused=stop, project_id=p["id"])
        return state(s, p, board)
