"""Opt-in project intent corrections. No inference, dispatch or provider authorization."""

import math
import re
import secrets
import unicodedata
from collections import Counter
from datetime import datetime, timedelta
from time import monotonic

from . import action_intent, writing_scope
from .store import digest, integer, require

OPS = ("mission_judge", "mission_label", "mission_examples", "mission_disable", "mission_screen")
LABELS = ("hold", "consult", "specified", "reference")
VERSION = "owner-intent-1"
MAX_ACTIVE = 64


def features(goal):
    text = unicodedata.normalize("NFKC", goal).casefold().strip()
    masked = action_intent.mask_quotes(text)
    masked = re.sub(r"\d+(?:\.\d+)?", "№", masked)
    masked = re.sub(r"\s+|[.,，。!?！？:：;；]", "", masked)
    # A short representation, not anonymity. The private backup stays private.
    core = masked if len(masked) <= 160 else masked[:80] + "…" + masked[-80:]
    padded = "\x01" + core + "\x02"
    parts = sorted({digest(padded[i : i + 2])[:24] for i in range(len(padded) - 1)})
    return dict(example=digest(text), template=digest(masked), parts=parts)


def rank(parts, active):
    """Cosine with smoothed inverse-document frequency and binary bigram counts."""
    df = Counter(term for r in active for term in r["parts"])
    weights = {
        term: (1 + math.log((1 + len(active)) / (1 + df[term]))) ** 2 for term in set(parts) | set(df)
    }

    def size(words):
        return math.fsum(weights[w] for w in words)

    target = set(parts)
    length = size(target)
    scores = []
    for r in active:
        tokens = set(r["parts"])
        dot = size(target & tokens)
        scores.append((dot / math.sqrt(length * size(tokens)), r["id"], r))
    return sorted(scores, reverse=True)


def predict(goal, f, active):
    base = action_intent.inspect(goal)
    if base.kind != "specified":
        return base.kind, base.reason, [], "rule"
    exact = [r for r in active if r["example"] == f["example"]]
    if exact:
        return exact[0]["label"], "本项目已确认过同一句话。", [exact[0]["id"]], "exact"
    if not active or len(f["parts"]) < 6:
        return base.kind, "未找到可用的个人依据。", [], "rule"
    # Rephrasing a quoted title or changing a number is one template, not another vote.
    best = {}
    for score, _, row in rank(f["parts"], active):
        if score < 0.46:
            break
        # Equal templates cannot add votes, but a conflicting label remains a veto.
        best.setdefault((row["template"], row["label"]), (score, row))
    votes = list(best.values())
    if not votes or votes[0][0] < 0.52:
        return base.kind, "没有足够接近的个人例子。", [], "rule"
    strength, first = votes[0]
    for value, other in votes[1:]:
        if other["label"] != first["label"] and strength - value <= 0.10:
            return "ambiguous", "相近的个人例子给出不同判断。", [first["id"], other["id"]], "conflict"
    agreeing = [row["id"] for value, row in votes if row["label"] == first["label"]]
    if len(agreeing) < 2:
        return base.kind, "相似句型不足两种，按原规则判断。", [], "rule"
    return first["label"], "本项目至少两种相似表达给出一致判断。", agreeing[:3], "similar"


def history(s, p):
    key = str(p["id"])
    rows = [r for r in s.get("intent_label", key) if r["project"] == p["key"]]
    stops = {r["receipt"] for r in s.get("intent_stop", key)}
    latest = {r["example"]: r for r in rows}
    available = [
        r
        for r in latest.values()
        if r["id"] not in stops
        and r["version"] == VERSION
        and datetime.fromisoformat(r["at"]) <= s.now < datetime.fromisoformat(r["expires"])
    ]
    active = sorted(available, key=lambda r: r["id"], reverse=True)
    revision = digest(
        [VERSION, p["id"], p["key"], rows[-1]["id"] if rows else None, sorted(stops), active]
    )
    return rows, active, revision


def view(s, p):
    rows, active, revision = history(s, p)
    examples = [
        {k: r[k] for k in ("id", "at", "label", "expires", "decision", "method", "baseline")}
        for r in active
    ]
    totals = dict(corrected=0, regressed=0, missed=0, retained=0, repeated=0)
    for r in rows:
        if r["seen"]:
            totals["repeated"] += 1
            continue
        wanted = r["label"] == "specified"
        old = (r["baseline"] == "specified") == wanted
        new = (r["decision"] == "specified") == wanted
        totals[
            {
                (True, True): "retained",
                (True, False): "regressed",
                (False, True): "corrected",
                (False, False): "missed",
            }[old, new]
        ] += 1
    return dict(revision=revision, examples=examples, outcomes=totals)


def report(s, p, goal):
    return _report(goal, *history(s, p))


def _report(goal, rows, active, revision):
    base = action_intent.inspect(goal)
    f = features(goal)
    result, reason, supports, method = predict(goal, f, active)
    if result == "specified":
        core, limits = writing_scope.classify(action_intent.visible(goal))
        if limits and core:
            reduced = predict(core, features(core), active)
            if reduced[0] != "specified":
                result, reason, supports, method = reduced
        if limits and not core:
            result, reason, supports, method = "hold", "仅指定了处理范围，尚无具体目标。", [], "rule"
    seen = any(r["template"] == f["template"] for r in rows)
    return dict(
        baseline=base.kind,
        decision=result,
        reason=reason,
        method=method,
        supports=supports,
        seen=seen,
        revision=revision,
    ), f


class NeedsApproval(ValueError):
    """A clarification can be displayed but never passed back as a permit."""

    def __init__(self, check):
        super().__init__(check["reason"] + check["question"])
        self.fields = {
            name: check[name] for name in ("needs_approval", "question", "uncertainty_slots")
        }


def assessment(s, p, goal, *, target=None, bound=False):
    from . import intent_abstain

    rows, active, revision = history(s, p)
    result, f = _report(goal, rows, active, revision)
    check = intent_abstain._preview(
        goal, (p["key"], p["id"]), target, active, result, revision, bound=bound
    )
    return result, f, check


def guard(s, p, goal):
    result, _, check = assessment(s, p, goal)
    if check["needs_approval"]:
        raise NeedsApproval(check)
    require(
        result["decision"] == "specified",
        "本项目的意图判断建议暂缓，未派工。可在「只试判」检查或停用相关例子。",
    )
    if hold := action_intent.execution_hold(goal):
        raise ValueError(hold)
    require(check["decision"] == "proceed", check["reason"])


def on_restore(s):
    # A pre-withdrawal backup is not permission to apply old preferences on a new installation.
    stopped = {(r["key"], r["receipt"]) for r in s.get("intent_stop")}
    for r in s.get("intent_label"):
        if (r["key"], r["id"]) not in stopped:
            s.put("intent_stop", r["key"], receipt=r["id"], reason="restore")


class Guide:
    """Owner requests are serialized by the enclosing Missions lock."""

    def __init__(self):
        self.pending = {}

    def action(self, s, path, p, cmd, base):
        op = cmd["op"]
        key = str(p["id"])
        if op == "mission_screen":
            require(set(cmd) == base | {"goal"}, "只核对本次目标。")
            try:
                guard(s, p, cmd["goal"])
            except NeedsApproval as exc:
                return dict(ready=False, message=str(exc), **exc.fields)
            except ValueError as exc:
                return dict(ready=False, message=str(exc))
            return dict(ready=True)
        if op == "mission_examples":
            require(set(cmd) == base, "只读核查无需其他字段。")
            return view(s, p)
        if op == "mission_disable":
            require(set(cmd) == base | {"receipt", "revision"}, "请核对需要停用的例子。")
            _, active, revision = history(s, p)
            rid = integer(cmd["receipt"], 1)
            require(
                revision == cmd["revision"] and any(row["id"] == rid for row in active),
                "例子已变化或过期，请刷新。",
            )
            s.put("intent_stop", key, receipt=rid, reason="owner")
            return view(s, p)
        check = op == "mission_judge"
        require(
            set(cmd) == base | ({"goal"} if check else {"goal", "ticket", "label", "days"}),
            "意图核对字段不匹配。",
        )
        goal = cmd["goal"]
        result, f, assessment_result = assessment(s, p, goal)
        scope = digest([str(path), p["id"], goal, result])
        if check:
            from . import goal_routing

            project_direction = (
                result["decision"] == "specified"
                and not action_intent.execution_hold(goal)
                and goal_routing.directional(goal)
            )
            ticket = secrets.token_hex(24)
            while len(self.pending) >= 16:
                self.pending.pop(next(iter(self.pending)))
            self.pending[ticket] = (monotonic(), scope)
            return dict(
                result,
                ticket=ticket,
                needs_approval=assessment_result["needs_approval"],
                uncertainty_slots=assessment_result["uncertainty_slots"],
                question=assessment_result["question"],
                **({"needs_project": True} if project_direction else {}),
                execution_hold=action_intent.execution_hold(goal),
                local_only=action_intent.local_only(goal),
            )
        require(
            op == "mission_label"
            and cmd["label"] in LABELS
            and type(cmd["days"]) is int
            and cmd["days"] in (7, 30, 90)
            and type(cmd["ticket"]) is str,
            "请选择意图和保留时间。",
        )
        receipt = self.pending.pop(cmd["ticket"], None)
        require(
            receipt and receipt[1] == scope and 0 <= monotonic() - receipt[0] < 300,
            "试判已变化或过期，请再次试判。",
        )
        _, active, _ = history(s, p)
        require(
            len(active) < MAX_ACTIVE or any(r["example"] == f["example"] for r in active),
            "此项目已有 64 条有效例子，请先停用不再需要的例子。",
        )
        s.put(
            "intent_label",
            key,
            project=p["key"],
            version=VERSION,
            label=cmd["label"],
            expires=(s.now + timedelta(days=cmd["days"])).isoformat(),
            **f,
            **result,
        )
        return view(s, p)
