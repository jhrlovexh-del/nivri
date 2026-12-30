"""Typed work graphs for local projects. Only runtime-owned checks and receipts reach the gate."""

import json
import re
from dataclasses import asdict, dataclass
from graphlib import TopologicalSorter
from hashlib import sha256

from .store import require


def _unique(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result, "重复 JSON 键")
        result[k] = v
    return result


def ident(value):
    return type(value) is str and re.fullmatch(r"[a-z][a-z0-9_]{0,47}", value) is not None


@dataclass(frozen=True)
class Rule:
    # 仅由本机登记。capability 为 None 表示程序运行的固定工具。
    inputs: tuple[str, ...]
    output: str
    capability: str | None
    checks: tuple[str, ...]
    version: str


@dataclass(frozen=True)
class Step:
    key: str
    kind: str
    after: tuple[str, ...]
    instruction: str
    rule: Rule


@dataclass(frozen=True)
class Plan:
    steps: tuple[Step, ...]  # 已按依赖排序
    targets: tuple[tuple[str, str], ...]


def compile_plan(raw, catalog, required, targets, *, limit):
    """catalog 是已按本目标过滤的登记表。required 来自冻结的交付清单。"""
    require(type(raw) is str and 0 < len(raw) <= 48_000, "计划长度")
    try:
        data = json.loads(raw, object_pairs_hook=_unique)
    except (RecursionError, json.JSONDecodeError):
        raise ValueError("计划格式") from None
    require(type(data) is dict and set(data) == {"steps"}, "未知计划字段")
    rows = data["steps"]
    require(type(rows) is list and 0 < len(rows) <= limit, "计划规模")
    nodes = {}
    for row in rows:
        require(
            type(row) is dict and set(row) == {"key", "kind", "after", "instruction"}, "未知步骤字段"
        )
        k, kind, deps, brief = (row[f] for f in ("key", "kind", "after", "instruction"))
        require(ident(k) and k not in nodes, "节点名")
        require(ident(kind) and kind in catalog, "未授权类型")
        require(
            type(deps) is list and all(map(ident, deps)) and len(deps) == len(set(deps)), "前置列表"
        )
        require(type(brief) is str and 0 < len(brief.strip()) <= 1200, "任务说明")
        rule = catalog[kind]
        require(
            rule.checks
            and all(rule.checks)
            and len(set(rule.checks)) == len(rule.checks)
            and rule.version,
            "必检项或版本",
        )
        nodes[k] = Step(k, kind, tuple(deps), brief, rule)
    for step in nodes.values():
        require(set(step.after) <= nodes.keys(), "未声明的前置")
    order = tuple(TopologicalSorter({k: s.after for k, s in nodes.items()}).static_order())
    for step in nodes.values():
        # 输入槽有顺序。两个同类型输入也必须来自两个不同节点。
        require(tuple(nodes[k].rule.output for k in step.after) == step.rule.inputs, "输入类型")
    require(type(targets) is dict and required and set(targets) == set(required), "成果清单")
    require(
        all(
            ident(k) and k in nodes and nodes[k].rule.output == required[name]
            for name, k in targets.items()
        ),
        "成果类型",
    )
    require(len(set(targets.values())) == len(targets), "重复交付同一成果")
    used = set(targets.values())
    for k in reversed(order):
        if k in used:
            used.update(nodes[k].after)
    require(used == nodes.keys(), "与目标无关的任务")
    return Plan(tuple(nodes[k] for k in order), tuple(sorted(targets.items())))


@dataclass(frozen=True)
class Member:
    # 上层已核验项目、授权、版本和可见性。模型与服务标识必须是规范化后的标识。
    key: str
    model: str
    lane: str
    skills: frozenset[str]
    proven: frozenset[str] = frozenset()
    load: int = 0


@dataclass(frozen=True)
class Team:
    reviewer: Member
    owners: tuple[tuple[str, Member], ...]


def choose_team(plan, seats, excluded_reviewers):
    """第一个本机版本。一个成员对应一个当前绑定，可在同一服务上串行承担多步。"""
    require(len(set(m.key for m in seats)) == len(seats), "重复身份")
    require(all(m.key and m.model and m.lane and m.load >= 0 for m in seats), "成员资料")
    jobs = [s for s in plan.steps if s.rule.capability is not None]
    options = []
    for rev in seats:
        if rev.key in excluded_reviewers or "review" not in rev.skills:
            continue
        crew = [m for m in seats if m.key != rev.key and m.model != rev.model and m.lane != rev.lane]
        pools = {s.key: [m for m in crew if s.rule.capability in m.skills] for s in jobs}
        if not all(pools.values()):
            continue
        assigned, counts, individual = [], {}, {}
        hits = int("review" in rev.proven)
        for s in sorted(jobs, key=lambda j: (len(pools[j.key]), j.key)):
            skill = s.rule.capability
            best = min(
                pools[s.key],
                key=lambda m: (
                    skill not in m.proven,
                    m.load + counts.get(m.lane, 0),
                    individual.get(m.key, 0),
                    m.key,
                ),
            )
            assigned.append((s.key, best))
            individual[best.key] = 1 + individual.get(best.key, 0)
            hits += int(skill in best.proven)
            counts[best.lane] = counts.get(best.lane, 0) + 1
        peak = max((m.load + counts[m.lane] for _, m in assigned), default=0)
        options.append(((-hits, peak, rev.load, rev.key), Team(rev, tuple(sorted(assigned)))))
    require(options, "找不到覆盖全部工作且独立的复核组合")
    return min(options, key=lambda pair: pair[0])[1]


def ready(plan, team, passed, inflight=(), busy=()):
    """passed 只含此版本的已核对节点。busy 还包括其他运行占用的资源。"""
    owners = dict(team.owners)
    passed, inflight = set(passed), set(inflight)
    known = {s.key for s in plan.steps}
    require((passed | inflight) <= known and passed.isdisjoint(inflight), "步骤状态不一致")
    for step in plan.steps:
        if step.key in passed or step.key in inflight:
            require(set(step.after) <= passed, "缺少有效前置回执")

    def lane(s):
        return owners[s.key].lane if s.key in owners else "tool:" + s.kind

    taken = set(busy) | {lane(s) for s in plan.steps if s.key in inflight}
    result = []
    for s in plan.steps:
        if s.key in passed or s.key in inflight or not set(s.after) <= passed:
            continue
        if lane(s) not in taken:
            result.append(s.key)
            taken.add(lane(s))
    return tuple(result)


def invalidate(old, new, changed=()):
    """changed 还应包含输入、成员绑定、工具环境或实际文件版本已变的节点。"""
    before = {s.key: s for s in old.steps}
    after = {s.key: s for s in new.steps}
    bad = set(changed) | {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    require(bad <= before.keys() | after.keys(), "未知责任节点")
    # 新旧边合并后可能出现环，迭代至集合稳定。
    while True:
        added = {s.key for s in (*old.steps, *new.steps) if bad.intersection(s.after)} - bad
        if not added:
            return frozenset(bad)
        bad.update(added)


@dataclass(frozen=True)
class Evidence:
    # 由本机读取实际产物、核对回执后构造。复核人和模型不能自行提供这个对象。
    receipt: str
    output: bytes
    actor: str
    parents: tuple[str, ...]  # 输入回执，按 after 顺序
    checks: tuple[tuple[str, str], ...]


def manifest(plan, team, scope, evidence):
    """scope 由本机绑定目标、项目、输入、环境和计划版本。摘要仅作版本标识。"""
    require(scope and set(evidence) == {s.key for s in plan.steps}, "缺少产物")
    owners = dict(team.owners)
    require(set(owners) == {s.key for s in plan.steps if s.rule.capability is not None}, "任务归属")
    require(
        all(
            m.key != team.reviewer.key
            and m.model != team.reviewer.model
            and m.lane != team.reviewer.lane
            for m in owners.values()
        ),
        "复核不独立",
    )
    seen = set()
    rows = []
    for s in plan.steps:
        e = evidence[s.key]
        actor = owners[s.key].key if s.key in owners else "tool:" + s.kind
        require(
            e.actor == actor and e.receipt and e.receipt not in seen and e.output, "产物或责任人异常"
        )
        seen.add(e.receipt)
        require(e.parents == tuple(evidence[k].receipt for k in s.after), "依据已经换版")
        require(
            len(e.checks) == len(s.rule.checks)
            and dict(e.checks) == dict.fromkeys(s.rule.checks, "pass"),
            "必检项未实际通过",
        )
        rows.append(
            (s.key, e.receipt, actor, e.parents, sha256(e.output).hexdigest(), sorted(e.checks))
        )
    payload = [scope, asdict(plan), team.reviewer.key, team.reviewer.model, rows]
    return sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def authorize(plan, team, scope, evidence, *, reviewer, stamp, verdict):
    current = manifest(plan, team, scope, evidence)
    require(
        reviewer == team.reviewer.key and stamp == current and verdict == "pass", "本版缺少独立批准"
    )
    return {name: evidence[key].output for name, key in plan.targets}


def stalled(history):
    """输入为自上一次实质进展以来的 (动作、输入版本、失败分类) 序列。"""
    return any(len(history) >= 2 * n and history[-n:] == history[-2 * n : -n] for n in (1, 2))


def can_promote(holdout, seen, baseline, candidate, *, cost, cap, veto):
    """示范布尔型质量规则。正式采用还须核实任务血缘、环境、授权和撤销路径。"""
    if (
        not holdout
        or set(holdout) & set(seen)
        or set(baseline) != set(holdout)
        or set(candidate) != set(holdout)
    ):
        return False
    if veto is not False or type(cost) is not int or type(cap) is not int or not 0 <= cost <= cap:
        return False
    if any(type(v) is not bool for v in (*baseline.values(), *candidate.values())):
        return False
    return all(not baseline[k] or candidate[k] for k in holdout) and any(
        candidate[k] and not baseline[k] for k in holdout
    )
