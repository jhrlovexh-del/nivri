"""Source snapshots, assignment boundaries and dependency checks for one recommendation."""

from . import (
    action_intent,
    evidence,
    intent_memory,
    selection_constraints,
    selection_memory,
    selection_pairing,
    selection_ruling,
    selection_witnesses,
    source_revisions,
)
from . import project_policy as policy
from . import selection_data as data
from .store import digest, encode, require

STALE = "用于选型的资料已撤回、更正或变更。请使用当前版本。"
BUDGET = 8


def plan(task, lead, reviewer, *, witness=False):
    catalog = {}
    nodes = []

    def add(name, inputs, output, role, labels, title):
        rule = policy.Rule(
            tuple(catalog[k].output for k in inputs), output, role, tuple(labels), data.VERSION
        )
        catalog[name] = rule
        nodes.append(dict(key=name, kind=name, after=inputs, instruction=title))

    add("read", [], "material", None, ["source", "unit"], "冻结本次目标与原始资料")
    gates = []
    for i, (field, (op, k, text)) in enumerate(task.limits.items()):
        key = f"gate{i + 1}"
        add(key, ["read"], "audit", None, ["boundary", "missing"], f"逐项核对 {field} {op} {text}")
        gates.append(key)
    add(
        "rank",
        ["read", *gates],
        "ranking",
        None,
        ["frontier", "tie"],
        "比较" + task.rank + "，保留并列",
    )
    add("independent", ["read"], "contrast", None, ["pairwise", "conflict"], "逐对核对候选及缺件")
    add("writer", ["read"], "opinion", "writer", ["identity", "quote"], "独立提出建议")
    add("critic", ["read"], "opinion", "critic", ["identity", "quote"], "独立提出建议")
    add(
        "comparison",
        ["rank", "independent", "writer", "critic"],
        "differences",
        None,
        ["seals", "comparison"],
        "核对建议与证据，判断是否需要追问",
    )
    add(
        "respond",
        ["comparison"],
        "answer",
        "pair",
        ["reference", "change"],
        "有分歧时交叉质疑并分别答复",
    )
    add(
        "amend",
        ["respond"],
        "draft",
        "writer",
        ["witness"],
        "核对追问中的原值，必要时由主笔更正并修订" if witness else "必要时按反例修订建议",
    )
    add(
        "review",
        ["amend"],
        "decision",
        "critic",
        ["different_model", "source"],
        "复核人更正自己的错引并独立复核末稿" if witness else "独立复核修订后的建议",
    )
    add(
        "release",
        ["review", "rank", "independent"],
        "selection",
        None,
        ["disagreement", "budget"],
        "保留异议并形成选型意见",
    )
    graph = policy.compile_plan(
        encode(dict(steps=nodes)), catalog, {"memo": "selection"}, {"memo": "release"}, limit=18
    )
    members = {"writer": [lead], "critic": [reviewer], "pair": [lead, reviewer], None: []}
    return [
        dict(key=n.key, after=list(n.after), roles=members[n.rule.capability], task=n.instruction)
        for n in graph.steps
    ]


def sources(s, p, goal=None):
    choices = []
    for note in reversed(evidence.notes(s, p["key"]).values()):
        if (
            note["note_type"] != "evidence"
            or note["project_id"] != p["id"]
            or "superseded_by" in note
            or "withdrawn" in note
        ):
            continue
        try:
            units, options, _, _ = data.labels(note["message"])
            if goal is not None:
                data.statement(goal, units, options)
        except ValueError:
            continue
        ref = source_revisions.signature(s, s.by_id("note", note["id"]))
        choices.append(dict(ref, columns=list(units), rows=len(options)))
    return choices


def resolve(s, p, goal, table, ref):
    intent = action_intent.inspect(goal)
    require(intent.kind == "specified", intent.reason)
    intent_memory.guard(s, p, goal)
    require(isinstance(table, str), "请核对资料。")
    table = table.strip()
    citation = None
    if not table:
        choices = sources(s, p, goal)
        if ref is not None:
            choices = [r for r in choices if r["hash"] == ref]
        require(len(choices) == 1, "项目没有唯一匹配的选型表。请指定一份有效证据或在本次提供。")
        selected = choices[0]
        note = s.by_id("note", selected["id"])
        citation = source_revisions.signature(s, note)
        table = note["message"]
    else:
        require(ref is None, "不能将临时数据冒充为项目证据。")
    task = data.prepare(goal, table)
    data.certified(task)
    return task, table, citation


def initial(
    s,
    p,
    seats,
    lead,
    reviewer,
    goal,
    limit,
    table,
    ref,
    *,
    linked=False,
    screened=False,
    witness=False,
    crosscheck=None,
):
    require(limit == BUDGET, "请核对本轮上限，最多八次本机调用。")
    task, table, citation = resolve(s, p, goal, table, ref)
    graph = plan(task, lead, reviewer, witness=witness)
    pair = [next(m for m in seats if m["role"] == r) for r in (lead, reviewer)]
    require(
        pair[0]["port"] != pair[1]["port"]
        and pair[0]["model"].casefold() != pair[1]["model"].casefold(),
        "本机意见需要两个独立模型和端口。",
    )
    meta = dict(
        delivery="selection",
        flow=data.VERSION,
        table=table,
        local_seats=seats,
        option_source=citation,
        pairing=selection_pairing.contract(task, table, citation, pair, limit),
        graph_hash=digest(graph),
    )
    if linked:
        meta["ruling"] = meta["pairing"]["ruling"] = selection_ruling.VERSION
    if screened:
        require(linked, STALE)
        meta["screen"] = meta["pairing"]["screen"] = selection_constraints.VERSION
    if witness:
        require(screened, STALE)
        meta["witness"] = meta["pairing"]["witness"] = selection_witnesses.VERSION
    if crosscheck:
        require(witness, STALE)
        meta["crosscheck"] = crosscheck
        meta["pairing"]["crosscheck"] = selection_memory.freeze(crosscheck)
    return meta


def live(s, run):
    if run["project_id"] != s.last("project", run["key"])["id"]:
        return False
    if not run.get("option_source"):
        return True
    return source_revisions.live(s, dict(run, citation=run["option_source"]))


def verify(run):
    require(
        run["flow"] == data.VERSION
        and run["delivery"] == "selection"
        and run["limit"] == BUDGET
        and run["subscription"] is False,
        STALE,
    )
    lead, critic = run["lead"], run["reviewer"]
    by_id = {m["role"]: m for m in run["local_seats"]}
    require(
        lead != critic
        and len(by_id) == len(run["local_seats"])
        and by_id[lead]["port"] != by_id[critic]["port"]
        and by_id[lead]["model"].casefold() != by_id[critic]["model"].casefold(),
        STALE,
    )
    task = data.prepare(run["goal"], run["table"])
    if "crosscheck" in run:
        selection_memory.validate_plan(run, task)
    if "witness" in run:
        require("screen" in run and run["witness"] == selection_witnesses.VERSION, STALE)
    if "screen" in run:
        require("ruling" in run and run["screen"] == selection_constraints.VERSION, STALE)
    if "ruling" in run:
        require(run["ruling"] == selection_ruling.VERSION and "pairing" in run, STALE)
    if "pairing" in run:
        expected = selection_pairing.contract(
            task, run["table"], run["option_source"], [by_id[lead], by_id[critic]], BUDGET
        )
        if "ruling" in run:
            expected["ruling"] = run["ruling"]
        if "screen" in run:
            expected["screen"] = run["screen"]
        if "witness" in run:
            expected["witness"] = run["witness"]
        if "crosscheck" in run:
            expected["crosscheck"] = selection_memory.freeze(run["crosscheck"])
        require(digest(expected) == digest(run["pairing"]), selection_pairing.BAD)
    graph = plan(task, lead, critic, witness="witness" in run)
    require(digest(graph) == run["graph_hash"], STALE)
    return task, graph
