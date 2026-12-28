"""Optional, operator-run relay for a single confirmed task. Never started by the workbench."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

from nivri import handoff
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
        and re.search(
            r"(?<![A-Za-z0-9_-])" + re.escape(request) + r"(?![A-Za-z0-9_-])",
            prompts[0].replace(body, ""),
        )
        and ("\n" + body + "\n") in ("\n" + prompts[0] + "\n"),
        "未能匹配本次输入或不是独立新会话",
    )
    fields(answer, "body")
    # A chat's final visible text may be an acknowledgement. Never substitute
    # it for mail or persist the transcript in the personal database.
    last = next(
        (e.get("text") for e in reversed(history["entries"]) if e.get("role") == "assistant"),
        None,
    )
    comparison = "unavailable" if not last else "same" if last == answer["body"] else "different"
    # Only explicit runtime metadata is evidence. Older clients may omit it.
    identity = [history.get(k) for k in ("agent", "accountId", "model", "agentVersion")]
    environment = digest(identity) if all(isinstance(x, str) and x.strip() for x in identity) else None
    return answer["body"], digest(sender), comparison, environment


def _target(bot, call):
    require(re.fullmatch(r"[A-Za-z0-9_-]{1,100}", bot), "请使用本机 Bot 编号")
    bots = call("bot", "list")["bots"]
    matches = [b for b in bots if b["id"] == bot and b["paused"] is False]
    require(len(matches) == 1, "未找到唯一可用的本机 Bot")
    target = matches[0]
    require(sum(b["name"] == target["name"] for b in bots) == 1, "同名成员无法区分回信")
    return target


def _receipt(row, *, duplicate=False):
    result = dict(id=row["reply"]["id"], job=row["id"], confirmed_reply=True, status=row["status"])
    if duplicate:
        result["duplicate"] = True
    if row["format_check"]:
        result.update({k: row["format_check"][k] for k in ("syntax", "fields")})
    return result


def _transport(s, job, receipt, session, sent, text, comparison, environment=None):
    require(
        not any(
            t["request"] == sent["request"] or t["session"] == session
            for t in s.get("handoff_transport")
        ),
        "已有派工使用了这次会话或请求",
    )
    reply = s.by_id("handoff_reply", receipt)
    s.put(
        "handoff_transport",
        str(job),
        receipt=receipt,
        session=session,
        request=sent["request"],
        recipient=sent["recipient"],
        answer=digest(reply["text"]),
        envelope=digest(text),
        assistant_match=comparison,
        environment=environment,
    )
    return _receipt(live(s, job))


def relay(path, role, job, bot, confirm_send=None, *, call=orca, attempts=60):
    require(path.is_file(), "找不到个人库")
    with database(path) as s:
        row = s.by_id("handoff", job)
        require(
            row and row.get("mode") in (None, "orca") and row.get("recipient", bot) == bot,
            "本次未选择该外部接收人",
        )
        available = agent(s, role, dict(op="handoff_list"))
        require(
            any(x["job"] == job and not x["review"] for x in available),
            "只能选择指定成员可领取的执行任务",
        )
    target = _target(bot, call)
    with database(path) as s:
        require(live(s, job)["status"] == "ready", "派工已失效")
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
        packet = handoff.agent_action(s, role, dict(op="handoff_claim", job=job), relay_bot=bot)
        require(digest(packet["message"]) == view["request_hash"], "资料已变化")
    # A committed claim prevents resending, including after a lost CLI response.
    terminal = os.getenv("ORCA_TERMINAL_HANDLE", "")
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
    with database(path) as s:
        claim = s.last("handoff_claim", str(job))
        require(claim and claim["fingerprint"] == digest(packet["claim"]), "原领取记录已变化")
        binding = dict(
            request=digest(sent["messageId"]),
            recipient=digest(bot),
            name=digest(target["name"]),
            provider=digest(target["agent"]),
            terminal=digest(terminal),
            claim=claim["id"],
            request_hash=view["request_hash"],
        )
        s.put("handoff_sent", str(job), **binding)

    def recovered(s):
        # A concurrent inbox check may have finished this exact request.
        # Recheck the full binding before returning any saved receipt.
        row = live(s, job)
        if row["reply"]:
            original, _, duplicate = _binding(s, role, job, bot, terminal)
            require(original["request"] == binding["request"], "原投递已变化")
            return duplicate
        require(row["status"] == "claimed", "任务已撤回或失效")
        return None

    for attempt in range(attempts):
        if attempt:
            time.sleep(4)
        require(utc() < datetime.fromisoformat(packet["deadline"]), "已到领取期限")
        with database(path) as s:
            if receipt := recovered(s):
                return receipt
        result = verify(
            call("orchestration", "check", "--peek")["messages"],
            target,
            sent["messageId"],
            packet["message"],
            call,
        )
        if not result:
            continue
        text, session, comparison, environment = result
        with database(path) as s:
            saved = agent(
                s,
                role,
                dict(op="handoff_reply", job=job, claim=packet["claim"], text=text, result="done"),
            )
            if saved.get("duplicate"):
                current = live(s, job)
                require(current["matched"], "已有其他回执")
                return _receipt(current, duplicate=True)
            return _transport(s, job, saved["id"], session, binding, text, comparison, environment)
    with database(path) as s:
        if receipt := recovered(s):
            return receipt
    raise TimeoutError("未核实回信，请检查原会话，不要重发")


def _binding(s, role, job, bot, terminal):
    row = live(s, job)
    key = str(job)
    records = list(s.get("handoff_sent", key))
    claims = list(s.get("handoff_claim", key))
    require(len(records) == len(claims) == 1, "没有唯一的发送与领取凭据")
    sent = records[0]
    require(
        sum(r["request"] == sent["request"] for r in s.get("handoff_sent")) == 1,
        "同一请求关联了多项派工",
    )
    require(
        not row["parent"]
        and row["role"] == role
        and sent["recipient"] == digest(bot)
        and terminal
        and sent["terminal"] == digest(terminal)
        and sent["claim"] == claims[0]["id"] < sent["id"]
        and sent["request_hash"] == row["request_hash"],
        "终端、成员或原派工不符",
    )
    if row["reply"]:
        proof = s.last("handoff_transport", key)
        require(
            row["status"] in ("submitted", "format_error")
            and row["matched"]
            and proof["request"] == sent["request"]
            and proof["recipient"] == sent["recipient"],
            "已有其他回执",
        )
        return sent, None, _receipt(row, duplicate=True)
    require(row["status"] == "claimed" and not s.last("handoff_transport", key), "派工已撤回或失效")
    item = handoff._request(s, row["project"], row["note"])
    body = handoff._message(s, item, row)
    require(digest(body) == sent["request_hash"], "原派工内容已变化")
    return sent, body, None


def _inbox_reply(messages, terminal, sent, target, body, call):
    candidates = []
    for message in messages:
        thread = message.get("thread_id")
        try:
            payload = json.loads(message.get("payload", ""))
        except (TypeError, ValueError):
            payload = None
        request = payload.get("requestId") if isinstance(payload, dict) else None
        if sent["request"] not in (digest(thread), digest(request)):
            continue
        require(
            message.get("type") == "status"
            and thread == request
            and message.get("to_handle") == terminal
            and isinstance(payload.get("botAnswer"), dict)
            and isinstance(message.get("from_handle"), str),
            "回信线程、收件终端或发送方不符",
        )
        candidates.append(
            {"from": message["from_handle"], "payload": payload, "body": message.get("body")}
        )
    require(len(candidates) == 1, "未找到唯一对应的回信，请在原终端核对")
    result = verify(candidates, target, candidates[0]["payload"]["requestId"], body, call)
    require(result, "原会话尚未完成")
    return result


def resume(path, role, job, bot, terminal, *, call=orca):
    """Read the original terminal's inbox without consuming mail, claiming or resending."""
    require(path.is_file(), "找不到个人库")
    with database(path) as s:
        sent, body, existing = _binding(s, role, job, bot, terminal)
        if existing:
            return existing
    target = _target(bot, call)
    require(
        sent["provider"] == digest(target["agent"]) and sent["name"] == digest(target["name"]),
        "原成员或提供方已变化",
    )
    mailbox = call("orchestration", "inbox", "--terminal", terminal, "--limit", "20", "--full")
    text, session, comparison, environment = _inbox_reply(
        mailbox["messages"], terminal, sent, target, body, call
    )
    with database(path) as s:
        current, prompt, existing = _binding(s, role, job, bot, terminal)
        require(current == sent, "发送记录已变更")
        if existing:
            return existing
        require(prompt == body, "原派工内容已变化")
        saved = s.put(
            "handoff_reply", str(job), result="done", text=handoff.reply_text(live(s, job), text)
        )
        return _transport(s, job, saved["id"], session, sent, text, comparison, environment)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role", type=int, required=True)
    parser.add_argument("--job", type=int, required=True)
    parser.add_argument("--bot-id", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--confirm-send", help="仅在本人确认本次外发、目标与用量后填写预览摘要")
    mode.add_argument("--resume-terminal", help="只读取原终端的晚到回信，填写原终端句柄")
    mode.add_argument("--resume-here", action="store_true", help="仅在原投递终端核对晚到回信，不重发")
    args = parser.parse_args()
    if (args.confirm_send is not None or args.resume_here) and not os.getenv("ORCA_TERMINAL_HANDLE"):
        parser.error("请在自己的独立 Orca 终端核对并执行")
    try:
        params = (home() / "personal.sqlite3", args.role, args.job, args.bot_id)
        if args.resume_here:
            result = resume(*params, os.environ["ORCA_TERMINAL_HANDLE"])
        elif args.resume_terminal is not None:
            result = resume(*params, args.resume_terminal)
        else:
            result = relay(*params, args.confirm_send)
        print(encode(result))
    except TimeoutError:
        sys.exit(
            "未及时核实回信。请保留原终端，把 --confirm-send 及摘要换成 --resume-here 核对，不要重发。"
        )
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        # Never echo host JSON, prompts, handles or credentials on failure.
        reason = str(error) if type(error) is ValueError else type(error).__name__
        sys.exit(f"{reason}。请在原待办和宿主核对进度，未确认前不要再次投递。")


if __name__ == "__main__":
    main()
