"""Corroboration after learning a correspondence. Positions are local to one batch."""

from collections import Counter, defaultdict
from math import comb


def _separation(choices, columns, names):
    """Which column separates the most pairs? Missing values are not disagreements."""
    best, cut = None, 0
    for i in columns:
        counts = Counter(r[i] for r in choices if r[i] is not None)
        n = comb(sum(counts.values()), 2) - sum(comb(a, 2) for a in counts.values())
        if n > cut:
            best, cut = names[i], n
    return dict(column=best, separates=cut) if best else None


def examine(plan, policy, keys, observed):
    left, right, names = keys
    anchor = policy["anchor"]
    unique = policy["unique"]
    if (
        set(policy) != {"anchor", "unique"}
        or anchor not in names
        or type(unique) is not list
        or len(unique) > len(names)
        or not set(unique) <= set(names)
        or len(set(unique)) != len(unique)
    ):
        raise ValueError("核对定位列和不可重复的列")
    pos = names.index(anchor)
    sources = [plan["rules"][name][0] for name in names]
    others = [i for i, name in enumerate(sources) if name != sources[pos]]
    exclusive = [names.index(name) for name in unique]
    destinations = defaultdict(list)
    submissions = defaultdict(list)
    for index, row in enumerate(right):
        if row[pos] is not None:
            destinations[row[pos]].append(index)
    for row in left:
        if row[pos] is not None:
            submissions[row[pos]].append(row)
    counts = [
        {i: Counter(r[i] for r in rows if r[i] is not None) for i in exclusive}
        for rows in (left, right)
    ]

    owners = {i: defaultdict(set) for i in exclusive}
    for r in left + right:
        for i in exclusive:
            if r[i] is not None:
                owners[i][r[i]].add(r[pos])
    questions = {}

    def compare(index, row):
        hits = destinations.get(row[pos], [])
        if not hits:
            return "missing", None, [anchor], None
        group = submissions[row[pos]]
        if len(hits) > 1 or len(group) > 1:
            choices = [right[k] for k in hits] if len(hits) > 1 else group
            if row[pos] not in questions:
                questions[row[pos]] = _separation(choices, others, names)
            return "ambiguous", None, [anchor], questions[row[pos]]
        j = hits[0]
        found = right[j]
        violations = [
            names[i]
            for i in range(len(names))
            if row[i] is not None and found[i] is not None and row[i] != found[i]
        ]
        if violations:
            return "conflict", None, violations, None
        collisions = [
            names[i]
            for i in exclusive
            if counts[0][i][row[i]] > 1
            or counts[1][i][found[i]] > 1
            or any(len(owners[i][value]) > 1 for value in (row[i], found[i]) if value is not None)
        ]
        if collisions:
            return "ambiguous", None, collisions, None
        # An alias of the original locator is not an additional witness.
        useful = [
            i
            for i in others
            if row[i] is not None
            and row[i] == found[i]
            and observed[index][sources[i]] != observed[index][sources[pos]]
            and found[i] != found[pos]
        ]
        unverified = [i for i in others if row[i] is not None and found[i] is None]
        if useful and not unverified:
            return "supported", j, [], None
        gaps = unverified or [i for i in others if row[i] is None and found[i] is not None]
        ask = dict(column=names[gaps[0]], separates=0) if gaps else None
        return "partial", j, [names[i] for i in gaps], ask

    results = [compare(i, r) for i, r in enumerate(left)]
    links = [j if state == "supported" else None for state, j, _, _ in results]
    used = set(links)
    return dict(
        links=links,
        leads=[j if state == "partial" else None for state, j, _, _ in results],
        issues=[v for _, _, v, _ in results],
        states=[s for s, _, _, _ in results],
        request=[q for _, _, _, q in results],
        unused=[j for j in range(len(right)) if j not in used],
        conflicts=[i for i, (s, *_) in enumerate(results) if s in ("conflict", "ambiguous")],
    )


def explain(result):
    p = result.get("proof", {})
    if "states" not in p:
        raise ValueError("说明仅用于 challenge 与 evaluate-challenge")
    reasons = dict(
        supported="另有读数相符，仅供复核",
        partial="只有线索，先补证",
        conflict="读数冲突，停止对应",
        ambiguous="位置或标识重复，停止对应",
        missing="未找到唯一位置",
    )
    lines = ["本机复查 · 行号从 1 开始。不会合并、继承审批或发送资料。"]
    for i, state in enumerate(p["states"]):
        msg = f"第 {i + 1} 行 · {reasons[state]}"
        j = p["links"][i] if state == "supported" else p["leads"][i]
        if j is not None:
            msg += f" · 记录第 {j + 1} 行"
        if p["issues"][i]:
            msg += " · " + "、".join(p["issues"][i])
        ask = p["request"][i]
        if ask:
            msg += " · 请核对 " + ask["column"]
            if ask["separates"]:
                msg += f"（可区分 {ask['separates']} 对）"
        lines.append(msg)
    if audit := result.get("assessment"):
        lines.append(
            f"对照结果 · 错配 {audit['wrong']}，漏配 {audit['missed']}。"
            + {"stop": "停止使用。", "insufficient": "判据不足。", "review": "只供独立复查。"}[
                audit["verdict"]
            ]
        )
        lines.append(f"另核线索 · 错指 {audit['wrong_leads']}，漏指 {audit['missed_leads']}。")
    return "\n".join(lines)
