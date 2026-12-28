"""Exact UTF-8 message pins for pre-approved external tasks. No transport or grant."""

import hashlib
import re
import unicodedata

from .store import require


def _start(text):
    parts = unicodedata.normalize("NFKC", text).split(maxsplit=1)
    return parts[0].casefold() if parts else ""


def _check(text, expected):
    require(
        type(expected) is str
        and re.fullmatch(r"[a-f0-9]{64}", expected)
        and type(text) is str
        and text == text.strip()
        and all(c == "\n" or c.isprintable() for c in text)
        and hashlib.sha256(text.encode("utf8")).hexdigest() == expected,
        "原文与指定的 SHA-256 不符，或包含不可见字符。请核对原始文本和换行",
    )
    ref, _, body = text.partition(" ")
    require(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{7,63}", ref)
        and any(c.isdigit() for c in ref)
        and body.strip(),
        "原文需以 8–64 位含数字的英文编号和一个空格开头",
    )
    return ref


def prepare(s, d, item, job):
    if job.get("parent"):
        return
    pin = "wire_sha256" in d
    require(job.get("mode") != "grok_hook" or pin, "例行任务仅接受已核对的编号原文")
    if pin:
        require(
            job.get("mode") in ("muse", "grok", "grok_chat", "grok_hook", "orca"),
            "原文核对仅用于已绑定的外部助手",
        )
        require(
            not job["memory_ids"] and not {"lesson", "json_object", "json_fields"}.intersection(d),
            "核对原文时不能附加记忆、方法或格式提示",
        )
        original = d["message"] if d["op"] == "handoff_draft" else item["message"]
        ref = _check(original, d["wire_sha256"])
        require(original == item["message"], "原文已发生变化，请重新核对")
        job.update(wire_sha256=d["wire_sha256"], wire_ref=ref)
        if job["mode"] != "orca":
            job["reference"] = ref
    # Check all past attempts, including stopped grants, across projects and recipients.
    key = _start(item["message"])
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{7,63}", key) or not any(c.isdigit() for c in key):
        return
    previous = set()
    for old in s.get("handoff"):
        if old.get("parent"):
            continue
        require(
            key != old.get("wire_ref", "").casefold(),
            "该原文编号已使用，请核对原任务，不能重复派工",
        )
        if pin:
            require(old.get("reference", "").casefold() != key, "该编号对应已有任务")
            previous.add(old["note"])
    if previous:
        for note in s.get("note"):
            if note["id"] in previous:
                require(
                    _start(note["message"]) != key,
                    "该编号对应已有任务，不再生成新的投递",
                )
                previous.remove(note["id"])
                if not previous:
                    break
        require(not previous, "原任务不完整，无法核对编号")


def verify(job, body):
    if "wire_sha256" not in job:
        return False
    ref = _check(body, job["wire_sha256"])
    require(
        job.get("wire_ref") == ref
        and job.get("mode") in ("muse", "grok", "grok_chat", "grok_hook", "orca")
        and (job["mode"] == "orca" or job.get("reference") == ref),
        "原文编号或接收渠道不一致",
    )
    return True
