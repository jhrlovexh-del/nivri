"""Local, sealed independent Orca questions. No contact without separate authorization."""

import argparse
import json
import re
import time
from pathlib import Path

from nivri import checkpoint
from nivri import workshop as w
from nivri.store import digest, require
from scripts.official_channels import ledger, load
from scripts.orca_handoff import _inbox_reply, orca

TASKS = [
    "评估解析错误造成的实际用户影响，提出一条优先级依据和可以推翻它的反例。",
    "独立核对文档约定与适用的标准边界，给出一个可公开复算的日期或时间输入。",
    "独立提出最小实现修订策略，说明对原有正常接口的兼容风险和撤回方式。",
    "独立提出一个能证伪解析正确性的输入和精确预期，说明依据。",
    "判断从文本替换项目学到的上下文对照方法在日期解析中何时失效，提出停止条件。",
    "从消费方角度独立审查日期时间交换格式的歧义，说明如何避免过度承诺。",
]


def inventory(field, terminal):
    rows = ledger(field)
    live = orca("bot", "list")["bots"]
    targets = []
    for t in load(field / "targets.json"):
        matches = [
            b for b in live if b["id"] == t["id"] and b["name"] == t["name"] and b["paused"] is False
        ]
        require(len(matches) == 1 and sum(b["name"] == t["name"] for b in live) == 1, "ambiguous bot")
        targets.append(dict(id=t["id"], name=t["name"], agent=matches[0]["agent"], previous=t["agent"]))
    require(len(targets) == 6 and len(set(t["id"] for t in targets)) == 6, "unexpected roster")
    handle = load(terminal)["result"]["terminal"]["handle"]
    messages = orca("orchestration", "check", "--terminal", handle, "--peek")["messages"]
    return (
        targets,
        handle,
        messages,
        {p: sum(p in x["phases"] for x in rows.values()) for p in ("sent", "original", "withheld")},
    )


def prepare(folder, field, terminal, source):
    targets, handle, messages, counts = inventory(field, terminal)
    require(not messages, "sender is busy")
    release = load(source / "release.json")
    sha = checkpoint.checksum(source / "current.whl")
    require(sha == release["asset"]["sha256"], "changed public source")
    topic = release["project"] + " " + release["version"]
    rows = []
    for n, (t, task) in enumerate(zip(targets, TASKS), 1):
        body = (
            f"独立审查公开 Python 包 {topic}。公开范围为 parse_date、parse_time、parse_datetime 的 ISO 8601 解析。发行包 SHA256 {sha}。"
            + task
            + " 只凭现有知识回答，不查私有资料、不调用工具、不转发、不执行代码。不确定处请写未知。仅回复本次问题，限 300 字。"
        )
        rows.append(
            dict(
                position=n,
                target=t,
                body=body,
                subject=f"Nivri · {topic} · {n}",
                request=w.digest([sha, n, t, body]),
            )
        )
    plan = dict(rows=rows, terminal=w.digest(handle), ledger=counts, chat="new", max_calls=1, cost=0)
    folder.mkdir()
    with (folder / "plan.json").open("xb") as f:
        f.write(w.pack(plan).encode())
    with (folder / "messages.md").open("x", encoding="utf8") as f:
        f.write("# 独立任务 · 每位最多一条，新会话，零增费\n\n")
        for row in rows:
            t = row["target"]
            f.write(f"## {t['name']} · {t['agent']} · {t['id'][-6:]}\n\n{row['body']}\n\n")
    print(w.digest(plan), counts)


def execute(folder, field, terminal, pin, approved, free, check_only):
    plan = load(folder / "plan.json")
    targets, handle, messages, _ = inventory(field, terminal)
    require(
        w.digest(plan) == pin
        and w.digest(handle) == plan["terminal"]
        and targets == [r["target"] for r in plan["rows"]],
        "changed recipients, material or terminal",
    )
    for row in plan["rows"]:
        n = row["position"]
        if n not in approved:
            continue
        t = row["target"]
        slot = folder / row["request"]
        claim = slot / "claim.json"
        receipt = slot / "sent.json"
        reply = slot / "reply.json"
        if reply.exists():
            print(n, "received")
            continue
        if not slot.exists() and not check_only:
            require(n in free and t["agent"] != "grok", "no confirmed zero-cost route")
            require(not messages, "check existing mail first")
            slot.mkdir()
            with claim.open("x") as f:
                json.dump(dict(pin=pin, position=n, started=time.time()), f)
            result = orca(
                "orchestration",
                "send",
                "--from",
                handle,
                "--to",
                "bot:" + t["name"],
                "--chat",
                "new",
                "--type",
                "question",
                "--subject",
                row["subject"],
                "--body-file",
                "-",
                body=row["body"],
            )
            require(re.fullmatch(r"[A-Za-z0-9_-]+", result["messageId"]), "unknown send")
            with receipt.open("x") as f:
                json.dump(result, f)
        if not receipt.exists():
            print(n, "not sent or unknown; no retry")
            continue
        req = load(receipt)["messageId"]
        if not any(m.get("payload", {}).get("requestId") == req for m in messages):
            chats = orca("bot", "chats", "--bot", t["id"], "--all")["chats"]
            matches = [c for c in chats if (c.get("title") or "").endswith(row["subject"])]
            if len(matches) == 1:
                session = matches[0]["id"]
                transcript = orca("agent", "read", "orca_session_id:" + session)
                prompts = [v["text"] for v in transcript["entries"] if v.get("role") == "user"]
                state = next(
                    (
                        a.get("state")
                        for a in orca("agent", "list")["agents"]
                        if a["orcaSessionId"] == session
                    ),
                    None,
                )
                if (
                    state == "done"
                    and not transcript["limited"]
                    and len(prompts) == 1
                    and req in prompts[0]
                    and row["body"] in prompts[0]
                    and transcript["agent"] == t["agent"]
                    and not any(v.get("role") == "assistant" for v in transcript["entries"])
                ):
                    marker = slot / "missing.json"
                    if not marker.exists():
                        with marker.open("x") as stream:
                            json.dump(
                                dict(
                                    status="done_without_answer",
                                    request=req,
                                    session=digest(session),
                                    checked=time.time(),
                                ),
                                stream,
                            )
                    print(n, "done without answer; no retry")
                    continue
            print(n, "pending")
            continue
        mailbox = orca("orchestration", "inbox", "--terminal", handle, "--limit", "20", "--full")
        try:
            answer = _inbox_reply(
                mailbox["messages"], handle, dict(request=digest(req)), t, row["body"], orca
            )
        except ValueError as exc:
            print(n, "pending verification", str(exc))
            continue
        if answer:
            with reply.open("x") as f:
                json.dump(dict(answer=answer, request=req, received=time.time()), f)
            print(n, "received")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--field", type=Path, required=True)
    p.add_argument("--terminal", type=Path, required=True)
    p.add_argument("--prepare", type=Path)
    p.add_argument("--confirm")
    p.add_argument("--positions", type=int, nargs="+", default=[])
    p.add_argument("--confirmed-no-extra-charge", type=int, nargs="+", default=[])
    p.add_argument("--read-only", action="store_true")
    args = p.parse_args()
    if args.prepare:
        prepare(args.folder, args.field, args.terminal, args.prepare)
    else:
        execute(
            args.folder,
            args.field,
            args.terminal,
            args.confirm,
            args.positions,
            args.confirmed_no_extra_charge,
            args.read_only,
        )
