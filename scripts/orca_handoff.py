"""Optional, operator-run relay for a single confirmed task. Never started by the workbench."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

from nivri.cli import home
from nivri.connect import agent
from nivri.handoff import live
from nivri.store import database, digest, encode, fields, require, utc


def orca(*args, body=None):
    executable = os.getenv("ORCA_CLI_COMMAND") or (
        "orca-dev"
        if os.getenv("ORCA_DEV_REPO_ROOT")
        else "orca-ide"
        if sys.platform.startswith("linux")
        else "orca"
    )
    result = subprocess.run(
        [executable, *args, "--json"],
        input=(body or "").encode("utf8"),
        capture_output=True,
        timeout=45,
        check=False,
    )
    require(result.returncode == 0, "Orca 操作未获确认，请核对原会话，不要重复投递")
    doc = json.loads(result.stdout)
    require(doc.get("ok"), "Orca 未确认操作")
    return doc["result"]


def verify(messages, target, request, body, call):
    """Only a reply to this message in a completed new conversation is usable."""
    related = [m for m in messages if m.get("payload", {}).get("requestId") == request]
    if not related:
        return None
    require(len(related) == 1, "出现多份相关回复，请人工核查")
    answer = related[0]
    sender = answer["from"]
    require(
        answer["payload"].get("botAnswer", {}).get("from") == target["name"]
        and re.fullmatch(r"orca_session_id:[a-fA-F0-9-]{36}", sender),
        "回答方与选定成员不符",
    )
    history = call("agent", "read", sender)
    require(
        history["orcaSessionId"] == sender.split(":", 1)[1]
        and history["kind"] == "chat"
        and history["agent"] == target["agent"]
        and not history["limited"],
        "无法核实完整的新会话",
    )
    if history.get("state") == "working":
        return None
    prompts = [e["text"] for e in history["entries"] if e.get("role") == "user"]
    require(
        history.get("state") == "done"
        and len(prompts) == 1
        and request in prompts[0].replace(body, "")
        and ("\n" + body + "\n") in ("\n" + prompts[0] + "\n"),
        "未能匹配本次输入或不是独立新会话",
    )
    fields(answer, "body")
    return answer["body"], digest(sender)


def relay(path, role, job, bot, confirm_send=None, *, call=orca, attempts=60):
    require(path.is_file(), "找不到个人库")
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,100}", bot), "请使用本机 Bot 编号")
    bots = call("bot", "list")["bots"]
    matches = [b for b in bots if b["id"] == bot and b["paused"] is False]
    require(len(matches) == 1, "未找到唯一可用的本机 Bot")
    target = matches[0]
    require(sum(b["name"] == target["name"] for b in bots) == 1, "同名成员无法区分回信")
    with database(path) as s:
        available = agent(s, role, dict(op="handoff_list"))
        require(
            any(x["job"] == job and not x["review"] for x in available),
            "只能选择指定成员可领取的执行任务",
        )
        row = s.by_id("handoff", job)
        view = dict(
            job=job,
            role=role,
            member=s.by_id("member", row["member_id"])["name"],
            target=target["name"],
            provider=target["agent"],
            deadline=row["deadline"],
            request_hash=row["request_hash"],
        )
        fingerprint = digest(["new", str(path.resolve()), row, bot, view])
    if confirm_send is None:
        return dict(view, confirm=fingerprint, sent=False)

    require(confirm_send == fingerprint, "成员或任务已变化，请重新核对")
    require(not call("orchestration", "check", "--peek")["messages"], "请使用没有未读消息的独立终端")
    with database(path) as s:
        require(s.by_id("handoff", job) == row, "派工记录已变化")
        packet = agent(s, role, dict(op="handoff_claim", job=job))
        require(digest(packet["message"]) == view["request_hash"], "资料已变化")
    # A committed claim prevents resending, including after a lost CLI response.
    sent = call(
        "orchestration",
        "send",
        "--to",
        "bot:" + bot,
        "--chat",
        "new",
        "--type",
        "question",
        "--subject",
        f"Nivri · 任务 {job}",
        "--body-file",
        "-",
        body=packet["message"],
    )
    fields(sent, "messageId")
    for attempt in range(attempts):
        if attempt:
            time.sleep(4)
        require(utc() < datetime.fromisoformat(packet["deadline"]), "已到领取期限")
        with database(path) as s:
            require(live(s, job)["status"] == "claimed", "任务已撤回或失效")
        result = verify(
            call("orchestration", "check", "--peek")["messages"],
            target,
            sent["messageId"],
            packet["message"],
            call,
        )
        if not result:
            continue
        text, session = result
        with database(path) as s:
            saved = agent(
                s,
                role,
                dict(op="handoff_reply", job=job, claim=packet["claim"], text=text, result="done"),
            )
            s.put(
                "handoff_transport",
                str(job),
                receipt=saved["id"],
                session=session,
                request=digest(sent["messageId"]),
                recipient=digest(bot),
                answer=digest(text.strip()),
            )
        return {"id": saved["id"], "job": job, "confirmed_reply": True}
    raise TimeoutError("未核实回信，请检查原会话，不要重发")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", type=int, required=True)
    parser.add_argument("--job", type=int, required=True)
    parser.add_argument("--bot-id", required=True)
    parser.add_argument("--confirm-send", help="仅在本人确认本次外发、目标与用量后填写预览摘要")
    args = parser.parse_args()
    if args.confirm_send is not None and not os.getenv("ORCA_TERMINAL_HANDLE"):
        parser.error("请在自己的独立 Orca 终端核对并执行")
    try:
        print(
            encode(
                relay(home() / "personal.sqlite3", args.role, args.job, args.bot_id, args.confirm_send)
            )
        )
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        # Never echo host JSON, prompts, handles or credentials on failure.
        reason = str(error) if type(error) is ValueError else type(error).__name__
        sys.exit(f"{reason}。请在原待办和宿主核对进度，未确认前不要再次投递。")


if __name__ == "__main__":
    main()
