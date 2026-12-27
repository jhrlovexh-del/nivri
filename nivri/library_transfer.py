"""One owner-approved local check of a rule from a pinned, read-only delivery."""

import re
import secrets
import time
from dataclasses import asdict
from pathlib import Path

from . import delivery_library as shelf
from . import delivery_sources as sources
from . import group_data as data
from . import group_flow, group_grants, group_named, group_reuse, group_rules, portable
from . import group_transfer as transfer
from .store import digest, integer, require

PREVIEW, RUN = OPS = ("mission_library_preview", "mission_library_run")
STALE = "来源、项目或新表已变化，请重新核对这次借用。"
UNAVAILABLE = "只能借用另一工作台仍启用的原始分组工具，请重新打开交付记录。"
PENDING = "请另加至少一组末列留空的新数据，供本次核算。"
DUPLICATE = "新表有重复输入，或与原工具、本项目用过的数据相同。请更换整组数据。"


def same(path, home):
    target = Path(home) / "personal.sqlite3"
    return target.exists() and target.samefile(path)


def eligible(s, run):
    p = s.last("project", run["key"])
    return (
        p
        and p["id"] == run["project_id"]
        and p["mode"] != "core"
        and run["flow"] != data.LOAN
        and group_reuse.enabled(s, run)
    )


def _source(path, registered, cmd):
    slot = integer(cmd["slot"], 1, len(registered))
    source = registered[slot - 1]
    number = integer(cmd["number"], 1, 2**63 - 1)
    require(number == source.number, STALE)
    try:
        original = sources.local_path(source.database)
        require(not Path(path).samefile(original), UNAVAILABLE)
        with portable.snapshot(original) as s:
            row, artifact = shelf._row(s, slot, source, number, None)
            run = s.by_id("mission", number)
            require(
                row["ready"] and row["check"] == cmd["check"] and artifact and eligible(s, run),
                UNAVAILABLE,
            )
            _, program, method = group_grants.original(s, run)
            # Neither source headers/answers nor its executable are persisted at the destination.
            return run, program, digest([asdict(source), slot, row["check"], method])
    except shelf.ERRORS:
        raise ValueError(UNAVAILABLE) from None


def _independent(s, p, original, sheet, *, before=None):
    transfer.independent(s, p, original, sheet, before=before, check_pending=True, duplicate=DUPLICATE)


def _outcome(study):
    if study["state"] == "passed":
        pending = [r for r in study["observations"] if r["target"] is None]
        shown = "、".join(f"{item['name']} {item['reading']}" for item in pending[:4])
        more = f"等 {len(pending)} 组" if len(pending) > 4 else ""
        return f"{study['header'][-1]}为{shown}{more}。两组留出均通过。本次授权已用完。"
    for item in study["observations"]:
        if item["value"] is None:
            return f"「{item['name']}」组无法计算。{study['message']}"
        if item["target"] is not None and item["target"] != item["value"]:
            return (
                f"「{item['name']}」组的参考值是 {item['target']}，"
                f"公式算得 {item['value']}。{study['message']}"
            )
    return study["message"]


def _goal(sheet):
    return f"请用已授权方法，按{sheet.header[0]}计算{sheet.header[-1]}。"


def _stamp(p, table, previous, ticket):
    return digest([data.LIBRARY, p, table, previous, ticket])


def action(s, path, p, board, cmd, base):
    """Run under the same runtime lock and database transaction as a normal mission."""
    held, board.library_preview = board.library_preview, None
    preview = cmd["op"] == PREVIEW
    expected = base | {"slot", "number", "check", "table"}
    require(set(cmd) == (expected if preview else expected | {"permit"}), STALE)
    require(p["mode"] != "core", "独立练习项目不能借用交付工具。")
    require(
        not board.active and not board.runtime.active and not board.runtime.mission_busy,
        "已有本机任务运行中",
    )
    if not preview:
        require(held and cmd["permit"] == held[0] and 0 <= time.monotonic() - held[2] <= 300, STALE)
    table = cmd["table"]
    sheet = data.read(table, None, None)
    require(sheet.pending, PENDING)
    require(data.instruction(_goal(sheet)) == (sheet.header[0], sheet.header[-1]), data.BAD)
    original, program, receipt = _source(path, board.registered, cmd)
    require(transfer.compatible(program, sheet), transfer.UNSUITABLE)
    rule = program.rule
    require(not transfer.rejected(s, p, sheet.header, rule), transfer.VETO)
    _independent(s, p, original, sheet)
    previous = group_flow.fresh(s, p, sheet)
    proof = transfer.compare(sheet.fields, sheet.percent, sheet.development, rule)
    ticket = dict(receipt=receipt, rule=list(rule))
    stamp = _stamp(p, table, previous, ticket)
    # Bind the in-memory permit to this workspace, project and the whole new sheet.
    latest = s.last("mission", p["key"])
    key = digest([str(Path(path).resolve()), stamp, latest and latest["id"]])
    if preview:
        token = secrets.token_hex(24)
        board.library_preview = (token, key, time.monotonic())
        return dict(
            permit=token,
            formula=group_rules.wording(rule, sheet.fields, sheet.percent),
            **proof,
            pending=len(sheet.pending),
            message="只借计算规则，在本项目重新生成程序。最后两组参考值仍封存。本次不调用模型，不继承原工作台的成员或授权。",
        )
    require(held[1] == key, STALE)
    request = dict(
        limit=0,
        goal=_goal(sheet),
        table=table,
        citation=None,
        previous_tool=previous,
        stamp=stamp,
        transfer=ticket,
    )
    run, study = group_flow.record(s, p, request, flow=data.LIBRARY)
    row, _ = shelf._row(s, 0, None, run["id"], None)
    require(row["state"] in ("delivered", "blocked"), data.BAD)
    return dict(run=run["id"], row=row, status=row["state"], message=_outcome(study))


def derived(s, run):
    """Verify a past local result offline. This never authorizes a subsequent transfer."""
    require(
        run["flow"] == data.LIBRARY
        and run["delivery"] == group_flow.KIND
        and run["subscription"] is False
        and integer(run["limit"], 0, 0) == 0
        and run["lead"] is run["reviewer"] is run["citation"] is None
        and run["roster"] == run["local_seats"] == [],
        data.BAD,
    )
    p = s.by_id("project", run["project_id"])
    require(p and p["mode"] != "core" and p["key"] == run["key"], data.BAD)
    ticket = run["transfer"]
    require(
        set(ticket) == {"rule", "receipt"} and re.fullmatch("[0-9a-f]{64}", ticket["receipt"]), data.BAD
    )
    sheet = transfer.records(run)
    require(sheet.pending and _goal(sheet) == run["goal"], data.BAD)
    previous = group_flow.fresh(s, p, sheet, before=run["id"])
    require(
        previous == run["previous_tool"] and run["stamp"] == _stamp(p, run["table"], previous, ticket),
        data.BAD,
    )
    _independent(s, p, None, sheet, before=run["id"])
    rule = tuple(ticket["rule"])
    require(rule in group_rules.space(len(sheet.fields), sheet.percent), data.BAD)
    require(not (declared := group_named.declared(sheet)) or declared == rule, data.BAD)
    require(not transfer.rejected(s, p, sheet.header, rule, before=run["id"]), transfer.VETO)
    return transfer.evaluate(run, sheet, rule)
