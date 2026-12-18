"""Validate stored Orca bindings without fetching messages or granting access."""

import re
from collections import Counter, defaultdict

from .store import digest


def _index(s):
    groups = defaultdict(lambda: defaultdict(list))
    seen = Counter()
    for kind in ("claim", "sent", "reply", "transport"):
        for item in s.get("handoff_" + kind):
            groups[item["key"]][kind].append(item)
            for field in ("request", "session"):
                if isinstance(item.get(field), str):
                    seen[kind, field, item[field]] += 1
    return groups, seen


def _hash(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)


def source(s, job, cache):
    """Return local, pending, matched or disputed. This is a consistency check."""
    if "receipts" not in cache:
        cache["receipts"] = _index(s)
    groups, seen = cache["receipts"]
    rows = groups[str(job["id"])]
    remote = rows["sent"] or rows["transport"]
    if not remote:
        return "disputed" if job.get("mode") == "orca" and rows["reply"] else "local"
    if job["parent"] or job.get("mode") not in (None, "orca"):
        return "disputed"
    if len(rows["sent"]) != 1 or len(rows["claim"]) != 1:
        return "disputed"
    claim, sent = rows["claim"][0], rows["sent"][0]
    if not (
        job["id"] < claim["id"] < sent["id"]
        and claim["id"] == sent.get("claim")
        and sent.get("request_hash") == job["request_hash"]
        and all(_hash(sent.get(k)) for k in ("recipient", "provider", "terminal", "name", "request"))
        and seen["sent", "request", sent["request"]] == 1
        and (job.get("mode") != "orca" or digest(job["recipient"]) == sent["recipient"])
    ):
        return "disputed"
    if not rows["reply"] and not rows["transport"]:
        return "pending"
    # A local worker may report that it stopped before an envelope arrived.
    # Preserve the failed attempt; this never establishes a matched answer.
    if (
        not rows["transport"]
        and len(rows["reply"]) == 1
        and rows["reply"][0]["id"] > sent["id"]
        and rows["reply"][0].get("result") == "failed"
    ):
        return "failed"
    if len(rows["reply"]) != 1 or len(rows["transport"]) != 1:
        return "disputed"
    reply, proof = rows["reply"][0], rows["transport"][0]
    if not (
        sent["id"] < reply["id"] < proof["id"]
        and proof.get("receipt") == reply["id"]
        and reply["result"] == "done"
        and proof.get("answer") == digest(reply["text"])
        and proof.get("recipient") == sent["recipient"]
        and proof.get("request") == sent["request"]
        and _hash(proof.get("session"))
        and _hash(proof.get("envelope"))
        and seen["transport", "session", proof["session"]] == 1
        and seen["transport", "request", sent["request"]] == 1
        and (not job.get("json_object") or proof["envelope"] == proof["answer"])
    ):
        return "disputed"
    return "matched"
