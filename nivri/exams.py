"""Offline skill drills. Keep generated keys off the agent's prompt."""

from secrets import randbelow, token_hex

from . import profiles
from .learning import text
from .store import integer, require
from .team import member

LABELS = ["正确率", "遗漏率", "事实错误数", "用时秒", "费用", "重复步骤", "需求理解"]
NAMES = ["参赛资格", "开源热度", "边界测试", "统计口径", "能力判断", "来源去重"]


def make(lens):
    a = randbelow(68) + 10
    b = a + 1 + randbelow(20)
    if lens == 1:
        return (
            f"新规要求至少 {b} 名成员。去年允许单人。现有 {a} 人。还差几人？能按去年的规则直接报吗？",
            [str(b - a), "不能"],
        )
    if lens == 2:
        return (
            f"同仓库本周两次快照分别为 {a}、{b} 星，不知道上周数据。净增多少？能推断较上周增速上升吗？",
            [str(b - a), "不能"],
        )
    if lens == 3:
        return (
            f"数组长度 {b}，下标从零开始。最后合法下标和首个越界的非负下标各是几？",
            [str(b - 1), str(b)],
        )
    if lens == 4:
        return (
            f"预期采集 100 次，收到 {b} 次，其中 {a} 次有效。全程可用率是多少（整数百分数）？全程分母是多少？",
            [str(a) + "%", "100"],
        )
    if lens == 5:
        return (
            f"甲通过助手跟做 {b} 次，乙独立完成并排错 {a} 次，二人都未教学。谁提供了独立实现证据？可据此确认最高 L5 吗？",
            ["乙", "不能"],
        )
    return (
        f"有 1 条首发、{a} 条逐字转载，另有 {b} 个相互独立的原始观测。有几份独立证据？转载能单独作为新证据吗？",
        [str(b + 1), "不能"],
    )


def grade(s, n, key, d):
    task = s.last("exam", key)
    require(task and task["role"] == n and not s.last("grade", key), "考题无效或已提交")
    stamp = profiles.exam_stamp(s, n)
    require(profiles.same_exam(task, stamp), "执行方式或档案已变化，请重新出题")
    resp = d["answers"]
    require(type(resp) is list and len(resp) <= 2 and all(type(r) is str for r in resp), "answers")
    answers = [r.strip() for r in resp] + [""] * (2 - len(resp))
    hits = sum(x == y for x, y in zip(answers, task["expected"]))
    missing = answers.count("")
    data = text(d, "receipt")
    values = [
        hits / 2,
        missing / 2,
        2 - missing - hits,
        integer(d["seconds"]),
        integer(d["cost_milli"]),
        integer(d["repeats"]),
        integer(d["fit"], 0, 2),
    ]
    past = [
        x
        for x in s.get("grade")
        if x["role"] == n and x["version"] != task["version"] and x["suite"] == task["suite"]
    ]
    worse = []
    if past:
        worse = [
            LABELS[i]
            for i, (a, b) in enumerate(zip(past[-1]["values"], values))
            if (a > b if i in (0, 6) else a < b)
        ]
    return s.put(
        "grade",
        key,
        role=n,
        suite=task["suite"],
        version=task["version"],
        values=values,
        answers=answers,
        worse=worse,
        **stamp,
        **data,
    ) | dict(values=values, worse=worse, reference=task["expected"])


def issue(s, n, d):
    key = token_hex(8)
    lens = member(s, n)["lens"]
    question, expected = make(lens)
    # Reuse neither an answer key nor the seed in the public part of this response.
    item = text(d, "version")
    s.put(
        "exam",
        key,
        role=n,
        expected=expected,
        suite=lens,
        question=question,
        **profiles.exam_stamp(s, n),
        **item,
    )
    return dict(
        key=key, role=n, question=question, format="有序提交两个短答案，数字用阿拉伯数字，否定答不能。"
    )
