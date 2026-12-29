"""Read-only cross-run delivery shelf. Never open an owner-selected path from browser input."""

import base64
import hashlib
import math
import sqlite3
import zipfile
from pathlib import Path

from . import delivery_sources as sources
from . import group_lab, group_team, outcome_shelf, portable
from .mission_flow import Halt
from .store import digest, require

OPS = ("delivery_list", "delivery_open", "delivery_download", *outcome_shelf.OPS)
CHANGED = "记录或依据已经变化，请刷新交付记录。"
ERRORS = (
    Halt,
    KeyError,
    TypeError,
    ValueError,
    IndexError,
    ArithmeticError,
    AttributeError,
    RecursionError,
    zipfile.BadZipFile,
    sqlite3.Error,
    OSError,
    RuntimeError,
)
KINDS = {
    "text": "文稿",
    "table": "表格分析",
    "bpsk": "仿真实验",
    "selection": "方案选型",
    "brief": "交接简报",
    "calculation": "表格核算",
    "group_tool": "分组工具",
}


def _error(slot, source, number):
    return dict(
        slot=slot,
        number=number,
        title=source.title if source else "无法核验的记录",
        state="unavailable",
        ready=False,
    )


def _outcome(kind, view, calls):
    if kind == "group_tool":
        if (view.get("group_result") or {}).get("comparison"):
            return "候选工具已通过留出核对，未启用"
        if (view.get("group_result") or {}).get("transfer"):
            return "借入规则已通过本项目留出核验"
        if view.get("reuse"):
            return "复用已核验程序，未提供新参考值"
        return "程序已通过留出组核对"
    if not calls:
        return "本机程序核算"
    artifact = view["artifact"]
    if kind == "selection":
        team = artifact["team"]
        if not team["approved"]:
            return "仅程序建议，成员未通过"
        if team.get("constraints"):
            return "程序辅助返工后通过复核"
        return "建议与程序核算一致"
    if kind == "brief":
        return "简报及分歧记录"
    return "已核对交付凭据"


def _row(s, slot, source, number, active):
    run, events, end = sources.selected(s, number, source.project if source else None)
    item, view = portable.inspect_item(s, run, events, end)
    if source:
        require(source.original == item["source"], CHANGED)
    state = item["state"]
    if state == "unfinished" and not slot and number == active:
        state = "running"
    # inspect_item only returns a group view after the scope and original were verified.
    if view and view["old"] and item["kind"] != "group_tool":
        state = "superseded"
    ready = state == "delivered"
    seconds = end.get("seconds") if end else None
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
        seconds = None
    replies = sum(e["action"] == "response" for e in events)
    calls = item["calls"]
    kind = item["kind"]
    key = digest([slot, number, item, run["project_id"], state])
    title = source.title if source else run["goal"].strip().splitlines()[0][:80]
    if kind == "group_tool" and "challenge" in run:
        title = f"候选工具 · {title}"[:80]
    row = dict(
        slot=slot,
        number=number,
        title=title,
        state=state,
        ready=ready,
        check=key,
        kind=KINDS[kind],
        calls=calls,
        replies=replies,
        reworks=sum(
            e["action"] in ("return", "selection_return", "brief_return", "group_return")
            for e in events
        ),
        seconds=round(seconds, 2) if seconds is not None else None,
        route="未调用模型" if not calls else "订阅记录" if run.get("subscription") else "本机端点",
        outcome=_outcome(kind, view, calls) if ready else None,
    )
    if not ready:
        # Only use an audited reason from a replayed decision. An interrupted
        # transport may supply its own reason, never display that on the shelf.
        if state == "blocked" and kind == "group_tool":
            code = end["reason"]
            notice = group_team.REASONS.get(code)
            if code.startswith("group_"):
                notice = notice or group_lab.ISSUES.get(code.removeprefix("group_"))
            if notice:
                row["diagnosis"] = notice
        return row, None
    row["needs_review"] = bool(
        kind == "selection" and calls and not view["artifact"]["team"]["approved"]
    )
    if kind in ("bpsk", "table", "calculation", "group_tool"):
        ext = "zip"
    else:
        ext = "txt" if kind == "brief" else "md"
    row["filename"] = f"nivri-{slot}-{number}.{ext}"
    return row, view["artifact"]


def _list(path, registered, active):
    rows = []
    if path.exists():
        try:
            with portable.snapshot(path) as s:
                for task in reversed(list(s.get("mission"))):
                    n = task["id"]
                    try:
                        rows.append(_row(s, 0, None, n, active)[0])
                    except ERRORS:
                        rows.append(_error(0, None, n))
        except ERRORS:
            rows.append(_error(0, None, 0))
    for i, source in enumerate(registered, 1):
        try:
            with portable.snapshot(sources.local_path(source.database)) as s:
                row, _ = _row(s, i, source, source.number, None)
        except ERRORS:
            row = _error(i, source, source.number)
        rows.append(row)
    return dict(rows=rows)


def action(home, cmd, *, registered=(), active=None):
    """Expose only a verified edition. No stories, seats, CLI arguments or grants are returned."""
    path = Path(home) / "personal.sqlite3"
    op = cmd.get("op")
    require(op in OPS, CHANGED)
    if op in outcome_shelf.OPS:
        try:
            return outcome_shelf.read(path, cmd)
        except ERRORS:
            raise ValueError(outcome_shelf.CHANGED) from None
    if op == "delivery_list":
        require(set(cmd) == {"op"}, CHANGED)
        return _list(path, registered, active)
    require(set(cmd) == {"op", "slot", "number", "check"}, CHANGED)
    slot, number = cmd["slot"], cmd["number"]
    require(
        type(slot) is int
        and 0 <= slot <= len(registered)
        and type(number) is int
        and 0 < number < 2**63,
        CHANGED,
    )
    source = registered[slot - 1] if slot else None
    if source:
        require(source.number == number, CHANGED)
        path = sources.local_path(source.database)
    try:
        with portable.snapshot(path) as s:
            row, artifact = _row(s, slot, source, number, active)
            require(artifact and row["ready"] and row["check"] == cmd["check"], CHANGED)
            if op == "delivery_open":
                opened = dict(row=row, text=artifact["text"])
                run = s.by_id("mission", number)
                if source and run.get("delivery") == "group_tool":
                    from . import library_transfer

                    try:
                        if library_transfer.eligible(s, run) and not library_transfer.same(path, home):
                            from . import group_transfer

                            sheet = group_transfer.records(run)
                            opened["offer"] = dict(fields=len(sheet.fields), percent=sheet.percent)
                    except ERRORS:
                        pass  # A historical download never depends on a new loan.
                if run.get("crosscheck", {}).get("phase") == "withdraw":
                    from . import selection_remedies

                    # Cross-run details require a separate pin for each contributing document.
                    allowed = {(r.database, r.project, r.number, r.original) for r in registered}
                    if source is None or all(
                        (source.database, source.project, link["run"], link["seal"]) in allowed
                        for link in run["crosscheck"]["links"]
                    ):
                        report = selection_remedies.diagnose(s, run, artifact)
                        if report:
                            opened["remedy"] = selection_remedies.present(report)
                return opened
            data = (
                base64.b64decode(artifact["archive"], validate=True)
                if row["filename"].endswith(".zip")
                else artifact["text"].encode("utf8")
            )
            return dict(
                filename=row["filename"],
                sha256=hashlib.sha256(data).hexdigest(),
                content=base64.b64encode(data).decode("ascii"),
            )
    except ERRORS:
        raise ValueError(CHANGED) from None
