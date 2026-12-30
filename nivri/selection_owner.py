"""The recommendation is immutable. Adoption is a separate decision by the chair."""

from . import selection_flow as flow
from . import selection_plan as plan
from .store import digest, fields, integer, require

OPS = ("mission_selection_sources", "mission_selection_decide")
CHOICES = ("采纳", "暂缓", "不采纳", "重开")
ERROR = "选型建议、来源或本人记录已变化，请刷新后核对。"


def log(s, run, seal):
    entries = []
    prior = None
    for row in s.get("selection_owner", str(run["id"])):
        body = {k: row[k] for k in ("choice", "reason", "reopen")}
        require(
            row["source"] == seal
            and row["prior"] == prior
            and digest([seal, prior, body]) == row["proof"],
            ERROR,
        )
        prior = row["id"]
        entries.append(dict(id=prior, at=row["at"], **body))
    return entries


def action(s, p, board, cmd, base):
    if cmd["op"] == OPS[0]:
        require(set(cmd) == base, ERROR)
        return dict(sources=plan.sources(s, p))
    require(
        set(cmd) == base | {"run", "prior", "seal", "choice", "reason", "reopen"}
        and not board.active
        and not board.runtime.active
        and not board.runtime.mission_busy,
        ERROR,
    )
    fields(cmd, "choice reason reopen")
    run = s.by_id("mission", integer(cmd["run"], 1))
    require(
        run
        and run["key"] == p["key"]
        and p["id"] == run["project_id"]
        and run.get("delivery") == "selection"
        and plan.live(s, run),
        ERROR,
    )
    end = s.last("mission_end", str(cmd["run"]))
    require(end and end["status"] == "delivered", ERROR)
    try:
        artifact = flow.verified(s, run, end)
        prior = log(s, run, artifact["seal"])
    except (IndexError, KeyError, ValueError, TypeError, ArithmeticError) as e:
        raise ValueError(ERROR) from e
    latest = prior[-1] if prior else None
    previous = latest and latest["id"]
    require(
        (cmd["prior"] is None or type(cmd["prior"]) is int)
        and cmd["prior"] == previous
        and cmd["seal"] == artifact["seal"],
        ERROR,
    )
    choices = CHOICES[:3] if not latest or latest["choice"] == "重开" else CHOICES[3:]
    require(cmd["choice"] in choices, "已记录的决定需要先由本人重开。")
    body = {k: cmd[k].strip() for k in ("choice", "reason", "reopen")}
    return s.put(
        "selection_owner",
        str(run["id"]),
        prior=previous,
        source=cmd["seal"],
        proof=digest([cmd["seal"], previous, body]),
        **body,
    )
