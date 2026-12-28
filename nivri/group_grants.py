"""A source owner offers a verified numerical rule to one version of one local project."""

from . import group_data as data
from . import group_reuse, source_revisions, table_methods
from .store import digest, integer, require

OPS = ("mission_tool_scope", "mission_tool_lend", "mission_tool_revoke")
STALE = "借用范围或工具已变，请重新核对来源和接收项目。"
NONE = "本版本没有可供验证的已授权方法。请先在来源任务指定本项目。"


def active(s, grant):
    return not s.last("tool_revoked", str(grant["id"]))


def on_restore(s):
    for grant in s.get("tool_grant"):
        if active(s, grant):
            s.put("tool_revoked", str(grant["id"]), reason="restore")


def original(s, run):
    require(
        run and group_reuse.origin(run) and run["flow"] != data.LOAN,
        STALE,
    )
    end = s.last("mission_end", str(run["id"]))
    program, method = group_reuse.recover(s, run, end)
    return end, program, method


def scope(s, p, run):
    require(
        run and run["project_id"] == p["id"] and run["key"] == p["key"] and p["mode"] != "core", STALE
    )
    require(group_reuse.enabled(s, run), STALE)
    _, program, method = original(s, run)
    projects = {o["key"]: o for o in s.get("project")}
    targets = {
        o["id"]: dict(id=o["id"], title=o["title"], version=o["version"])
        for o in projects.values()
        if o["id"] != p["id"] and o["mode"] != "core"
    }
    current = []
    last_change = None
    for grant in s.get("tool_grant"):
        if grant["run"] != run["id"]:
            continue
        last_change = grant["id"]
        if not active(s, grant):
            continue
        target = targets.pop(int(grant["key"]), None)
        if target:
            current.append(dict(grant=grant["id"], **target))
    token = digest([data.LOAN, method, p["id"], list(targets.values()), current, last_change])
    return dict(stamp=token, formula=program.name, targets=list(targets.values()), loans=current)


def action(s, p, board, cmd, base):
    op = cmd["op"]
    run = s.by_id("mission", integer(cmd.get("run"), 1))
    view = scope(s, p, run)
    if op == "mission_tool_scope":
        require(set(cmd) == base | {"run"}, STALE)
        return view
    require(
        not board.active and not board.runtime.active and not board.runtime.mission_busy,
        "请等本机任务结束再变更借用范围。",
    )
    require(cmd.get("stamp") == view["stamp"], STALE)
    if op == "mission_tool_lend":
        require(set(cmd) == base | {"run", "stamp", "target"}, STALE)
        target = integer(cmd["target"], 1)
        require(any(o["id"] == target for o in view["targets"]), STALE)
        _, _, method = original(s, run)
        row = s.put(
            "tool_grant",
            str(target),
            run=run["id"],
            source=p["id"],
            proof=digest([data.LOAN, method, target, p["id"]]),
        )
        return dict(grant=row["id"])
    require(op == "mission_tool_revoke" and set(cmd) == base | {"run", "stamp", "grant"}, STALE)
    grant = integer(cmd["grant"], 1)
    require(any(o["grant"] == grant for o in view["loans"]), STALE)
    s.put("tool_revoked", str(grant), reason="owner")
    return dict(stopped=True)


def check(s, grant, dest, *, before=None):
    require(grant and grant["key"] == str(dest["id"]) and grant["source"] != dest["id"], data.BAD)
    source = s.by_id("project", grant["source"])
    old = s.by_id("mission", grant["run"])
    require(
        source
        and old
        and source["key"] == old["key"] != dest["key"]
        and source["id"] == old["project_id"]
        and source["mode"] != "core"
        and dest["mode"] != "core",
        data.BAD,
    )
    end, program, method = original(s, old)
    require(
        end["id"] < grant["id"]
        and dest["id"] < grant["id"]
        and grant["proof"] == digest([data.LOAN, method, dest["id"], source["id"]]),
        data.BAD,
    )
    if before:
        require(grant["id"] < before and allowed_then(s, grant, before), data.BAD)
    else:
        require(
            active(s, grant)
            and s.last("project", source["key"]) == source
            and group_reuse.enabled(s, old),
            STALE,
        )
    return old, program


def allowed_then(s, grant, before):
    return not any(
        e["id"] < before
        for kind, key in (("tool_revoked", grant["id"]), ("method_stop", grant["run"]))
        for e in s.get(kind, str(key))
    )


def candidates(s, dest):
    """Read only grants for this destination before inspecting any source data."""
    for grant in s.get("tool_grant", str(dest["id"])):
        if not active(s, grant) or table_methods.stopped(s, grant["run"]):
            continue
        source = s.by_id("project", grant["source"])
        if not source or s.last("project", source["key"]) != source:
            continue
        run = s.by_id("mission", grant["run"])
        require(run and run["project_id"] == source["id"] and run["key"] == source["key"], data.BAD)
        if not source_revisions.live(s, run):
            continue
        old, program = check(s, grant, dest)
        yield grant, old, program
