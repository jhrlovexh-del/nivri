"""Read-only chronology for an existing handoff, including its original claim."""

import re
from datetime import datetime

from . import handoff
from .store import require

BAD = "请核对认领、回件、期限和签收的先后顺序。"


def stamp(value):
    at = datetime.fromisoformat(value)
    require(at.utcoffset() is not None, BAD)
    return at


def ordered(*records):
    for a, b in zip(records, records[1:], strict=False):
        require(a["id"] < b["id"] and stamp(a["at"]) <= stamp(b["at"]), BAD)


def claimed(s, job):
    key = str(job["id"])
    (claim,) = s.get("handoff_claim", key)
    (reply,) = s.get("handoff_reply", key)
    require(reply == job["reply"] and re.fullmatch("[0-9a-f]{64}", claim["fingerprint"]), BAD)
    ordered(job, claim, reply)
    deadline = stamp(job["deadline"])
    require(stamp(reply["at"]) < deadline <= stamp(job["at"]) + handoff.WINDOW, BAD)
    return claim


def acceptance(s, review):
    """Reject even a repeated identical signature on a single review."""
    (signed,) = s.get("handoff_accept", str(review["id"]))
    require(
        signed["id"] == review["accepted"]
        and signed["parent"] == review["parent"]
        and signed["receipt"] == review["reply"]["id"],
        BAD,
    )
    return signed
