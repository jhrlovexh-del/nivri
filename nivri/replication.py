"""Check support without treating repeated material as independent replication."""

from collections import defaultdict

from .store import digest


def materials(s, jobs):
    """Local-only exact input keys. Strip a request label only on an intact pinned envelope."""
    from .wire import _check

    if not jobs:
        return {}
    wanted = {j["note"] for j in jobs}
    pinned = {}
    for job in jobs:
        if "wire_sha256" in job and not job.get("parent"):
            pinned[job["note"]] = job
    result = {}
    for n in wanted:
        row = s.by_id("note", n)
        if not row:
            continue
        message = row.get("message")
        if row.get("note_type") != "request" or not isinstance(message, str) or not message:
            continue
        if job := pinned.get(n):
            try:
                if _check(message, job["wire_sha256"]) != job.get("wire_ref"):
                    continue
            except ValueError:
                continue
            message = message.partition(" ")[2]
        result[n] = digest(message)
    return result


def _contrast(pairs):
    def changes(metric):
        return sum(b[metric] - a[metric] for a, b in pairs)

    losses = [sum(a["flags"][i] > b["flags"][i] for a, b in pairs) for i in range(6)]
    gains = [sum(a["flags"][i] < b["flags"][i] for a, b in pairs) for i in range(6)]
    elapsed = changes("elapsed_ms")
    ack = changes("ack_ms")
    return dict(
        pairs=len(pairs),
        elapsed_ms=elapsed,
        before_ack_ms=ack,
        after_ack_ms=elapsed - ack,
        losses=losses,
        gains=gains,
        errors_added=sum(max(0, b["errors"] - a["errors"]) for a, b in pairs),
    )


def sensitivity(pairs):
    """Drop every occurrence of one matched task, including other recipients, at once."""
    grouped = defaultdict(list)
    for pair in pairs:
        grouped[pair[0]["scope"][-1]].append(pair)
    blocks = list(grouped.values())
    full = _contrast(pairs)
    removed = [
        _contrast([p for other in blocks if other is not group for p in other])
        for group in blocks
        if len(blocks) > 1
    ]
    # Aggregates only. Do not export material, member, identifier or a stable digest.
    losses = [_contrast(group)["losses"] for group in blocks]
    return dict(
        materials=len(blocks),
        repeats=len(pairs) - len(blocks),
        affected=[sum(row[i] > 0 for row in losses) for i in range(6)],
        all_pairs=full,
        leave_one_out=removed,
        time_direction_stable=(
            all(r["elapsed_ms"] * full["elapsed_ms"] > 0 for r in removed) if removed else None
        ),
    )
