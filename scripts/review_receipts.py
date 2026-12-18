"""Offline Orca receipt comparison. Reads an explicitly supplied private manifest on stdin.

Run only on trusted local databases and mailbox copies. No send, retry, model,
network, update or change of the active installation. Output is aggregate only.
"""

import json
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri import handoff
from nivri.store import Store, digest, encode, fields, integer, require, utc

ARMS = ("baseline", "candidate")


def _time(raw):
    dt = datetime.fromisoformat(raw)
    require(dt.utcoffset() is not None, "missing timezone")
    return dt


def _task(text, ref, method):
    # Preserve all material, the order and the location of each variable slot.
    require(len(text) <= 16000 and text.count(ref) == text.count(method) == 1, "ambiguous input")
    before, after = text.split(method)
    if ref in before:
        return digest(["ref-first", *before.split(ref), after])
    require(ref in after, "overlapping markers")
    return digest(["method-first", before, *after.split(ref)])


def _verify(s, entry, method):
    fields(entry, "ref")
    task = _task(entry["prompt"], entry["ref"], method)
    n = integer(entry["job"], 1)
    job = handoff.live(s, n)
    require(
        job["matched"]
        and not job["parent"]
        and job["status"] == "submitted"
        and job["request_hash"] == digest(entry["prompt"]),
        "not a current verified receipt",
    )
    sent = s.last("handoff_sent", str(n))
    proof = s.last("handoff_transport", str(n))
    m = entry["mail"]
    fields(m, "from_handle to_handle thread_id body")
    payload = json.loads(m["payload"])
    require(
        m["type"] == "status"
        and m["thread_id"] == payload["requestId"]
        and digest(m["thread_id"]) == sent["request"]
        and digest(m["to_handle"]) == sent["terminal"]
        and digest(payload["botAnswer"]["from"]) == sent["name"]
        and digest(m["from_handle"]) == proof["session"]
        and digest(m["body"]) == proof["envelope"]
        and handoff.reply_text(job, m["body"]) == job["reply"]["text"],
        "mail mismatch",
    )
    start, ack, end = map(_time, (entry["started"], entry["ack"], m["created_at"]))
    require(start <= ack <= end, "invalid time order")
    flags = entry["criteria"]
    require(
        type(flags) is list and len(flags) == 6 and all(integer(v, 0, 1) in (0, 1) for v in flags),
        "expected six binary scores",
    )
    return dict(
        scope=(sent["recipient"], sent["provider"], sent["name"], task),
        request=sent["request"],
        session=proof["session"],
        ref=entry["ref"],
        start=start,
        elapsed_ms=round((end - start).total_seconds() * 1000),
        ack_ms=round((ack - start).total_seconds() * 1000),
        quality=sum(flags),
        flags=flags,
        errors=integer(entry["errors"]),
    )


def _read(entry, method):
    path = Path(entry["db"]).absolute()
    require(not path.drive.startswith("\\\\") and path.is_file(), "local database required")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("pragma trusted_schema=off")
        conn.execute("pragma query_only=on")
        conn.execute("begin")
        return _verify(Store(conn, utc()), entry, method)


def compare(data):
    methods = data["methods"]
    fields(methods, "baseline candidate")
    require(
        set(methods) == set(ARMS) and methods["baseline"] != methods["candidate"],
        "different methods required",
    )
    entries = data["entries"]
    require(type(entries) is list and 1 <= len(entries) <= 200, "invalid number of entries")
    seen = set()
    groups = defaultdict(dict)
    counts = [0, 0]
    missing = [0, 0]
    for entry in entries:
        arm = entry["arm"]
        idx = ARMS.index(arm)
        counts[idx] += 1
        if entry.get("missing") is True:
            require(set(entry) == {"arm", "missing"}, "cannot discard receipt data")
            missing[idx] += 1
            continue
        row = _read(entry, methods[arm])
        for key in ("request", "session", "ref"):
            item = (key, row[key])
            require(item not in seen, "reused record")
            seen.add(item)
        group = groups[row["scope"]]
        require(arm not in group, "ambiguous pairing")
        group[arm] = row

    pairs = [(g[ARMS[0]], g[ARMS[1]]) for g in groups.values() if len(g) == 2]
    result = dict(
        issued=len(entries),
        issued_by_arm=counts,
        missing=missing,
        verified=len(entries) - sum(missing),
        pairs=len(pairs),
        unpaired=sum(len(g) == 1 for g in groups.values()),
        order=list(ARMS),
        decision="insufficient",
        adopted=False,
        independent_review=None,
        rework_ms=None,
        fees=None,
        owner_learning=None,
    )
    if not pairs:
        return result
    for field in ("elapsed_ms", "ack_ms", "quality", "errors"):
        result[field] = [sum(pair[i][field] for pair in pairs) for i in range(2)]
    result["after_ack_ms"] = [
        a - b for a, b in zip(result["elapsed_ms"], result["ack_ms"], strict=True)
    ]
    result["criteria"] = [
        [sum(pair[i]["flags"][j] for pair in pairs) for j in range(6)] for i in range(2)
    ]
    result["slower_pairs"] = sum(b["elapsed_ms"] > a["elapsed_ms"] for a, b in pairs)
    result["candidate_first"] = sum(b["start"] < a["start"] for a, b in pairs)
    result["regressions"] = sum(
        b["errors"] > a["errors"] or any(y < x for x, y in zip(a["flags"], b["flags"], strict=True))
        for a, b in pairs
    )
    before, after = result["elapsed_ms"]
    if result["regressions"] or after >= before:
        result["decision"] = "retain"
    elif not any(missing) and not result["unpaired"]:
        result["decision"] = "review"
    return result


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(8_000_001)
        require(len(raw) <= 8_000_000, "oversize")
        print(encode(compare(json.loads(raw))))
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OSError,
        sqlite3.Error,
        RecursionError,
        OverflowError,
    ):
        sys.exit("无法复核。请检查本机原件、任务、时序和评分。未发起投递。")
