"""Choose a minimal late-review check from falsifiable stored decisions."""

from itertools import combinations

from . import selection_data as data
from . import selection_memory as memory
from .store import digest, require

VERSION = "selection-remedies/1"
LABELS = {"quote": "复查原值", "gate": "复查硬条件", "better": "对照合格选项"}
BAD = "无法复现漏审案例或本次复核证据。"


def _ref(task, k):
    f = task.facts[k]
    return f"{k} {f['option']} · {f['source']} · {f['name']} {f['raw']}{f['unit']}"


def _evidence(name, keys, text):
    return dict(method=name, cells=list(dict.fromkeys(keys)), text=text)


def probes(task, truth, candidate):
    """A strict comparison is possible only for a completely admissible pair."""
    evidence = {}
    a = candidate["answer"]
    cell = a.get("cell")
    name = a.get("pick")
    if not a or cell not in task.facts:
        return evidence
    if task.facts[cell]["raw"] != a.get("value"):
        evidence["quote"] = _evidence(
            "quote", [cell], f"引文填写 {a.get('value')}，原件为 " + _ref(task, cell) + "。"
        )
    if name in truth["why"]:
        k = truth["why"][name][0]
        op, _, term = task.limits[task.facts[k]["name"]]
        evidence["gate"] = _evidence("gate", [k], _ref(task, k) + f"，要求 {op} {term}。")
    if truth["decision"] in data.OUTCOMES or name not in truth["reserve"]:
        return evidence
    current, own = data.observation(task, name, task.rank)
    options = []
    for other in task.options:
        if name == other:
            continue
        value, key = data.observation(task, other, task.rank)
        if value is None or (value - current) * task.direction <= 0:
            continue
        # Derive admissibility directly from the recorded cells, not the program's preferred label.
        keys = []
        for label in (name, other):
            for field, (op, limit, _) in task.limits.items():
                number, k = data.observation(task, label, field)
                if number is None or not data.OP[op](number, limit):
                    break
                keys.append(k)
            else:
                continue
            break
        else:
            require(other in truth["shortlist"] + truth["reserve"], BAD)
            sign = ">" if task.direction == 1 else "<"
            checks = "、".join(f"{field} {op} {term}" for field, (op, _, term) in task.limits.items())
            condition = f"满足 {checks}" if checks else "可以比较"
            refs = "。".join(_ref(task, k) for k in dict.fromkeys(keys))
            text = (
                f"{name} 与 {other} 都{condition}。"
                + (refs + "。" if refs else "")
                + f"目标是{task.rank}取{'最大' if task.direction == 1 else '最小'}。"
                + f"{_ref(task, key)} {sign} {_ref(task, own)}。"
            )
            options.append(_evidence("better", [own, key, *keys], text))
    require(options, BAD)
    # Pick a short sufficient counterexample, not the highest-ranked challenger.
    evidence["better"] = min(options, key=lambda row: (len(row["cells"]), len(row["text"])))
    return evidence


def observation(run, artifact):
    task = data.prepare(run["goal"], run["table"])
    truth = artifact["computed"]
    team = artifact["team"]
    review = team["review"]
    candidate = (team["revision"] or (team["responses"] or team["first"])[0]) if team["first"] else None
    if not candidate or not review or review.get("reviewed") != candidate["id"]:
        return None
    if (
        review["answer"].get("verdict") != "通过"
        or team["unanswered"]
        or not candidate["answer"]
        or (candidate["grounded"] and not team["approved"])
    ):
        return None
    return dict(
        run=run["id"],
        draft=candidate["id"],
        review=review["id"],
        direction=task.direction,
        wrong=not candidate["grounded"],
        probes=probes(task, truth, candidate),
    )


def select(cases):
    """All misses must be caught. No objection is permitted on any clean control."""
    if len(cases) != 3 or not all(cases) or len({c["run"] for c in cases}) != 3:
        return None
    failures = {c["run"] for c in cases if c["wrong"]}
    if len(failures) != 2:
        return None
    trials = []
    for n in range(1, len(LABELS) + 1):
        for methods in combinations(LABELS, n):
            flagged = set()
            cost = 0
            for case in cases:
                used = {k for m in methods if m in case["probes"] for k in case["probes"][m]["cells"]}
                if used:
                    flagged.add(case["run"])
                cost += len(used)
            trials.append(
                dict(
                    methods=list(methods),
                    references=cost,
                    covered=sorted(failures & flagged),
                    missed=sorted(failures - flagged),
                    false=sorted(flagged - failures),
                )
            )
    valid = [t for t in trials if not t["missed"] and not t["false"]]
    if not valid:
        return None
    winner = min(valid, key=lambda t: (t["references"], len(t["methods"]), t["methods"]))
    return dict(
        version=VERSION,
        methods=winner["methods"],
        trials=trials,
        cases=cases,
        directions=sorted({c["direction"] for c in cases if c["wrong"]}),
        proof=digest([VERSION, cases, trials, winner]),
    )


def diagnose(s, run, artifact):
    """Use only the three verified, disjoint materials bound in the withdrawal receipt."""
    if not artifact["team"].get("crosscheck", {}).get("repeat"):
        return None
    return withdrawal(s, run, artifact)[0]


def withdrawal(s, run, artifact):
    """Share the verified cue replies with the view, without repeating the replay."""
    from .selection_flow import replay_sealed

    group = run.get("crosscheck")
    if not group or group.get("phase") != memory.WITHDRAW:
        return None, {}
    state = artifact["team"].get("crosscheck", {})
    if state.get("given"):
        return None, {}
    require(len(group["links"]) == 2 and len(set([*group["seen"], group["new"]])) == 3, BAD)
    cases = []
    assisted = {}
    for i, link in enumerate(group["links"]):
        if i == 0 and not state.get("repeat"):
            continue
        earlier = s.by_id("mission", link["run"])
        events = list(s.get("mission_event", str(link["run"])))
        end = s.last("mission_end", str(link["run"]))
        require(
            earlier
            and end
            and end["id"] < run["id"]
            and earlier["project_id"] == run["project_id"]
            and earlier["local_seats"] == run["local_seats"]
            and digest([earlier, events, end]) == link["seal"],
            BAD,
        )
        evidence = replay_sealed(s, earlier, end)
        if i == 1:
            check = evidence["team"].get("crosscheck", {})
            if not check.get("given"):
                return None, {}
            assisted = {r["role"]: r for r in evidence["team"]["responses"]}
            if not state.get("repeat") or check.get("after_supported") != 0:
                return None, assisted
        cases.append(observation(earlier, evidence))
    return select([*cases, observation(run, artifact)]), assisted


def policy(result):
    return {name: result[name] for name in ("version", "methods", "directions", "proof")}


def present(result):
    if not result:
        return None
    chosen = result["methods"]
    lines = []
    for c in result["cases"]:
        title = f"任务 #{c['run']} · 末稿 #{c['draft']} · 复核 #{c['review']}"
        detail = "".join(c["probes"][m]["text"] for m in chosen if m in c["probes"])
        lines.append(
            title + (" 漏审。" + detail if c["wrong"] else " 通过且原件相符。所选办法未提出异议。")
        )
    return dict(
        title="、".join(LABELS[k] for k in chosen),
        lines=lines,
        methods=[
            dict(label=LABELS[t["methods"][0]], count=len(t["covered"]), false=len(t["false"]))
            for t in result["trials"]
            if len(t["methods"]) == 1
        ],
        proof=result["proof"],
    )


def challenge(task, truth, study, candidate):
    method = study["policy"]
    require(method["version"] == VERSION and task.direction in method["directions"], BAD)
    items = probes(task, truth, candidate)
    selected = [items[m] for m in method["methods"] if m in items]
    receipt = dict(
        draft=candidate["id"],
        method=method["proof"],
        evidence=selected,
        materials=digest([task.goal, task.material]),
    )
    return dict(**receipt, proof=digest(receipt))


def conclude(receipt, review, candidate):
    verdict = review["answer"].get("verdict")
    given = bool(receipt["evidence"])
    caught = bool(given and not candidate["grounded"] and verdict == "退回" and review["grounded"])
    finding = (
        "末稿无匹配反例，未介入。"
        if not given
        else "复核人退回末稿并给出有原件支持的替代。"
        if caught
        else "复核人仍通过错误的末稿。"
        if verdict == "通过"
        else "尚无准确纠错的回执。"
    )
    return dict(
        **receipt,
        review=review["id"],
        verdict=verdict,
        given=given,
        caught=caught,
        finding=finding + "本次试用结束，未自动续用。",
    )


def lines(trial):
    return [
        f"末稿 #{trial['draft']} · 复核 #{trial['review']}。" + trial["finding"],
        *(row["text"] for row in trial["evidence"]),
    ]
