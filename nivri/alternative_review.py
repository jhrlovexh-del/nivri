"""B4. Screen distinct latency interventions after the original council reveal."""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from . import blind_pairwise
from .council_review import revealed
from .store import digest, integer, require

# Only terms with a defined mechanism can be collapsed. Unknown prose is
# preserved in the council and never forwarded to a blind reviewer.
ACTIONS = {
    "升级硬件": ("换一台更快的机器", "更换计算设备"),
    "调整采样策略": ("改变采样策略", "降低采样率"),
    "结果缓存": ("复用缓存", "缓存结果"),
    "并行处理": ("并发执行", "拆分并行任务"),
    "合并请求": ("批量处理请求", "请求批处理"),
}
ROUTES = {word: route for route, aliases in ACTIONS.items() for word in (route, *aliases)}
# Required resource, failure mode, and minimal test. Additional declared
# resources must also be available.
CHECKS = {
    "升级硬件": ("计算设备", "带宽受限", "同输入对比时延"),
    "调整采样策略": ("采样接口", "精度下降", "同输入对比误差和时延"),
    "结果缓存": ("缓存空间", "旧结果失效", "回放更新后请求"),
    "并行处理": ("线程池", "共享竞争", "并发回放核对结果和时延"),
    "合并请求": ("请求队列", "排队超时", "同负载对比尾延迟"),
}
RESOURCES = {row[0] for row in CHECKS.values()}
STATES = ("feasible_new", "duplicate", "infeasible", "unknown")
BAD = "请核对原议题、预算、资源和两项不同路线的首答。"


def _money(text):
    match = re.fullmatch(r"(0|[1-9][0-9]{0,8})(\.[0-9]{1,2})? *元", text.strip())
    if match:
        return Decimal(match[1] + (match[2] or ""))


def _terms(text, vocabulary):
    if text.strip() == "无":
        return set()
    words = {x.strip() for x in text.split("、")}
    if words <= vocabulary:
        return words


def _scope(meeting):
    if meeting["question"].strip() not in ("降低处理延迟", "降低处理时延"):
        return None
    match = re.fullmatch(r"已有=([^|]+)\| *预算=([^|]+)\| *可用=([^|]+)", meeting["material"].strip())
    if not match:
        return None
    original = _terms(match[1], ROUTES.keys())
    budget = _money(match[2])
    available = _terms(match[3], RESOURCES)
    if original is None or budget is None or available is None:
        return None
    return dict(
        original=sorted({ROUTES[x] for x in original}),
        budget=f"{budget:.2f}",
        available=sorted(available),
    )


def _assess(scope, row, seen):
    route = ROUTES.get(row["position"].strip())
    result = dict(receipt=row["id"], state="unknown", route=route, issues=[])
    issues = result["issues"]
    if scope is None:
        return dict(result, issues=["scope"])
    parts = [x.strip() for x in row["evidence"].split("|")]
    resources = _terms(parts[0], RESOURCES)
    cost = _money(parts[1]) if len(parts) == 2 else None
    if cost is None:
        issues.append("cost")
    elif cost > Decimal(scope["budget"]):
        issues.append("over_budget")
    if resources is None:
        issues.append("resources")
    elif resources.difference(scope["available"]):
        issues.append("unavailable")
    if route is None:
        issues.append("route")
    else:
        required, failure, trial = CHECKS[route]
        if required not in scope["available"] and "unavailable" not in issues:
            issues.append("unavailable")
        if resources is not None and required not in resources:
            issues.append("missing_dependency")
        if failure != row["falsifier"].strip():
            issues.append("failure_condition")
        if trial != row["unknowns"].strip():
            issues.append("minimum_test")
    if {"over_budget", "unavailable"}.intersection(issues):
        result["state"] = "infeasible"
    if issues:
        return result
    result.update(cost=f"{cost:.2f}", resources=sorted(resources))
    if route in seen:
        return dict(result, state="duplicate", duplicate_of=seen[route])
    seen[route] = row["id"]
    return dict(result, state="feasible_new")


def report(s, request):
    require(request.get("op") == "alternative_review", BAD)
    view, opening = revealed(s, request)
    scope = _scope(view["meeting"])
    seen = dict.fromkeys(scope["original"], "owner") if scope else {}
    items = [_assess(scope, row, seen) for row in view["opinions"]]
    counts = Counter(x["state"] for x in items)
    return dict(
        meeting=view["meeting"]["id"],
        reveal=opening,
        scope=scope,
        items=items,
        counts={k: counts[k] for k in STATES},
        same_backend=view["pressure"]["same_backend"],
        review="unknown",
        field_evidence=False,
    )


def _body(item):
    _, failure, trial = CHECKS[item["route"]]
    return " | ".join(
        (item["route"], "、".join(item["resources"]), item["cost"] + " 元", failure, trial)
    )


@dataclass(frozen=True)
class _Review:
    meeting: int
    reveal: int
    receipts: tuple[int, int]
    sealed: blind_pairwise.SealedPair

    def packets(self):
        return self.sealed.packets()


def _case(meeting, opening, ids):
    return digest(["council-alternatives/1", meeting, opening, list(ids)])


def issue(s, request, left, right):
    """Keep the sealed pair in the examiner. Share only one packet at a time."""
    result = report(s, request)
    options = {item["receipt"]: item for item in result["items"] if item["state"] == "feasible_new"}
    ids = [integer(left, 1), integer(right, 1)]
    require(left != right and all(i in options for i in ids), BAD)
    scope = result["scope"]
    material = dict(
        question="降低处理时延",
        evidence_bundle=[
            dict(line=1, text="已有方案 " + ("、".join(scope["original"]) or "无")),
            dict(line=2, text="预算 " + scope["budget"] + " 元"),
            dict(line=3, text="可用资源 " + "、".join(scope["available"])),
        ],
        rubric_criteria=[
            "逐项核对可行性、相对已有路线的新增价值、失败条件和最小验证。缺证请暂缓。",
            "引用三行，理由按 可行性=具体资源及判断依据 | 新增价值=路线名及具体影响 填写。",
        ],
        answers=[_body(options[i]) for i in ids],
    )
    sealed = blind_pairwise.prepare(
        material,
        identities=[f"opinion-{i}" for i in ids],
        truth=None,
        column="human",
        case_id=_case(result["meeting"], result["reveal"], ids),
    )
    return _Review(result["meeting"], result["reveal"], (left, right), sealed)


def _supported(body, decision):
    if set(decision["lines"]) != {1, 2, 3} or decision["verdict"] == "insufficient":
        return False
    reason = unicodedata.normalize("NFKC", decision["reason"])
    plain = "".join(c for c in reason if c.isalnum())
    if re.search("待补|缺证|证据不足|未核实|不确定|未知|无法判断|暂缓", plain):
        return False
    match = re.fullmatch(r"可行性=([^|]+)\| *新增价值=([^|]+)", reason)
    route = body.split(" | ")[0]
    if not match or route not in CHECKS:
        return False
    for text, term in ((match[1], CHECKS[route][0]), (match[2], route)):
        if term not in text or sum(c.isalpha() for c in text.replace(term, "")) < 4:
            return False
    return True


def compare(pair, receipts):
    """Agreement on a slot-free winner alone cannot resolve conflicting individual judgments."""
    require(type(pair) is _Review, BAD)
    record = pair.sealed.open()
    keys = [f"opinion-{i}" for i in pair.receipts]
    require(
        record["column"] == "human"
        and record["case_id"] == _case(pair.meeting, pair.reveal, pair.receipts)
        and [record["key_map"][p["packet_id"]] for p in record["packets"]] == [keys, keys[::-1]],
        BAD,
    )
    replies = list(receipts)
    outcome = blind_pairwise.resolve(pair.sealed, replies)
    judgments = {}
    if outcome["state"] in ("decided", "tie"):
        positions = record["key_map"]
        packets = {p["packet_id"]: p["candidates"] for p in record["packets"]}
        for reply in replies:
            for identity, decision in zip(
                positions[reply["packet_id"]], reply["decisions"], strict=True
            ):
                verdict = decision["verdict"]
                if judgments.setdefault(identity, verdict) != verdict:
                    outcome = dict(state="inconsistent", winner=None)
        partial = any(
            not _supported(candidate["body"], decision)
            for reply in replies
            for candidate, decision in zip(packets[reply["packet_id"]], reply["decisions"], strict=True)
        )
        if outcome["state"] != "inconsistent" and (
            partial or (outcome["winner"] and judgments[outcome["winner"]] != "accept")
        ):
            outcome = dict(state="insufficient", winner=None)
    return dict(**outcome, field_evidence=False)
