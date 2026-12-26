"""Fresh, bounded exercises from an approved project. The public card has no answer key."""

import re
from fractions import Fraction
from secrets import randbelow

from . import table_plan
from .source_revisions import columns_used
from .store import digest, require

ROWS = "甲乙丙丁"
VOID = "这个指标没有生成可区分的新题。可从其他交付练习。"


def generate(run, seen, topic=None, *, like=None):
    if run["delivery"] == "bpsk":
        for _ in range(32):
            one = like["data"]["one"] if like is not None else (-1, 1)[randbelow(2)]
            tie = like["data"]["tie"] if like is not None else randbelow(2)
            samples = [
                -4 - randbelow(3),
                -1 - randbelow(3),
                0,
                1 + randbelow(3),
                4 + randbelow(3),
                (-1, 1)[randbelow(2)] * (1 + randbelow(6)),
            ]
            for i in reversed(range(1, len(samples))):
                j = randbelow(i + 1)
                samples[i], samples[j] = samples[j], samples[i]
            sent = "".join(str(randbelow(2)) for _ in samples)
            if like is not None and (
                like["data"]["received"] == samples or like["data"]["sent"] == sent
            ):
                continue
            data = dict(one=one, zero=-one, tie=tie, received=samples, sent=sent)
            card = dict(topic="bpsk", data=data)
            if novel(run, card, seen):
                return card
    else:
        original = table_plan.prepare(run["goal"], run["table"])
        for q, (node, op) in original.questions.items():
            if topic and q != topic:
                continue
            used = columns_used(node)
            if not used:
                continue
            for _ in range(32):
                # All inputs are synthetic; no user measurements are sent to a model.
                rows = [",".join([original.label, *original.columns])]
                for label in ROWS:
                    values = []
                    for name in original.columns:
                        v = 2 + randbelow(8)
                        if name in {"发包数", "总数", "总量", "总人数", "样本数"}:
                            v = 10 + randbelow(16)
                        values.append(str(v))
                    rows.append(",".join([label, *values]))
                card = dict(topic=q, data="\n".join(rows))
                try:
                    if novel(run, card, seen):
                        return card
                except (ValueError, ArithmeticError):
                    continue
    raise ValueError(VOID)


def novel(run, card, seen):
    _, key = solve(run, card)
    return digest(card["data"]) not in seen and digest(key["expected"]) not in seen


def solve(run, card):
    if run["delivery"] == "bpsk":
        return bpsk(card)
    topic = card["topic"]
    source = table_plan.prepare(run["goal"], card["data"])
    original = table_plan.prepare(run["goal"], run["table"])
    require(
        source.questions == original.questions
        and source.label == original.label
        and source.labels == list(ROWS)
        and list(source.columns) == list(original.columns),
        VOID,
    )
    node, op = source.questions[topic]
    result = table_plan.verify(source, topic, op, "逐项")
    first = table_plan.verify(original, topic, op, "逐项")
    require(len(set(result["series"])) >= 2 and result["series"] != first["series"], VOID)
    value = result["value"]
    work = result["series"][0]
    require([first["series"][0], first["value"]] != [work, value], VOID)
    expected = dict(work=work, value=value["exact"])
    fields = {"work": f"第一行的 {result['formula']}", "value": op}
    if value["labels"]:
        expected["labels"] = "、".join(value["labels"])
        fields["labels"] = "所有达到该值的行，多个用顿号隔开"
    if op == "趋势":
        fields["value"] = "上升、持平、下降的段数，按顺序用 / 分隔"
    task = (
        "用这组新数值计算"
        + table_plan.describe(node, op)
        + "。先写第一行的计算结果。数字可用整数、有限小数或分数。"
    )
    series = "，".join(f"{k} {v}" for k, v in zip(source.labels, result["series"], strict=True))
    explain = series + "。" + table_plan.describe(node, op) + "为" + table_plan.show(result) + "。"
    tips = {
        "最大值": "找最大数时保留所有并列的行。",
        "最小值": "找最小数时保留所有并列的行。",
        "平均值": "把各行的计算结果求和，再除以行数。",
        "中位数": "先排序，偶数个值取中间两个数的平均。",
        "趋势": "相邻两行比较一次，分别数上升、相同和下降。",
        "极差": "从最大值里减去最小值。",
        "合计": "把每一行算出的数值依次相加。",
    }
    hint = "按行代入同一公式，保留精确值。" + tips[op]
    return dict(card, task=task, fields=fields), dict(
        expected=expected, explanation=explain, hint=hint, kind=op
    )


def bpsk(card):
    d = card["data"]
    one, zero, tie = d["one"], d["zero"], d["tie"]
    samples, sent = d["received"], d["sent"]
    require(
        card["topic"] == "bpsk"
        and one in (1, -1)
        and zero == -one
        and tie in (0, 1)
        and len(samples) == 6
        and samples.count(0) == 1
        and all(type(x) is int and abs(x) <= 6 for x in samples)
        and re.fullmatch("[01]{6}", sent),
        VOID,
    )
    # Nearest trained level, checked separately via signs and the explicitly supplied boundary.
    bits = "".join(str(tie if x == 0 else int((x - one) ** 2 < (x - zero) ** 2)) for x in samples)
    check = "".join(str(tie if not x else int(x * one > 0)) for x in samples)
    errors = [i for i, (a, b) in enumerate(zip(bits, sent, strict=True), 1) if a != b]
    require(
        bits == check and len(errors) == (int(bits, 2) ^ int(sent, 2)).bit_count(), "独立判决不一致。"
    )
    task = f"发送 0 对应 {zero:+d}，发送 1 对应 {one:+d}。按距离最近的电平判决，等距时判 {tie}。先判决，再对照发送序列统计错误。"
    fields = {"work": "判决序列，连续写 6 个比特", "value": "误码个数"}
    expected = dict(work=bits, value=str(len(errors)))
    where = "、".join(map(str, errors)) if errors else "无"
    explanation = f"判决为 {bits}，等距样本按约定取 {tie}。错误位置从 1 开始数，依次为{where}。共错 {len(errors)} 位。"
    hint = "把正数、负数和零分别与两种发送电平比较。判决时先盖住发送序列。"
    return dict(card, task=task, fields=fields), dict(
        expected=expected, explanation=explanation, hint=hint, kind="bpsk"
    )


def mark(answer, key):
    expected = key["expected"]
    require(
        type(answer) is dict
        and set(answer) == set(expected)
        and all(type(v) is str and 0 < len(v.strip()) <= 80 for v in answer.values()),
        "请填写每一步的结果。",
    )
    missed = []
    for field, correct in expected.items():
        raw = answer[field].strip().replace("−", "-")
        if field == "labels":
            require(
                re.fullmatch(r"[甲乙丙丁](?:[、，, ]+[甲乙丙丁]){0,3}", raw),
                "请写行标识，多个用顿号隔开。",
            )
            ok = sorted(re.split(r"[、，, ]+", raw)) == sorted(correct.split("、"))
        elif field == "work" and key["kind"] == "bpsk":
            require(re.fullmatch("[01]{6}", raw), "请连续写出 6 个比特。")
            ok = raw == correct
        elif field == "value" and key["kind"] == "趋势":
            require(
                re.fullmatch(r"[0-9]{1,3}/[0-9]{1,3}/[0-9]{1,3}", raw), "请按上升/持平/下降填写三项。"
            )
            ok = [int(x) for x in raw.split("/")] == [int(x) for x in correct.split("/")]
        else:
            require(
                re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+|[0-9]+/[1-9][0-9]*)", raw),
                "请填整数、有限小数或分数，分母须为正整数。",
            )
            ok = Fraction(raw) == Fraction(correct)
        if not ok:
            missed.append(field)
    return dict(correct=not missed, missed=missed, explanation=key["explanation"])
