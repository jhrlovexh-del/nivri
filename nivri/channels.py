"""Owner-mediated drafts and observations. No transport, account or credential access."""

import hashlib
import re
import unicodedata
from http import HTTPStatus
from urllib.parse import quote, urlencode

from . import wire
from .evidence import locator
from .store import digest, fields, integer, require

MODES = ("muse", "grok", "grok_chat", "grok_hook")
OPS = ("channel_draft", "channel_open", "channel_record", "channel_check")
NEXT = {"draft": ("ack", "failed"), "ack": ("running", "failed"), "running": ("done", "failed")}


STATUS_WORDS = {item.phrase.casefold() for item in HTTPStatus} | {"success", "done"}


def looks_like_response(label):
    """Reject recognizable status lines and links. This cannot authenticate an ID."""
    label = unicodedata.normalize("NFKC", label)
    if re.search(r"(?i)://|^(?:mailto:|//|www\.|(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?/)", label):
        return True
    if re.match(r"(?i)^(?:http(?:/[\d.]+)?|status|code)[\s:=]+\d{3}\b", label) or re.match(
        r"(?i)^http(?:/[\d.]+)?\d{3}(?:$|\s)", label
    ):
        return True
    match = re.fullmatch(r"(\d{3})\s*(.*)", label)
    return bool(match and (not match[2] or " ".join(match[2].casefold().split()) in STATUS_WORDS))


def target(mode, recipient):
    require(mode in MODES and type(recipient) is str, "未知草稿渠道或接收人")
    if mode == "grok_hook":
        require(
            re.fullmatch("[0-9a-f]{64}", recipient),
            "请只填例行任务地址的本机 SHA-256，不要填链接或密钥",
        )
        return dict(recipient=recipient)
    if mode == "grok_chat":
        require(re.fullmatch("[0-9a-f]{64}", recipient), "请从私聊重新复制对话 ID 核对本机摘要")
        return dict(recipient=recipient)
    pattern = r"[a-zA-Z0-9_.+-]{1,64}@muse\.ai" if mode == "muse" else r"[A-Za-z0-9_-]{1,100}"
    require(re.fullmatch(pattern, recipient), "请核对助手专属地址或 Bot 编号")
    return dict(recipient=recipient)


def check_known_chat(s, mode, recipient):
    if mode != "grok":
        return
    # A conversation ID is not a Bot ID. Remember this even after a revocation.
    possible = {recipient, hashlib.sha256(recipient.encode()).hexdigest()}
    for row in s.get("binding"):
        if row.get("mode") == "grok_chat":
            require(
                row["target"]["recipient"] not in possible,
                "这是登记过的对话 ID 或其指纹，不能用作 Bot 编号",
            )


def wrap(s, job, body):
    pinned = wire.verify(job, body)
    if job.get("mode") not in MODES:
        return body
    if "reference" not in job:
        last = s.last("handoff", None)
        stamp = [job["binding_id"], job["deadline"], last and last["id"], body]
        job["reference"] = "Nivri-" + digest(stamp)[:20]
    message = body if pinned else job["reference"] + " " + body
    if job["mode"] == "grok":
        require(
            len(message.encode("utf-16-le")) <= 2000 and "\n" not in message and "\r" not in message,
            "Grok Bot 草稿只接受单行，含编号最多 1000 个字符。请缩短或移除换行，不能截断",
        )
    return message


def history(s, job):
    if job.get("mode") not in MODES:
        return None
    events = list(s.get("channel_event", str(job["id"])))
    result = s.last("routine_result", str(job["id"])) if job["mode"] == "grok_hook" else None
    return dict(
        phase=events[-1]["phase"] if events else "ready",
        events=events,
        opened=bool(s.last("channel_open", str(job["id"]))),
        **(
            {"transport": result["outcome"] if result else "unconfirmed"}
            if job["mode"] == "grok_hook" and events
            else {}
        ),
    )


def draft_uri(mode, recipient, reference, text):
    """Encode for the selected application. This function never opens the URL."""
    require(mode in ("muse", "grok"), "此渠道不支持应用链接")
    target(mode, recipient)
    if mode == "muse":
        return (
            "mailto:" + recipient + "?" + urlencode(dict(subject=reference, body=text), quote_via=quote)
        )
    return "grokbot://app/v1/prompt?" + urlencode(dict(id=recipient, text=text), quote_via=quote)


def _draft(s, job, cmd):
    from .handoff import _message, _request

    opening = cmd["op"] == "channel_open"
    if job["mode"] == "grok_chat":
        require(
            not opening
            and job["channel"]["phase"] == "ready"
            and set(cmd) == {"op", "job", "conversation"}
            and cmd["conversation"] == job["recipient"],
            "请核对原私聊。仅可在本机生成一次草稿，不能打开应用链接",
        )
    elif opening:
        require(
            set(cmd) == {"op", "job", "reference", "checked"}
            and cmd["checked"] is True
            and cmd["reference"] == job["reference"]
            and job["channel"]["phase"] == "draft"
            and not job["channel"]["opened"],
            "请核对原任务，不能重复打开",
        )
    else:
        require(
            set(cmd) == {"op", "job"} and job["channel"]["phase"] == "ready", "草稿已取过，请核对原任务"
        )
    text = _message(s, _request(s, job["project"], job["note"]), job)
    require(digest(text) == job["request_hash"], "内容已变化，请重新预览")
    recipient = job["recipient"]
    target(job["mode"], recipient)
    check_known_chat(s, job["mode"], recipient)
    packet = dict(job=job["id"], reference=job["reference"], recipient=recipient, message=text)
    if not opening:
        s.put("channel_event", str(job["id"]), phase="draft", mode=job["mode"])
        return packet
    uri = draft_uri(job["mode"], recipient, job["reference"], text)
    s.put("channel_open", str(job["id"]), mode=job["mode"])
    return dict(packet, uri=uri)


def action(s, space, cmd):
    from .handoff import live

    require(space == "personal", "外部助手仅限个人区")
    job = live(s, integer(cmd["job"], 1))
    require(
        job.get("mode") in MODES
        and job["status"] in ("ready", "claimed", "submitted", "failed", "format_error"),
        "请核对原任务，授权已失效或渠道不符",
    )
    if cmd["op"] in ("channel_draft", "channel_open"):
        require(job["mode"] != "grok_hook", "仅供本人用命令行单次确认。不能打开应用或手工另取草稿")
        return _draft(s, job, cmd)
    require(cmd["op"] in ("channel_record", "channel_check"), "请核对登记操作")
    check_only = cmd["op"] == "channel_check"
    fields(cmd, "phase proof recipient reference")
    phase = cmd["phase"]
    final = phase in ("done", "failed")
    keys = {"op", "job", "recipient", "reference", "phase", "proof", "checked"}
    require(set(cmd) == (keys | {"text"} if final else keys), "请仅登记本步骤的凭据")
    require(
        cmd["checked"] is True
        and cmd["recipient"] == job["recipient"]
        and cmd["reference"] == job["reference"],
        "请在原渠道核对接收人、来源和任务编号",
    )
    proof = cmd["proof"]
    label = locator(proof)
    require(
        6 <= len(proof) <= 180
        and proof == proof.strip()
        and proof.isprintable()
        and 6 <= len(label) <= 180
        and label.isprintable()
        and not looks_like_response(label),
        "请记录原渠道中可重新定位的唯一事件编号，不能只填状态码",
    )
    if final:
        fields(cmd, "text")
        require(len(cmd["text"]) <= 1000, "请保留原文，超长结果暂不支持")
    key = str(job["id"])
    fingerprint = digest(dict(cmd, op="channel_record"))
    # A delayed retransmission may arrive after subsequent steps. Check the
    # current grant above before disclosing even an existing receipt number.
    matches = [e for e in job["channel"]["events"] if e.get("fingerprint") == fingerprint]
    if matches:
        problem = "本机记录与原申请不一致，请核对原件，不要重发"
        require(len(matches) == 1, problem)
        prior = matches[0]
        require(
            prior.get("phase") == phase
            and prior.get("proof") == proof
            and prior.get("mode") == job["mode"],
            problem,
        )
        require(
            not any(
                e["id"] != prior["id"]
                and e.get("mode") == job["mode"]
                and locator(e.get("proof", "")) == label
                for e in s.get("channel_event")
            ),
            problem,
        )
        if final:
            replies = list(s.get("handoff_reply", key))
            require(
                len(replies) == 1
                and replies[0]["id"] > prior["id"]
                and replies[0].get("result") == phase
                and replies[0].get("text") == cmd["text"],
                problem,
            )
        if check_only:
            return dict(state="recorded", id=prior["id"])
        return dict(id=prior["id"], duplicate=True)
    require(phase in NEXT.get(job["channel"]["phase"], ()), "请按原任务顺序登记，不可重放或覆盖")
    require(
        not any(
            e["mode"] == job["mode"] and locator(e.get("proof", "")) == label
            for e in s.get("channel_event")
        ),
        "此凭据已登记，不能用于另一事件",
    )
    if check_only:
        return dict(state="available")
    result = s.put(
        "channel_event", key, phase=phase, mode=job["mode"], proof=proof, fingerprint=fingerprint
    )
    if final:
        from .incident import handoff_result

        receipt = dict(result=phase, text=cmd["text"])
        reply = s.put("handoff_reply", key, **receipt)
        handoff_result(s, job, reply["id"], receipt)
    return result
