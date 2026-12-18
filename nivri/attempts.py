"""Count authorized attempts and observed outcomes separately. No prompt text in the ledger."""

import unicodedata

from .store import digest


def family(text):
    # Conservative grouping for provisional repairs, never a guarantee of independence.
    folded = unicodedata.normalize("NFKC", text).casefold()
    return digest(
        "".join(
            ch for ch in folded if not ch.isspace() and not unicodedata.category(ch).startswith("P")
        )
    )


def record(s, initial, trial, checks):
    message = s.by_id("note", trial["note"])["message"]
    related = (
        "same" if message == initial else "near" if family(message) == family(initial) else "other"
    )
    reply = trial["reply"]
    exposed = bool(s.last("handoff_claim", str(trial["id"])))
    if trial.get("channel"):
        exposed = any(e["phase"] == "running" for e in trial["channel"]["events"])
    live = trial["status"] not in ("cancelled", "expired", "stale", "disputed")
    valid = [c for c in checks if c["reply"] and c["status"] not in ("stale", "disputed", "cancelled")]
    failed = bool(reply and reply["result"] == "failed")
    assessed = (
        live
        and not failed
        and any(c["status"] in ("accepted", "pass", "fail", "format_error") for c in valid)
    )
    return dict(
        job=trial["id"],
        status=trial["status"],
        family=related,
        started=exposed,
        receipt=reply and reply["id"],
        execution_failed=failed,
        reviews=[c["id"] for c in valid if c["parent"]],
        review_failures=[c["id"] for c in valid if c["parent"] and c["reply"]["result"] == "failed"],
        reviewed=any(c["parent"] and c["reply"]["result"] != "failed" for c in valid),
        assessed=assessed,
        method_errors=assessed and any(c["status"] in ("fail", "format_error") for c in valid),
        accepted=assessed and any(c["status"] == "accepted" for c in valid),
    )


def totals(records):
    keys = ("started", "execution_failed", "assessed", "reviewed", "method_errors", "accepted")
    return dict(issued=len(records), **{key: sum(row[key] for row in records) for key in keys})
