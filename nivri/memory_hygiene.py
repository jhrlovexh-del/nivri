"""Read-only review and memory analysis. Never promote a suggestion into an event."""

import re
from collections import defaultdict
from difflib import SequenceMatcher
from itertools import combinations

from .store import digest, require

_FIELDS = {
    "预算上限": ("预算上限", "经费封顶", "经费上限", "预算封顶"),
    "工期上限": ("工期上限", "工期封顶"),
    "截止时间": ("截止时间", "截止日期", "截稿日期", "截稿时间"),
    "审批签字": ("审批签字", "批准签名"),
    "来源版本": ("来源版本", "证据版本"),
}
_ALIASES = {alias: name for name, values in _FIELDS.items() for alias in values}
_AMOUNT = r"(\d+(?:\.\d+)?(?:元|美元|天|小时|秒|毫秒|万元))?"
_MISSING = re.compile(
    r"(?:复核|验收)?(?:漏检|漏查|漏掉|遗漏|漏写|缺少?|未填写|未检查|没检查|未核对|忘记检查)了?("
    + "|".join(_ALIASES)
    + ")"
    + _AMOUNT
)
_FAILED_LIMIT = re.compile(
    r"(?:(?:预算|经费)?(?:超限|超过)|超预算)" + _AMOUNT + r"(?:限制)?(?:未拦截|仍放行|仍通过|依然放行)"
)


def _normalized(text):
    # Width conversion only. Superscripts, quoted names and separate tokens are significant.
    text = text.translate(str.maketrans("０１２３４５６７８９．", "0123456789.")).strip().rstrip("。")
    text = re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[0-9])", "", text)
    return re.sub(r"(?<=[0-9])\s+(?=元|美元|天|小时|秒|毫秒|万元)", "", text)


def _signature(original):
    # Match the whole counterexample. Extra conditions and negation must survive.
    text = _normalized(original)
    if m := _MISSING.fullmatch(text):
        return ("未核对", _ALIASES[m[1]], m[2])
    if (m := _FAILED_LIMIT.fullmatch(text)) and ("预算" in text or "经费" in text or "元" in text):
        return ("超限放行", "预算上限", m[1])
    return ("原文", original, None)


def _positive(value):
    return type(value) is int and value > 0


def _supported(row):
    return (
        row.get("result") == "fail"
        and all(_positive(row.get(k)) for k in ("id", "epoch", "owner"))
        and _positive(row.get("round", row["id"]))
        and all(
            type(row.get(k)) is str and row[k].strip()
            for k in ("key", "version", "task", "counterexample", "proof")
        )
    )


def failure_clusters(rows):
    """Group only same-scope signatures. Similarity cannot join two groups."""
    groups = defaultdict(list)
    unknown = defaultdict(list)
    seen = set()
    for r in sorted(filter(_supported, rows), key=lambda row: row["id"]):
        require(r["id"] not in seen, "复核编号重复。")
        seen.add(r["id"])
        scope = (r["owner"], r["key"], r["version"], r["epoch"], r["task"])
        text = r["counterexample"]
        sig = _signature(text)
        groups[scope, sig].append(r)
        if sig[0] == "原文":
            unknown[scope].append((r["id"], text))
    clusters = []
    for (scope, sig), group in groups.items():
        if len({r.get("round", r["id"]) for r in group}) < 2:
            continue
        ids = [r["id"] for r in group]
        clusters.append(
            dict(
                cluster_id=digest([scope, sig, ids]),
                canonical_sig=sig,
                member_ids=ids,
                members=[
                    {k: r[k] for k in ("id", "round", "role", "counterexample", "proof") if k in r}
                    for r in group
                ],
                confidence="exact" if len({r["counterexample"] for r in group}) == 1 else "near",
                similarity_method="controlled-v1",
                owner_confirmed=False,
            )
        )
    candidates = []
    for group in unknown.values():
        # Bound optional suggestions, never the exact-signature scan.
        for (i, a), (j, b) in combinations(group[-64:], 2):
            if a == b or max(len(a), len(b)) > 256:
                continue
            if re.findall(r"[0-9.]+[^\d\s]*|[不没无未]", a) != re.findall(
                r"[0-9.]+[^\d\s]*|[不没无未]", b
            ):
                continue
            score = SequenceMatcher(None, a, b, autojunk=False).ratio()
            if score >= 0.75:
                candidates.append(dict(member_ids=[i, j], similarity=score, confidence="candidate"))
    return dict(repeated_clusters=clusters, candidates=candidates)


def reviewed_failures(s, attempts):
    current = {}
    end = {}
    rounds = {}
    for p in s.get("project"):
        key = p["key"]
        identity = [
            p.get(k) for k in ("version", "owner", "goal", "scope_revision", "mode", "contributors")
        ]
        previous, scope, epoch = current.get(key, (None, None, None))
        if previous is not None:
            end[previous] = p["id"]
        if identity != scope:
            epoch = p["id"]
        current[key] = (p["id"], identity, epoch)
        rounds[p["id"]] = (p, epoch)
    rows = []
    for r in attempts:
        if (
            r.get("result") != "fail"
            or not _positive(r.get("round"))
            or r["round"] not in rounds
            or not _positive(r.get("id"))
            or not _positive(r.get("role"))
        ):
            continue
        p, epoch = rounds[r["round"]]
        if (
            p["id"] >= r["id"]
            or (p["id"] in end and r["id"] >= end[p["id"]])
            or r["role"] == p.get("owner")
            or r["role"] in p.get("contributors", [])
            or p.get("stage") != 5
            or any(r.get(k) != p.get(k) for k in ("key", "owner", "version"))
        ):
            continue
        task = digest(
            ["review", p.get("goal"), p.get("scope_revision"), p.get("mode"), p.get("contributors")]
        )
        rows.append(dict(r, epoch=epoch, task=task))
    return failure_clusters(rows)
