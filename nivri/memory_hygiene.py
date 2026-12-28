"""Read-only review and memory analysis. Never promote a suggestion into an event."""

import re
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from difflib import SequenceMatcher
from itertools import combinations

from . import learning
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


_HALF_LIFE = {"experience": 30, "knowledge": 90, "project": 60, "skill": 60}
_WEIGHT = {"high": 1.0, "medium": 0.75, "low": 0.5}
_TIME_ERROR = "请用带时区且不晚于记录时间的生效日期。"


def _time(value):
    if type(value) is str:
        value = datetime.fromisoformat(value)
    require(isinstance(value, datetime) and value.utcoffset() is not None, _TIME_ERROR)
    return value.astimezone(UTC)


def effective_date(value, now):
    stamp = _time(value)
    require(stamp <= now, _TIME_ERROR)
    return stamp.isoformat()


class _Window:
    """Expose the standard memory and provenance readers to a bounded event stream."""

    def __init__(self, s, known, valid):
        require(valid <= known <= s.now, _TIME_ERROR)
        self.source = s
        self.known = known
        self.now = valid
        self.items = {}
        self.ends = {}
        self.replacements = {}
        self.retired = []
        # Build the complete chain *before* slicing by effective time. A later
        # correction may supersede an intermediate entry before that entry began.
        known_rows = {r["id"]: r for r in self._known("remember")}
        starts = {i: _time(r.get("valid_at") or r["at"]) for i, r in known_rows.items()}
        earliest = dict(starts)
        retirements = list(self._known("retire"))
        retired_ids = {r["target"] for r in retirements}
        for number, row in reversed(known_rows.items()):
            prev = row.get("replaces")
            if prev in retired_ids and prev in known_rows and prev < number:
                earliest[prev] = min(earliest[prev], earliest[number])
                self.replacements[prev] = row
        for number, row in known_rows.items():
            start = starts[number]
            if start > valid:
                continue
            self.items[row["id"]] = row
            if row.get("invalid_at"):
                self.ends[row["id"]] = _time(row["invalid_at"])
        for event in retirements:
            i = event["target"]
            if i not in self.items:
                continue
            successor = self.replacements.get(i)
            end = earliest[successor["id"]] if successor else _time(event["at"])
            if event.get("invalid_at"):
                end = min(end, _time(event["invalid_at"]))
            # An entirely superseded interval is empty, never negative.
            end = max(starts[i], end)
            if end <= valid:
                self.ends[i] = min(self.ends.get(i, end), end)
                self.retired.append(event)

    def _known(self, kind, key=None):
        cutoff = self.now if kind == "project" else self.known
        return (x for x in self.source.get(kind, key) if _time(x["at"]) <= cutoff)

    def get(self, kind, key=None):
        if kind == "remember":
            for i, r in self.items.items():
                if key is None or r["key"] == key:
                    if i in self.ends and self.ends[i] <= self.now:
                        yield dict(r, inactive="已失效")
                    else:
                        yield dict(r)
        elif kind == "retire":
            yield from (r for r in self.retired if key is None or r["key"] == key)
        else:
            yield from self._known(kind, key)

    def last(self, kind, key):
        return next(reversed(list(self.get(kind, key))), None)


def _rank(row, now):
    half = _HALF_LIFE.get(row["layer"])
    age = max(0, (now - _time(row["valid_at"] or row["at"])).total_seconds() / 86400)
    weight = _WEIGHT[row["confidence"]]
    # The legacy recall log has no independently verified reuse receipts.
    return dict(
        row,
        age_days=age,
        half_life_days=half,
        reinforce_count=0,
        decay_score=weight * 2 ** (-age / half) if half else weight,
        rank_reason="按置信度与年龄排列" if half else "身份和本人偏好不随时间衰减",
    )


def _measurement(fact):
    text = _normalized(fact)
    match = re.fullmatch(
        r"(.{0,40}?)("
        + "|".join(_ALIASES)
        + r")(?:是|为|:|=)?(\d+(?:\.\d+)?)(元|美元|万元|天|小时|秒|毫秒)",
        text,
    )
    if match:
        return (match[1], _ALIASES[match[2]], match[4]), Decimal(match[3])
    match = re.fullmatch(r"(.{0,40}?)(允许|禁止|不存在|存在|缺失|不成立|成立)(.{0,40})", text)
    if match:
        mapping = {
            "允许": ("许可", True),
            "禁止": ("许可", False),
            "存在": ("存在", True),
            "不存在": ("存在", False),
            "缺失": ("存在", False),
            "成立": ("成立", True),
            "不成立": ("成立", False),
        }
        field, value = mapping[match[2]]
        if match[1].endswith(("不", "未", "非", "没")):
            return None
        return (match[1], field, match[3]), value
    return None


def _conflicts(active, key=None):
    # All active intervals already overlap the requested instant.
    by_subject = defaultdict(list)
    for row in active:
        if signal := _measurement(row["fact"]):
            subject, value = signal
            scope = tuple(
                row.get(k) for k in ("role", "layer", "project", "project_version", "version", "scope")
            )
            by_subject[scope, subject].append((row, value))
    for group in by_subject.values():
        for (a, x), (b, y) in combinations(group, 2):
            if a["key"] != b["key"] and x != y:
                visible = [r for r in (a, b) if not key or r["key"] == key]
                if not visible:
                    continue
                yield dict(
                    member_ids=[r["id"] for r in visible],
                    members=[{k: r[k] for k in ("id", "key", "fact", "source")} for r in visible],
                    other_key_hidden=bool(key),
                    needs_approval=True,
                )


def recall(s, role, *, project=None, key=None, recorded_at=None, valid_at=None, history=False):
    """Reconstruct what was known by recorded_at about the instant valid_at."""
    known = _time(recorded_at) if recorded_at is not None else s.now
    valid = _time(valid_at) if valid_at is not None else known
    window = _Window(s, known, valid)
    visible = learning.visible(window, role, project)
    allowed = {r["id"] for r in visible}
    active, verify, archive = [], [], []
    for r in visible:
        if key and r["key"] != key:
            continue
        i = r["id"]
        replacement = window.replacements.get(i, {}).get("id")
        end = window.ends.get(i)
        row = dict(
            r,
            recorded_at=r["at"],
            valid_at=r.get("valid_at"),
            invalid_at=end.isoformat() if end else None,
            superseded_by=replacement if replacement in allowed else None,
        )
        if r["state"] == "active":
            active.append(_rank(row, valid))
        elif r["state"] == "archived":
            if history:
                archive.append(row)
        else:
            verify.append(row)
    conflicts = list(_conflicts((r for r in visible if r["state"] == "active"), key))
    active.sort(key=lambda r: (-r["decay_score"], -r["id"]))
    return dict(
        usable=active,
        verify=verify,
        archive=archive,
        conflict_candidates=conflicts,
        historical=valid < s.now or known < s.now,
        grants_authority=False,
        recorded_at=known.isoformat(),
        valid_at=valid.isoformat(),
    )
