"""Replay a local paired exam. No answer, rubric or draft leaves the room before closing."""

from . import blind_cases as bc
from .store import digest, integer, require

CHECK = "本轮题面、请求、成员或回件记录不完整，保留原记录。"
ERRORS = (ValueError, KeyError, IndexError, TypeError, ArithmeticError)
FAILURES = (
    "timeout",
    "cancelled",
    "wrong_model",
    "truncated",
    "invalid_reply",
    "invalid_format",
    "unavailable",
    "stale",
)


def fingerprint(run):
    return digest(
        {
            k: run[k]
            for k in (
                "key",
                "project_id",
                "proof",
                "version",
                "seats",
                "first",
                "cases",
                "seconds",
                "calls",
                "prior",
            )
        }
    )


def close_hash(run, requests, replies, reason, seconds):
    return digest([run, requests, replies, reason, seconds])


def data(s, run):
    return tuple(list(s.get(kind, str(run["id"]))) for kind in ("blind_request", "blind_reply"))


def seat_cost(asked, returned):
    partial = [r for r in returned if "prompt_tokens" in r and "completion_tokens" in r]
    return dict(
        requests=len(asked),
        known_tokens=sum(
            integer(r["prompt_tokens"]) + integer(r["completion_tokens"]) for r in partial
        ),
        missing_usage=len(asked) - len(partial),
        seconds=round(sum(r["elapsed"] for r in returned), 3),
        failures=sum(bool(r.get("error")) for r in returned) + len(asked) - len(returned),
    )


def parsed(case, reply):
    error = reply.get("error")
    if error:
        require(error in FAILURES, CHECK)
        if "text" in reply and error == "invalid_format":
            try:
                bc.parse(case, reply["text"])
            except ValueError:
                pass
            else:
                raise ValueError(CHECK)
        return dict(error=error, **({"text": reply["text"]} if "text" in reply else {}))
    return dict(answer=bc.parse(case, reply["text"]), text=reply["text"])


def verify(s, run, end):
    require(
        run["version"] == bc.VERSION
        and fingerprint(run) == run["seal"]
        and run["calls"] == bc.CALLS
        and run["seconds"] == bc.SECONDS
        and len(run["cases"]) == 6
        and len(run["seats"]) == 2,
        CHECK,
    )
    requests, replies = data(s, run)
    reason = end["reason"]
    require(
        end["seal"] == close_hash(run, requests, replies, reason, end["seconds"])
        and reason in ("finished", "stopped", "stale", "deadline", "error", "interrupted"),
        CHECK,
    )
    require(0 <= len(replies) <= len(requests) <= 12 and len(requests) - len(replies) <= 1, CHECK)
    if reason == "finished":
        require(len(requests) == len(replies) == 12, CHECK)
    order = bc.order(integer(run["first"], 0, 1))
    pairs = [[dict(error="unasked") for _ in range(2)] for _ in range(6)]
    last = run["id"]
    for i, ticket in enumerate(requests):
        j, side = order[i]
        case = run["cases"][j]
        seat = run["seats"][side]
        require(
            ticket["id"] > last
            and ticket["side"] == side
            and ticket["item"] == j
            and ticket["hash"] == digest(bc.body(case, seat))
            and ticket["role"] == seat["role"],
            CHECK,
        )
        last = ticket["id"]
        if i >= len(replies):
            pairs[j][side] = dict(error="unresolved")
            continue
        record = replies[i]
        require(
            record["request"] == last
            and record["id"] > last
            and record["side"] == side
            and record["elapsed"] >= 0
            and (record.get("error") or record["model"] == seat["model"]),
            CHECK,
        )
        last = record["id"]
        pairs[j][side] = dict(parsed(case, record), seconds=record["elapsed"])
    require(
        end["id"] > last
        and ((reason == "interrupted" and end["seconds"] is None) or end["seconds"] >= 0),
        CHECK,
    )
    score = bc.score(run["cases"], pairs)
    cost = seat_cost(requests, replies)
    cost.update(wall=end["seconds"], provider_calls=0, local_cost=None, planned=bc.CALLS)
    for index, row in enumerate(score["members"]):
        req = [v for v in requests if v["side"] == index]
        rsp = [v for v in replies if v["side"] == index]
        row.update(seat=run["seats"][index], cost=seat_cost(req, rsp))
    status = ("incomplete" if cost["failures"] else "complete") if reason == "finished" else reason
    return dict(
        id=run["id"],
        status=status,
        at=run["at"],
        version=run["version"],
        cost=cost,
        prior=run["prior"],
        seal=run["seal"],
        **score,
    )


def view(s, run, active):
    if not run:
        return None
    key = str(run["id"])
    end = s.last("blind_end", key)
    if end is None:
        req, replies = data(s, run)
        return dict(
            id=run["id"],
            status="running" if active == run["id"] else "unclosed",
            requests=len(req),
            returned=len(replies),
            limit=bc.CALLS,
        )
    try:
        return verify(s, run, end)
    except ERRORS:
        return dict(id=run["id"], status="blocked", reason=CHECK)
