"""Atomic local calculations. Never synthesize a worker, review or model receipt."""

import time

from .store import digest, require


def artifact(seal, event_id, elapsed):
    return dict(seal=seal, receipt=event_id, calls=0, proof=digest([seal, event_id, elapsed]))


def append(s, run, ledger, started):
    key = str(run["id"])
    event = s.put("mission_event", key, **ledger)
    elapsed = round(time.perf_counter() - started, 6)
    meta = artifact(ledger["seal"], event["id"], elapsed)
    s.put("mission_end", key, status="delivered", reason=None, seconds=elapsed, artifact=meta)
    return s.last("mission_end", key)


def verify(s, run, end, ledger, error):
    if "prior_calculation" in run:
        from . import calculation_lineage

        calculation_lineage.verify(s, run)
    return verify_entry(s, run, end, ledger, error)


def verify_entry(s, run, end, ledger, error):
    key = str(run["id"])
    events = list(s.get("mission_event", key))
    require(len(events) == 1 and end["status"] == "delivered" and end["reason"] is None, error)
    event = events[0]
    require(
        end["key"] == key
        and run["id"] < event["id"] < end["id"]
        and event["at"] == run["at"] == end["at"],
        error,
    )
    raw = {k: v for k, v in event.items() if k not in ("id", "at", "key")}
    require(digest(raw) == digest(ledger), error)
    elapsed = end["seconds"]
    require(type(elapsed) in (float, int) and 0 <= elapsed, error)
    meta = artifact(ledger["seal"], event["id"], elapsed)
    require(digest(end["artifact"]) == digest(meta), error)
    return meta
