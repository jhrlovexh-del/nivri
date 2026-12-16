"""Small reproducible failure cases with exact, owner-supplied oracles."""

from .learning import current, text
from .store import digest, integer, require


def regression(s, role, k, op, d):
    case = s.last("case", k)
    if op == "case":
        item = integer(d["entry"], 1)
        source = next((v for v in current(s, role) if v["id"] == item), None)
        require(
            source
            and source["role"] == role
            and source["layer"] == "experience"
            and source["state"] == "active",
            "需要当前成员的有效错误记录",
        )
        require(not case, "换一个用例编号")
        return s.put("case", k, role=role, entry=item, **text(d, "prompt expected basis"))
    require(case and case["role"] == role, "无该用例")
    if "answer" not in d:
        return {"key": k, "prompt": case["prompt"]}
    data = text(d, "answer version proof")
    ok = data["answer"] == case["expected"]
    result = s.put(
        "check_case",
        k,
        role=role,
        entry=case["entry"],
        passed=ok,
        oracle=digest(case["expected"]),
        **data,
    )
    return dict(result, passed=ok)
