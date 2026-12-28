"""Commit an already reviewable result with its last reply. This module has no live job."""

from . import (
    brief_flow,
    brief_panel,
    document_trace,
    lab_flow,
    mission_flow,
    selection_flow,
    selection_panel,
    table_flow,
)
from .store import require

STAGES = {
    "text": "复核",
    "brief": brief_panel.REVIEW,
    "selection": selection_panel.REVIEW,
    "table": "核对数据",
    "bpsk": "实验复核",
}
ALLOWED = {
    "text": {"decision", "contributions"},
    "brief": {"brief_delivery"},
    "selection": {"selection_check", "selection_delivery"},
    "table": {"inspection"},
    "bpsk": {"inspection"},
}
BAD = "末轮复核不完整，未补写交付。"
FLOWS = {"brief": brief_flow, "selection": selection_flow, "table": table_flow, "bpsk": lab_flow}
FAILED = {
    "text": "document_mismatch",
    "brief": "brief_mismatch",
    "selection": "selection_mismatch",
    "table": "table_mismatch",
    "bpsk": "lab_mismatch",
}


class Committed(Exception):
    """The database transaction is durable. No more work belongs to this execution."""


class Tail:
    """Only deterministic local decisions may follow the last real review reply."""

    def __init__(self, store, run, reply):
        self.store = store
        self.run = run
        self.key = str(run["id"])
        self.kind = run.get("delivery", "text")
        self.previous = reply

    def append(self, action, data):
        if action not in ALLOWED[self.kind]:
            raise document_trace.Gap
        if self.kind == "brief" or self.run.get("flow") == document_trace.VERSION:
            data["link"] = document_trace.link(self.run["id"], self.previous, action, data)
        row = self.store.put("mission_event", self.key, action=action, **data)
        self.previous = self.store.by_id("mission_event", row["id"])
        return row["id"]


class Document(document_trace.Replay):
    def event(self, kind, **data):
        if self.remaining:
            return super().event(kind, **data)
        return self.tail.append(kind, data)


class Analysis(lab_flow.Session):
    def emit(self, action, **data):
        if self.history:
            return super().emit(action, **data)
        return self.tail.append(action, data)


def reconstruct(s, run, reply, choose):
    tail = Tail(s, run, reply)
    kind = tail.kind
    if kind == "text":
        events, assigned = document_trace.history(s, run, choose)
        replay = Document(run, events, assigned)
        replay.tail = tail
        artifact = mission_flow.run(replay)
        require(not replay.remaining and artifact["review"] == reply["id"], BAD)
        return document_trace.certify(s, run, choose, artifact)
    events = (
        brief_flow.historical(s, run) if kind == "brief" else list(s.get("mission_event", tail.key))
    )
    require(not document_trace.unresolved(events), BAD)
    session = Analysis(run, events)
    session.tail = tail
    # No job, no inference, no sandbox. Missing facts or further actions must stop here.
    artifact, evidence = FLOWS[kind].execute(session)
    require(not session.history, BAD)
    if kind == "brief":
        require(evidence["team"]["review"]["receipt"] == reply["id"], BAD)
        return brief_flow.certify(s, run, artifact)
    if kind == "selection":
        require(evidence["team"]["review"]["id"] == reply["id"], BAD)
    else:
        require(artifact["review"] == reply["id"], BAD)
    return artifact


def attempt(s, run, receipt, choose, checked_elapsed):
    """Preserve the actual reply even if planning needs more input or a repair."""
    kind = run.get("delivery", "text")
    key = str(run["id"])
    reply = s.last("mission_event", key)
    if not (
        kind in STAGES
        and reply
        and reply["id"] == receipt
        and reply["action"] == "response"
        and reply["stage"] == STAGES[kind]
        and reply["role"] == run["reviewer"]
        and not s.last("mission_end", key)
        and run == s.last("mission", run["key"])
    ):
        return False
    finished = False
    s.conn.execute("SAVEPOINT close_review")
    try:
        artifact = reconstruct(s, run, reply, choose)
        seconds = checked_elapsed()
        finished = True
        end = s.put(
            "mission_end",
            key,
            status="delivered",
            reason=None,
            artifact=artifact,
            seconds=seconds,
            committed_review=receipt,
        )
        # Apply the ordinary download verifier before allowing the end to become visible.
        saved = s.by_id("mission_end", end["id"])
        if kind == "text":
            document_trace.verified(s, run, saved, choose)
        else:
            FLOWS[kind].verified(s, run, saved)
        checked_elapsed()
    except (document_trace.Gap, *document_trace.ERRORS, AttributeError) as exc:
        s.conn.execute("ROLLBACK TO close_review")
        if finished:
            reason = (
                str(exc)
                if isinstance(exc, mission_flow.Halt) and str(exc) in ("cancelled", "deadline")
                else FAILED[kind]
            )
            s.put("mission_end", key, status="blocked", reason=reason, artifact=None, seconds=seconds)
            return True
        return False
    finally:
        s.conn.execute("RELEASE close_review")
    return True
