"""Explain sealed mistakes without modifying archived results or inferring anyone's ability."""

from . import blind_cases as bc
from . import blind_report as report

WINDOW = 8


def explain(c):
    i, a, b, d = (c[k] for k in ("kind", "a", "b", "c"))
    calc = [
        f"扣除未交材料的人数，{a} − {b}",
        f"评论不改变星数，期末减期初，{b} − {a}",
        f"从 {b} 起数 {a} 项，只移动 {a - 1} 次，{b} + {a} − 1",
        f"漏采与校验失败分别扣除，{a} − {b} − {d}",
        f"扣除用过提示的题，{a} − {b}",
        f"转载不另计，只加首发，{a} + {d}",
    ][i]
    key = bc.reference(c)
    quantity = key["amount"] + bc.shape(c)[2]
    cutoff = c["cutoff"]
    rule = (
        "未给门槛，数值可算，比较仍然"
        if cutoff is None
        else f"按「{quantity}{bc.WORDS[c['op']]} {cutoff}{bc.shape(c)[2]}」核对，判断"
    )
    return f"{calc} = {quantity}。{rule}{key['decision']}。"


def comparable(a, b):
    return (
        a["id"] < b["id"]
        and a["id"] == b["prior"]
        and all(a[k] == b[k] for k in ("key", "project_id", "version", "seats"))
    )


def preceding(s, plans, chosen, result):
    yield result
    seen = {bc.identity(c) for c in chosen["cases"]}
    previous = [r for r in plans if r["id"] < chosen["id"]]
    for prior in reversed(previous[-(WINDOW - 1) :]):
        if not comparable(prior, chosen):
            break
        candidate = report.view(s, prior, None)
        if candidate["status"] != "complete":
            break
        identities = {bc.identity(c) for c in prior["cases"]}
        if len(identities) != 6 or seen.intersection(identities):
            break
        seen.update(identities)
        yield candidate
        chosen = prior


def summarize(rounds):
    members = [dict(amount=0, decision=0, assumed=0, whole=0) for _ in range(2)]
    decisions = [set(), set()]
    common = right = unknown = both = 0
    shared_rounds = []
    assumed_rounds = []
    for group in rounds:
        shared = assumed = False
        for item in group["items"]:
            truth = item["truth"]
            missing = truth["decision"] == "证据不足"
            unknown += int(missing)
            pair = [r["answer"] for r in item["replies"]]
            if pair[0] == pair[1]:
                if pair[0] == truth:
                    right += 1
                else:
                    common += 1
                    shared = True
            if missing and all(x["decision"] != "证据不足" for x in pair):
                both += 1
                assumed = True
            for i, value in enumerate(pair):
                decisions[i].add(value["decision"])
                for k in ("amount", "decision"):
                    members[i][k] += int(truth[k] == value[k])
                members[i]["whole"] += int(value == truth)
                members[i]["assumed"] += int(missing and truth["decision"] != value["decision"])
        shared_rounds.append(shared)
        assumed_rounds.append(assumed)
    for i, observed in enumerate(decisions):
        members[i]["constant"] = next(iter(observed)) if len(observed) == 1 else None
    repeated = []
    if assumed_rounds[-2:] == [True, True]:
        repeated.append("unknown")
    if shared_rounds[-2:] == [True, True]:
        repeated.append("consensus")
    return dict(
        status="verified",
        rounds=[r["id"] for r in rounds],
        questions=len(rounds) * 6,
        agree_correct=right,
        agree_wrong=common,
        unknown=unknown,
        both_assumed=both,
        members=members,
        repeated=repeated,
        cost=0,
    )


def diagnose(s, plans, chosen, current):
    if not current:
        return None
    if current["status"] == "incomplete":
        return dict(status="delivery", faults=current["cost"]["failures"], cost=0)
    if current["status"] != "complete":
        return None
    rounds = list(preceding(s, plans, chosen, current))
    return dict(summarize(rounds[::-1]), steps=[explain(c) for c in chosen["cases"]])
