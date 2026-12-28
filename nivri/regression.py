"""Small reproducible failure cases with exact, owner-supplied oracles."""

from .learning import current, text
from .store import digest, integer, require


def active_lessons(s, role):
    return {
        v["id"]
        for v in current(s, role)
        if v["role"] == role and v["layer"] == "experience" and v["state"] == "active"
    }


def regression(s, role, k, op, d):
    case = s.last("case", k)
    if op == "case":
        item = integer(d["entry"], 1)
        require(item in active_lessons(s, role), "需要当前成员的有效错误记录")
        require(not case, "换一个用例编号")
        return s.put("case", k, role=role, entry=item, **text(d, "prompt expected basis"))
    require(case and case["role"] == role, "无该用例")
    require(
        case["entry"] in active_lessons(s, role),
        "用例依据已更正、过期或有冲突。保留历史分数，请按有效依据另建新题。",
    )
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
