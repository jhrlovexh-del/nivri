"""Choose a temporary replacement within the authorized local writing crew only."""

import re

from . import mission_flow as flow
from . import section_planning as plan
from .store import digest, encode, require

BAD = "栏目改派依据、分工或历史回件有变化。"
TYPES = {"voice": "须用面向听众的台词", "questions": "问题数或句式不符", "sentence": "单句要求不符"}


def assignments(brief, crew):
    entries = []
    for group in brief["groups"]:
        names = "、".join(f"「{name}」" for name in group["labels"])
        entries.append(
            dict(task=f"撰写{names}的正文，每栏一段。程序保留原标题。", after=group["after"])
        )
    return flow.allocate(flow.parse_plan(encode(dict(tasks=entries))), crew)


def separate(first, second):
    return (
        not first.get("provider")
        and not second.get("provider")
        and first["role"] != second["role"]
        and first["port"] != second["port"]
        and first["model"].casefold() != second["model"].casefold()
    )


def possible(crew):
    return any(separate(a, b) for a in crew for b in crew)


def host(brief):
    from . import section_editing

    return bool(section_editing.HOST.search(brief["topic"]))


ACTION = re.compile(
    r"请(?:大家|各位|你们|同学们)?(?!勿|不要|问)[\u4e00-\u9fff]|让我们|咱们(?:一起|来)|谁(?:愿意|来|能|想)|(?:大家|同学们|各位|朋友们)(?:一起|来|试)"
)
ASK = "请提供整段台词，并从中逐字摘出邀请听众当场行动的片段。"


def speech_schema(labels, cap):
    value = dict(type="string", **({"maxLength": cap} if cap else {}))
    return flow._object(
        **{
            name: flow._object(台词=value, 邀请原文=dict(type="string", maxLength=48))
            for name in labels
        }
    )


def speech(raw, labels):
    try:
        fields = flow._decode(raw)
        require(set(fields) == set(labels), BAD)
        result = {}
        for label in labels:
            data = fields[label]
            require(type(data) is dict and set(data) == {"台词", "邀请原文"}, BAD)
            line, quote = data["台词"], data["邀请原文"]
            require(
                type(line) is str
                and type(quote) is str
                and quote == quote.strip()
                and 5 <= len(quote) <= 48
                and quote in line
                and ACTION.search(quote),
                BAD,
            )
            result[label] = line
        return encode(result)
    except (ValueError, TypeError, KeyError, RecursionError):
        return None


def alternative(tasks, crew, part, passed=(), rejected=()):
    source = tasks[part - 1]["role"]
    author = next(a for a in crew if a["role"] == source)
    peers = [m for m in crew if m["role"] not in rejected and separate(author, m)]

    def order(m):
        role = m["role"]
        assigned = [t["index"] for t in tasks if t["role"] == role]
        return (
            not any(i in passed for i in assigned),
            sum(i not in passed for i in assigned),
            len(assigned),
            role,
        )

    candidate = min(peers, key=order, default=None)
    return candidate and candidate["role"]


def rule(issue, labels, rules):
    """Classify only deterministic section checks, never reviewer prose."""
    for label in labels:
        if issue == f"「{label}」要面向在场听众直接说话，不能只写活动简介。":
            return "voice", label
        if label in rules:
            n = rules[label]
            if n and issue == flow.check_paragraph(label, "", n):
                return "questions", label
            if not n and issue.startswith(f"“{label}”应恰好写一句话，当前有"):
                return "sentence", label
    return None


def _evidence(s, p, previous, goal, chosen, brief, before):
    from . import document_trace as trace
    from . import failure_review, missions, section_editing

    if not (
        previous
        and previous.get("project_id") == p["id"]
        and previous.get("flow") == trace.VERSION
        and previous.get("subscription") is False
        and previous.get("planning") in plan.EDITOR_VERSIONS
        and not previous.get("writer_hint")
    ):
        return None
    key = str(previous["id"])
    ends = list(s.get("mission_end", key))
    if len(ends) != 1 or (before and ends[0]["id"] >= before):
        return None
    end = ends[0]
    if end["status"] != "blocked" or end["reason"] not in ("section_failed", "stalled"):
        return None
    finding = failure_review.describe(s, previous, end, end["reason"], missions.choose)
    if not (
        finding
        and finding.get("verified")
        and finding["kind"] == "scope"
        and len(finding["receipts"]) >= 2
    ):
        return None
    _, old_seats = trace.archived_seats(s, previous)
    if missions.choose(p, old_seats) != chosen:
        return None
    events = list(s.get("mission_event", key))
    if any(e["action"] in ("writer_change", "method_change") for e in events):
        return None
    part = finding["part"]
    prior = plan.sections(previous["goal"])
    group = prior["groups"][part - 1]
    labels = group["labels"]
    if bool(section_editing.HOST.search(brief["topic"])) != bool(
        section_editing.HOST.search(prior["topic"])
    ):
        return None
    old = flow._shape(previous["goal"])
    current = flow._shape(goal)
    if any(old.get(label) != current.get(label) for label in labels):
        return None
    answers = [
        e
        for e in events
        if e["action"] == "response"
        and e.get("part") == part
        and e.get("role") == finding["role"]
        and e["stage"] in ("执行", "局部返工")
    ]
    if len(answers) < 2 or [a["id"] for a in answers[-2:]] != finding["receipts"][-2:]:
        return None
    defects = {
        e["source"]: e["issue"] for e in events if e["action"] == "invalid" and e["stage"] == "栏目检查"
    }
    if len(answers) >= 3 and section_editing._norm(answers[-1]["text"]) == section_editing._norm(
        answers[-2]["text"]
    ):
        answers = answers[:-1]
    if [a["id"] for a in answers[-2:]] != finding["receipts"][: len(answers)][-2:]:
        return None
    reasons = [rule(defects.get(a["id"], ""), labels, old) for a in answers[-2:]]
    if (
        not reasons[0]
        or reasons[0] != reasons[1]
        or section_editing._norm(answers[-1]["text"]) == section_editing._norm(answers[-2]["text"])
    ):
        return None
    task = next(
        (
            i
            for i, g in enumerate(brief["groups"], 1)
            if g["labels"] == labels and bool(g["after"]) == bool(group["after"])
        ),
        None,
    )
    if not task:
        return None
    tasks = assignments(brief, chosen[2])
    if tasks[task - 1]["role"] != finding["role"]:
        return None
    new = alternative(tasks, chosen[2], task)
    if new is None and reasons[0][0] != "voice":
        return None
    return dict(
        previous=previous["id"],
        part=task,
        from_role=finding["role"],
        to_role=new or finding["role"],
        rule=reasons[0][0],
        label=reasons[0][1],
        receipts=[a["id"] for a in answers[-2:]],
        proof=digest([previous, events, end]),
    )


def advice(s, p, goal, chosen, *, before=None):
    from . import document_trace as trace

    brief = plan.sections(goal)
    if not brief or not (possible(chosen[2]) or host(brief)):
        return None
    try:
        if before:
            row = s.conn.execute(
                "select max(id) from entries where kind='mission' and ref=? and id<?",
                (p["key"], before),
            ).fetchone()
            previous = s.by_id("mission", row[0]) if row[0] else None
        else:
            previous = s.last("mission", p["key"])
        return _evidence(s, p, previous, goal, chosen, brief, before)
    except (*trace.ERRORS, trace.Gap, AttributeError, RecursionError):
        return None


def validate(s, run, p, chosen):
    if "writer_hint" in run:
        require(run["planning"] == plan.TRANSFER and run.get("subscription") is False, BAD)
        actual = advice(s, p, run["goal"], chosen, before=run["id"])
        require(actual and digest(actual) == digest(run["writer_hint"]), BAD)


class Changes:
    def __init__(self, draft):
        self.draft = draft
        self.recent = {}
        self.rejected = set()
        self.references = {}
        self.direct = set()

    def apply(self, change):
        draft = self.draft
        i = change["part"]
        task = draft.tasks[i - 1]
        new = change["to_role"]
        require(
            not self.references
            and task["role"] == change["from_role"]
            and new in draft.crew
            and new != draft.job.reviewer["role"],
            BAD,
        )
        if new == task["role"]:
            require(change["rule"] == "voice" and host(draft.brief), BAD)
            self.direct.add(i)
            self.references[i] = draft.job.event("method_change", method="direct-speech/1", **change)
            return
        require(separate(draft.crew[task["role"]], draft.crew[new]), BAD)
        self.references[i] = draft.job.event("writer_change", **change)
        draft.tasks[i - 1] = dict(task, role=new)

    def observe(self, part, answer, issue):
        draft = self.draft
        if self.references:
            return
        previous = self.recent.pop(part, None)
        if not issue:
            return
        task = draft.tasks[part - 1]
        role = task["role"]
        self.rejected.add(role)
        item = rule(issue, draft.brief["groups"][part - 1]["labels"], draft.rules)
        if not item or answer.get("finish"):
            return
        self.recent[part] = (item, answer["id"])
        if not previous or previous[0] != item:
            return
        candidate = alternative(draft.tasks, draft.job.crew, part, draft.done, self.rejected)
        if candidate is not None or item[0] == "voice":
            self.apply(
                dict(
                    previous=None,
                    part=part,
                    from_role=role,
                    to_role=candidate or role,
                    rule=item[0],
                    label=item[1],
                    receipts=[previous[1], answer["id"]],
                )
            )
