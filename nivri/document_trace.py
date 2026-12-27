"""Read-only deterministic replay of the actual task graph. Live work needs a separate owner action."""

from collections import deque
from math import isfinite

from . import connections, group_data, mission_flow, profiles, section_planning, task_models, writer_fit
from .roles import role_for
from .store import clean, digest, integer, require

VERSION = "document-1"
MISMATCH = "文稿的请求、分工、依赖、复核或终稿与记录不符。"
ERRORS = (ValueError, TypeError, KeyError, IndexError, ArithmeticError, mission_flow.Halt)


class Gap(Exception):
    """The next task has never been issued. No inference during inspection."""


def link(number, previous, kind, payload):
    return digest(
        [
            VERSION,
            number,
            previous["id"] if previous else 0,
            previous["link"] if previous else None,
            kind,
            payload,
        ]
    )


def check_links(run, events):
    if run.get("flow") != VERSION and run.get("delivery") not in ("brief", "group_tool"):
        return
    previous = None
    for row in events:
        body = {k: v for k, v in row.items() if k not in {"id", "key", "at", "action", "link"}}
        require(row["link"] == link(run["id"], previous, row["action"], body), MISMATCH)
        previous = row


def unresolved(events):
    sent = {e["id"] for e in events if e["action"] == "request"}
    acknowledged = [e["request"] for e in events if e["action"] == "response"]
    return len(sent) != len(acknowledged) or set(acknowledged) != sent


def archived_seats(s, run):
    """Rebuild historical bindings without consulting live providers or current permissions."""
    p = s.by_id("project", run["project_id"])
    require(p and p["id"] < run["id"] and p["key"] == run["key"], MISMATCH)
    seats = []
    for seat in run["roster"]:
        member = s.by_id("member", seat["member"])
        require(member and member["number"] == seat["role"], MISMATCH)
        binding = profiles.scoped(s, member, p, before=run["id"])
        require(
            binding["id"] == seat["binding"]
            and member["id"] < binding["id"] < run["id"]
            and binding["mode"] == "model"
            and profiles.bound_revision(s, binding, before=run["id"]) == seat["revision"],
            MISMATCH,
        )
        target = binding["target"]
        app = target.get("provider")
        require(
            "host" not in target and (not app or app == "codex" and run.get("subscription")), MISMATCH
        )
        lens = member["lens"]
        seats.append(
            dict(
                **seat,
                name=member["name"],
                lens=lens,
                specialty=role_for(lens).title,
                **(dict(timeout=connections.AppModel.timeout, tokens=0) if app else {}),
                **target,
            )
        )
    if "model_pair" in run:
        from .missions import choose

        require(
            run.get("subscription") is True
            and (run.get("delivery"), run.get("flow"))
            in (("text", VERSION), ("group_tool", group_data.PUBLIC)),
            MISMATCH,
        )
        seats = task_models.apply(s, seats, choose(p, seats), run["model_pair"], before=run["id"])
    previous = s.conn.execute(
        "select max(id) from entries where kind='mission' and ref=? and id<?", (p["key"], run["id"])
    ).fetchone()[0]
    parts = [p["id"], seats, previous]
    if "subscription" in run:
        parts.append(run["subscription"])
    stamp = digest(parts)
    if "writer_fit" in run:
        require(
            run.get("subscription") is False
            and run.get("flow") == VERSION
            and run.get("delivery") == "text",
            MISMATCH,
        )
        stamp = digest([stamp, run["writer_fit"]])
    require(len({a["role"] for a in seats}) == len(seats) and run["stamp"] == stamp, MISMATCH)
    return p, seats


class Replay:
    def __init__(self, run, events, assigned, live=None):
        self.run = run
        self.planning = run.get("planning")
        self.writer_hint = run.get("writer_hint")
        if "planning" in run:
            require(
                self.planning in (section_planning.VERSION, *section_planning.EDITOR_VERSIONS)
                and (
                    self.planning == section_planning.VERSION
                    or bool(section_planning.sections(run["goal"]))
                )
                and run.get("flow") == VERSION
                and run.get("subscription") is False,
                MISMATCH,
            )
        self.goal = run["goal"]
        self.lead, self.reviewer, self.crew = assigned
        require(self.lead["role"] == run["lead"] and self.reviewer["role"] == run["reviewer"], MISMATCH)
        self.remaining = deque(events)
        self.calls = 0
        self.live = live
        self.limit = integer(run["limit"], 5, mission_flow.MAX_CALLS)

    def reserve(self, n):
        require(self.calls + n <= self.limit, MISMATCH)
        if not self.remaining and self.live:
            self.live.reserve(n)

    def take(self, kind, **fields):
        if not self.remaining:
            raise Gap
        row = self.remaining.popleft()
        require(
            row["action"] == kind and all(row[name] == value for name, value in fields.items()),
            MISMATCH,
        )
        return row

    def event(self, kind, **data):
        if not self.remaining and self.live:
            return self.live.event(kind, **data)
        return self.take(kind, **data)["id"]

    def call(
        self,
        who,
        stage,
        instruction,
        materials,
        *,
        tokens,
        parents=None,
        part=0,
        schema=None,
        assignment=None,
    ):
        self.reserve(1)
        self.calls += 1
        if not self.remaining and self.live:
            return self.live.call(
                who,
                stage,
                instruction,
                materials,
                tokens=tokens,
                parents=parents,
                part=part,
                schema=schema,
                assignment=assignment,
            )
        remote = who.get("provider") == "codex"
        body = mission_flow.prompt(
            who["model"],
            who["tokens"],
            remote,
            stage,
            instruction,
            self.goal,
            materials,
            tokens,
            schema,
            assignment,
        )
        attrs = dict(stage=stage, role=who["role"], name=who["name"], model=who["model"], part=part)
        request = self.take(
            "request",
            **attrs,
            parents=parents or [],
            max_tokens=body["max_tokens"],
            request_hash=digest(body),
        )
        require(request.get("provider", "local") == who.get("provider", "local"), MISMATCH)
        require(self.remaining, MISMATCH)
        result = self.take("response", **attrs, request=request["id"])
        text = result["text"]
        if "finish" in result:
            require(
                self.planning in section_planning.LIMITED
                and not remote
                and result["finish"] == "length"
                and text == ""
                and stage in ("执行", "局部返工", "复核")
                and isfinite(result["seconds"])
                and result["seconds"] >= 0,
                MISMATCH,
            )
            for name in ("prompt_tokens", "completion_tokens"):
                if name in result:
                    require(type(result[name]) is int and result[name] >= 0, MISMATCH)
            return result
        require(
            type(text) is str
            and 0 < len(text) <= 8000
            and text.strip() == text
            and isfinite(result["seconds"])
            and result["seconds"] >= 0,
            MISMATCH,
        )
        clean(text)
        return result

    def recorded_batch(self, batch, work):
        # In the original run two local lanes may finish in either order.
        # Only reorder a complete request/response pair within this antichain.
        if self.remaining:
            count = min(len(batch) * 2, len(self.remaining))
            window = [self.remaining.popleft() for _ in range(count)]
            permitted = {t["index"] for t in batch}
            require(
                count % 2 == 0
                and all(
                    e["action"] in ("request", "response")
                    and e.get("stage") == "执行"
                    and e["part"] in permitted
                    for e in window
                ),
                MISMATCH,
            )
            pairs = {i: [e for e in window if e["part"] == i] for i in permitted}
            require(all(len(pair) in (0, 2) for pair in pairs.values()), MISMATCH)
            # A partial batch must be fully checked before any missing lane may execute.
            ordered = [t for t in batch if pairs[t["index"]]] + [
                t for t in batch if not pairs[t["index"]]
            ]
            self.remaining.extendleft(reversed([e for t in ordered for e in pairs[t["index"]]]))
        else:
            ordered = batch
        hits = {t["index"]: work(t) for t in ordered}
        return [hits[t["index"]] for t in batch]


def history(s, run, choose):
    require(run.get("flow") in (VERSION, None) and run.get("delivery", "text") == "text", MISMATCH)
    p, seats = archived_seats(s, run)
    require(all("_duties" not in seat for seat in seats), MISMATCH)
    assigned = choose(p, seats)
    if "writer_hint" in run:
        from .writer_transfer import validate

        require(assigned, MISMATCH)
        validate(s, run, p, assigned)
    if "writer_fit" in run:
        require(assigned, MISMATCH)
        writers, basis = writer_fit.prepare(s, assigned[2])
        require(basis and basis == run["writer_fit"], MISMATCH)
        assigned = (*assigned[:2], writers)
    events = list(s.get("mission_event", str(run["id"])))
    check_links(run, events)
    require(assigned and all(e["id"] > run["id"] for e in events) and not unresolved(events), MISMATCH)
    return events, assigned


def play(run, events, assigned, live=None):
    trace = Replay(run, events, assigned, live)
    result = mission_flow.run(trace)
    require(not trace.remaining, MISMATCH)
    return result


def certify(s, run, choose, artifact):
    events, assigned = history(s, run, choose)
    try:
        actual = play(run, events, assigned)
    except Gap:
        raise ValueError(MISMATCH) from None
    require(actual == artifact, MISMATCH)
    if run.get("flow") == VERSION:
        actual = dict(actual, trace=digest([run, events, actual]))
    return actual


def verified(s, run, end, choose):
    artifact = end["artifact"]
    require(
        isinstance(artifact, dict) and not end.get("reason") and end["status"] == "delivered", MISMATCH
    )
    reconstructed = certify(s, run, choose, {k: v for k, v in artifact.items() if k != "trace"})
    last = s.last("mission_event", str(run["id"]))
    require(reconstructed == artifact and last and last["id"] < end["id"], MISMATCH)
    draft = s.by_id("mission_event", artifact["draft"])
    return dict(artifact, text=draft["text"])


def resumable(s, run, choose):
    from .writing_memory import live

    require(
        run.get("flow") == VERSION
        and run.get("subscription") is False
        and live(s, run)
        and not s.last("mission_end", str(run["id"])),
        "只可接续未完成的本机文稿。",
    )
    events, assigned = history(s, run, choose)
    try:
        play(run, events, assigned)
    except Gap:
        pass
    return events, assigned
