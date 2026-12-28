"""Project work shared by the project runner, member editor and model center."""

import re
import sqlite3
from hashlib import sha256
from pathlib import Path

from .store import digest, integer, require


def reserve(folder):
    """A single writer in a separate local SQLite file, released on process exit.

    The workspace journal stays writable during inference. Never copy or export this lock.
    """
    folder.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(folder / ".runner.sqlite3", timeout=0, check_same_thread=False)
    try:
        conn.execute("BEGIN IMMEDIATE")
    except sqlite3.Error as exc:
        conn.close()
        if getattr(exc, "sqlite_errorcode", None) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            return None
        raise
    return conn


def running(s, folder):
    owner = s.last("work_runner", "workspace")
    if not owner:
        return None
    probe = reserve(folder)
    if probe is None:
        return owner["job"]
    probe.close()
    return None


def affected(s, *, profile=None, model=None):
    """Expose only record IDs and states to the owner confirmation screen."""
    states = {x["key"]: x for x in s.get("work_state")}
    items = []
    for order in s.get("work_order"):
        state = states.get(order["key"])
        if not state or state["state"] not in ("running", "paused"):
            continue
        for seat in order.get("members", []):
            if profile is not None:
                if seat["profile"] != profile:
                    continue
            elif model:
                if seat["key"] != model:
                    ref = seat.get("stamp", {}).get("binding_id")
                    binding = s.by_id("binding", ref) if ref else None
                    if not binding or digest(binding.get("target")) != model:
                        continue
            else:
                continue
            items.append(dict(id=order["id"], status="work_" + state["state"], revision=state["id"]))
            break
    return items


def artifact(root, event, part):
    """Read only a recorded part and match its digest, both for downloads and review."""
    job, lane = event["key"], event["lane"]
    require(re.fullmatch(r"[0-9a-f]{32}", job) and lane in ("team", "tool", "bare"), "无效的候选任务")
    require(part in ("patch", "original", "wheel"), "文件类型错误")
    files = event.get("files", {})
    require(part in files, "交付文件记录缺失")
    name, expected = files[part]
    require(re.fullmatch(r"[\w.+-]+\.(?:whl|diff)", name), "无效文件名")
    path = root / job / lane / name
    try:
        require(path.resolve().is_relative_to(root.resolve()), "产物不在任务目录")
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError("交付文件缺失或不可读，请核对原件") from exc
    require(sha256(raw).hexdigest() == expected, "文件已变更，请返回实现重新核对")
    return name, raw


def candidate(s, project, revision, number):
    event = s.by_id("work_event", integer(number, 1))
    require(event and event.get("passed") is True, "候选未通过抽样")
    job = event["key"]
    order = s.last("work_order", job)
    state = s.last("work_state", job)
    require(
        order and order["project"] == project and order["version"] == revision, "候选不属于本轮项目版本"
    )
    require(state and state["state"] == "done" and event["lane"] in order["lanes"], "候选任务尚未结束")
    require(not s.last("work_source_change", job), "上游发行已变化，请重新核对来源")
    path = s.conn.execute("PRAGMA database_list").fetchone()[2]
    require(path, "需要原工作区的交付文件")
    root = Path(path).parent / "work"
    if order.get("upstream"):
        from .release_cycle import verified
        from .workshop import digest as report_digest

        try:
            require(re.fullmatch("[a-f0-9]{32}", job) and event["lane"] == "tool", "研究任务已变化")
            folder = root / job / "tool"
            require(folder.resolve().is_relative_to(root.resolve()), "凭据不在当前工作区")
            report, _, _ = verified(folder)
            require(
                report["passed"]
                and report_digest(report) == event["report"]
                and report["files"] == event["files"],
                "研究凭据与交付文件不一致",
            )
        except (OSError, KeyError, TypeError, ValueError) as error:
            raise ValueError("研究凭据不完整或已变化，请核对来源") from error
    for part in ("patch", "wheel", "original"):
        artifact(root, event, part)
    require(order["scope"]["sha256"] == event["files"]["original"][1], "回退包与原件不一致")
    participants = [] if event["lane"] == "tool" else [m["number"] for m in order["members"]]
    return dict(
        event=number,
        revision=revision,
        order=order["id"],
        lane=event["lane"],
        participants=participants,
        files=event["files"],
        suite=event["suite"],
    )


def verify_delivery(s, project):
    if project.get("research"):
        from .research_flow import files

        files(s, project["research"])
    link = project.get("work")
    if link:
        current = candidate(s, project["key"], link["revision"], link["event"])
        require(current == link, "交付记录已变更")
