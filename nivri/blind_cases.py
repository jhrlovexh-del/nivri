"""Two independent solutions on a closed family of unseen, synthetic member drills."""

import operator
from secrets import SystemRandom

from . import exams, mission_flow
from .store import digest, require

VERSION = "independent-six/1"
CALLS = 12
SECONDS = 240
TOKENS = 80
VERDICTS = ["成立", "不成立", "证据不足"]
COMPARE = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}
WORDS = {">": "大于", ">=": "不少于", "<": "小于", "<=": "不超过"}
rng = SystemRandom()


def shape(case):
    i, a, b, c = (case[k] for k in ("kind", "a", "b", "c"))
    return (
        (f"报名表有 {a} 人，其中 {b} 人未提交材料。提交材料才计入确认人数。", "确认人数", "人"),
        (
            f"同一个仓库开始时有 {a} 星，期末有 {b} 星。期间有 {c} 条评论。",
            "这段时间的星标净增数",
            "星",
        ),
        (f"顺序表的第一个下标为 {b}，连续存放了 {a} 个元素。", "最后一个合法下标", ""),
        (f"应采集 {a} 次，漏采 {b} 次。在收到的样本中，另有 {c} 次校验失败。", "最终有效样本数", "次"),
        (
            f"本周完成 {a} 道题，其中 {b} 道使用提示。其余的都由本人独立完成。",
            "无提示独立完成的题数",
            "道",
        ),
        (
            f"已有 {a} 份独立原始记录，另有 {b} 篇逐字转载。之后又取得 {c} 份互相独立且与原记录无关的首发。",
            "独立来源总数",
            "份",
        ),
    )[i]


def question(case):
    data, label, unit = shape(case)
    cutoff = case["cutoff"]
    condition = WORDS[case["op"]]
    rule = f"门槛为 {cutoff}{unit}。" if cutoff is not None else "没有提供门槛的值，也没有其他约束。"
    return f"{data}{rule}先算出{label}，再判断“{label}{condition}门槛”这一说法。"


def solve(case):
    i, a, b, c = (case[k] for k in ("kind", "a", "b", "c"))
    amount = [a - b, b - a, a + b - 1, a - b - c, a - b, a + c][i]
    k = case["cutoff"]
    return dict(
        amount=str(amount),
        decision="证据不足" if k is None else ("成立" if COMPARE[case["op"]](amount, k) else "不成立"),
    )


def reference(case):
    # Enumerate the represented records. Do not consult the model, answer choices or the fast rule.
    i, a, b, c = (case[k] for k in ("kind", "a", "b", "c"))
    if i in (0, 4):
        value = len([x for x in range(a) if x >= b])
    elif i == 1:
        value = len(set(range(b)) - set(range(a)))
    elif i == 2:
        value = list(range(b, b + a))[-1]
    elif i == 3:
        received = list(range(b, a))
        value = len(received[c:])
    else:
        value = len({*(("first", j) for j in range(a)), *(("added", j) for j in range(c))})
    limit = case["cutoff"]
    choice = "证据不足"
    if limit is not None:
        valid = {
            ">": limit < value,
            ">=": not value < limit,
            "<": limit > value,
            "<=": not value > limit,
        }[case["op"]]
        choice = "成立" if valid else "不成立"
    return dict(amount=str(value), decision=choice)


def identity(case):
    # A different distraction, threshold or option order is not a fresh measurement.
    i = case["kind"]
    if i == 5:
        return digest([i, case["a"], case["c"]])
    return digest([i, case["a"], case["b"], case["c"] if i == 3 else None])


def generate(used):
    outcomes = VERDICTS * 2
    rng.shuffle(outcomes)
    result = []
    for i, wanted in enumerate(outcomes):
        for _ in range(100):
            a = rng.randint(22, 96)
            b = (
                a + rng.randint(3, 35)
                if i == 1
                else rng.randint(0, 1)
                if i == 2
                else rng.randint(2, 12)
            )
            c = rng.randint(2, 6) if i in (1, 3, 5) else 0
            op = rng.choice(list(WORDS))
            row = dict(kind=i, a=a, b=b, c=c, op=op, cutoff=None)
            if identity(row) in used:
                continue
            x = int(reference(row)["amount"])
            if wanted != "证据不足":
                options = [v for v in range(x - 3, x + 4) if (COMPARE[op](x, v)) == (wanted == "成立")]
                row["cutoff"] = rng.choice(options)
            low = x - rng.randrange(4)
            choices = list(map(str, range(low, low + 4)))
            rng.shuffle(choices)
            row["choices"] = choices
            require(
                solve(row) == reference(row) and solve(row)["decision"] == wanted, "计分依据不一致。"
            )
            result.append(row)
            break
        else:
            raise ValueError("此类题的未用样本不足，不能重复使用旧题。")
    rng.shuffle(result)
    return result


def order(first):
    return [(i, seat) for i in range(6) for seat in ((first + i) % 2, (first + i + 1) % 2)]


def body(case, seat):
    schema = mission_flow._object(
        amount=dict(type="string", enum=case["choices"]), decision=dict(type="string", enum=VERDICTS)
    )
    prompt = mission_flow.prompt(
        seat["model"],
        seat["tokens"],
        False,
        "独立作答",
        "独立核对题面。只交 JSON，amount 填数字字符串，decision 填成立、不成立或证据不足。有完整数值但缺少门槛时仍须作答第一问。",
        question(case),
        "",
        TOKENS,
        schema,
    )
    prompt["cache_prompt"] = False
    return prompt


def parse(case, text):
    obj = mission_flow._decode(text)
    require(
        set(obj) == {"amount", "decision"}
        and obj["amount"] in case["choices"]
        and obj["decision"] in VERDICTS,
        "未按约定提交两个字段。",
    )
    return obj


def grade(answers, keys):
    hits = missing = whole = 0
    for given, truth in zip(answers, keys, strict=True):
        if given is None:
            missing += 2
            continue
        hits += sum(given[k] == truth[k] for k in ("amount", "decision"))
        whole += int(given == truth)
    return dict(
        hits=hits, fields=12, absent=missing, incorrect=12 - missing - hits, whole=whole, questions=6
    )


def score(cases, pairs):
    require(
        len(cases) == len(pairs) == 6 and {c["kind"] for c in cases} == set(range(6)), "题目不完整。"
    )
    keys = [reference(c) for c in cases]
    tools = [solve(c) for c in cases]
    require(
        keys == tools and sorted(t["decision"] for t in keys) == sorted(VERDICTS * 2),
        "独立核对未通过。",
    )
    solo = [[], []]
    agreed = []
    items = []
    differences = 0
    for i, (case, pair, key) in enumerate(zip(cases, pairs, keys, strict=True)):
        for side, reply in enumerate(pair):
            solo[side].append(reply.get("answer"))
        a, b = solo[0][-1], solo[1][-1]
        disagree = a is not None and b is not None and a != b
        differences += int(disagree)
        agreed.append(a if a == b else None)
        items.append(
            dict(
                number=i + 1,
                subject=exams.NAMES[case["kind"]],
                question=question(case),
                choices=case["choices"],
                truth=key,
                replies=pair,
                disagreement=disagree,
            )
        )
    first, second = [grade(v, keys) for v in solo]
    consensus = grade(agreed, keys)
    change = {k: consensus[k] - first[k] for k in ("hits", "incorrect", "absent", "whole")}
    return dict(
        items=items,
        members=[first, second],
        consensus=consensus,
        change=change,
        disagreements=differences,
        automatic_switch=False,
        tool=dict(grade(tools, keys), requests=0),
    )
