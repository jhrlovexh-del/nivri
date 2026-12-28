"""Open an owner-visible, sealed two-member selection. Never issue a new request."""

from dataclasses import dataclass

from . import selection_data, selection_flow, selection_plan, selection_recall
from .store import integer, require

BAD = "无法核对本轮选型的原件、权限和交付摘要。"


@dataclass(frozen=True)
class Trace:
    run: dict
    end: dict
    task: selection_data.Problem
    artifact: dict
    requests: dict
    replies: dict


def read(s, run_id, seal):
    run = s.by_id("mission", integer(run_id, 1))
    end = s.last("mission_end", str(run_id))
    require(
        run
        and run.get("flow") == selection_data.VERSION
        and run.get("delivery") == "selection"
        and "pairing" in run
        and end
        and end["status"] == "delivered"
        and selection_plan.live(s, run)
        and selection_recall.live(s, run),
        BAD,
    )
    artifact = selection_flow.verified(s, run, end)
    require(artifact["seal"] == seal, BAD)
    task = selection_data.prepare(run["goal"], run["table"])
    requests = {}
    replies = {}
    for row in s.get("mission_event", str(run_id)):
        if row["action"] not in ("request", "response"):
            continue
        # Python equates True and 1. Do not let a malformed receipt inherit a seat.
        integer(row["role"], 1)
        integer(row["part"], 1)
        if row["action"] == "request":
            requests[row["id"]] = row
        else:
            source = requests[integer(row["request"], 1)]
            require(row["role"] == source["role"] and row["stage"] == source["stage"], BAD)
            replies[row["id"]] = row
    require(len(requests) == len(replies) == artifact["calls"], BAD)
    return Trace(run, end, task, artifact, requests, replies)
