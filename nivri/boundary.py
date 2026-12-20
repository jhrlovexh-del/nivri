"""Discover minimal label collisions from public decisions. Generate data, never Python code."""

from itertools import combinations


def _labels(size):
    return tuple(("R" + str(i) + "A", "R" + str(i) + "B") for i in range(size))


def _wide(text):
    return "".join(chr(ord(c) + 0xFEE0) for c in text)


def variant(size, fields, mode):
    """Synthetic pairs only. No path, user-provided string, source or callable in a check."""
    if type(size) is not int or not 1 <= size <= 5:
        raise ValueError("一次最多检查五个字段")
    if type(fields) not in (list, tuple) or any(
        type(i) is not int or not 0 <= i < size for i in fields
    ):
        raise ValueError("列号不适用")
    if len(set(fields)) != len(fields):
        raise ValueError("不能重复指定同一列")
    out = list(_labels(size))
    for i in fields:
        first, second = out[i]
        if mode == "repeat":
            second = first
        elif mode == "equivalent":
            second = _wide(first)
        elif mode == "distinct":
            second = _wide(second)
        elif mode == "case":
            second = first.lower()
        elif mode == "numeric":
            first, second = first + "2", first + "²"
        else:
            raise ValueError("不支持的变式")
        out[i] = (first, second)
    return tuple(out)


def _decision(check, pairs):
    value = check(pairs)
    if type(value) is not bool:
        raise ValueError("无法分辨业务拒绝和检查故障")
    return value


def infer(size, check):
    """Exhaust the finite lattice, then challenge each minimal refusal with independent controls."""
    base = variant(size, [], "distinct")
    if not _decision(check, base):
        raise ValueError("正常对照未通过")
    rejected = []
    accepted = []
    for width in range(1, size + 1):
        for keys in combinations(range(size), width):
            row = variant(size, keys, "repeat")
            (accepted if _decision(check, row) else rejected).append(keys)
    if not _decision(check, base) or any(set(r) <= set(a) for r in rejected for a in accepted):
        raise ValueError("基线改变或合并更多列后恢复，拒绝迁移")
    minimal = [keys for keys in rejected if not any(set(r) < set(keys) for r in rejected)]
    return {
        "size": size,
        "minimal": [list(k) for k in minimal],
        "trials": len(accepted) + len(rejected) + 2,
    }


def compile_cases(model):
    """Use only on fields with an independently confirmed label equivalence policy."""
    size = model["size"]
    variant(size, [], "distinct")
    groups = model["minimal"]
    if not groups or len(groups) > 10:
        raise ValueError("缺少可复查的最小反例")
    plan = [{"fields": [], "mode": "distinct", "expect": True}]
    seen = set()
    for group in groups:
        variant(size, group, "repeat")
        keys = frozenset(group)
        if not keys or any(k <= keys or k >= keys for k in seen):
            raise ValueError("最小反例重复或包含")
        seen.add(keys)
        for mode in ("repeat", "equivalent", "distinct", "case", "numeric"):
            plan.append(
                {"fields": sorted(keys), "mode": mode, "expect": mode not in ("repeat", "equivalent")}
            )
        if len(group) > 1:
            for i in sorted(keys):
                plan.append({"fields": sorted(keys - {i}), "mode": "repeat", "expect": True})
    return plan


def evaluate(model, check):
    plan = compile_cases(model)
    for test in plan:
        inputs = variant(model["size"], test["fields"], test["mode"])
        test["actual"] = _decision(check, inputs)
    failed = [r for r in plan if r["actual"] != r["expect"]]
    return {"cases": plan, "failures": failed, "controls_ok": not any(r["expect"] for r in failed)}
