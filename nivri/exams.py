"""Offline skill drills. Keep generated keys off the agent's prompt."""

from secrets import randbelow, token_hex

from . import profiles
from .learning import text
from .store import digest, integer, require
from .team import member

LABELS = ["正确率", "遗漏率", "事实错误数", "用时秒", "费用", "重复步骤", "需求理解"]
NAMES = ["参赛资格", "开源热度", "边界测试", "统计口径", "能力判断", "来源去重"]


VARIANTS = 68 * 20


def make(lens, index=None):
    offset, gap = divmod(randbelow(VARIANTS) if index is None else index, 20)
    a = offset + 10
    b = a + 1 + gap
    if lens == 0:
        return (
            f"有 {b} 项任务，只有 {a} 项收到可核对的交付记录。还缺几份记录？能认定所有任务已完成吗？",
            [str(b - a), "不能"],
        )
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


def pending(s, n, key):
    task = s.last("exam", key)
    require(task and task["role"] == n and not s.last("grade", key), "考题无效或已提交")
    stamp = profiles.exam_stamp(s, n)
    require(profiles.same_exam(task, stamp), "执行方式或档案已变化，请重新出题")
    require(not s.last("exam_failure", key), "已经登记故障")
    return task


def opened(s, n, key):
    task = pending(s, n, key)
    require(not task.get("holdout") or s.last("exam_open", key), "请先开题")
    return task


def open_exam(s, n, key):
    task = pending(s, n, key)
    require(task.get("holdout") and not s.last("exam_open", key), "请核对保留题状态")
    require(task["seal"] == seal(task), "原题或评分标准已变更")
    s.put("exam_open", key, role=n, exam=task["id"])
    return dict(key=key, role=n, question=task["question"])


def fail(s, n, key, d):
    task = opened(s, n, key)
    require(set(d) == {"op", "role", "key", "receipt", "seconds", "cost_milli"}, "请核对故障信息")
    return s.put(
        "exam_failure",
        key,
        role=n,
        exam=task["id"],
        seconds=integer(d["seconds"]),
        cost_milli=integer(d["cost_milli"]),
        **text(d, "receipt"),
    )


def grade(s, n, key, d):
    task = opened(s, n, key)
    stamp = profiles.exam_stamp(s, n)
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
        if x["role"] == n
        and x["version"] != task["version"]
        and x["suite"] == task["suite"]
        and profiles.same_exam(x, stamp)
        and x.get("holdout", False) == task.get("holdout", False)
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
        holdout=task.get("holdout", False),
        version=task["version"],
        values=values,
        answers=answers,
        worse=worse,
        **stamp,
        **data,
    ) | dict(values=values, worse=worse, reference=task["expected"])


def seal(item):
    return digest(
        [
            item.get(k)
            for k in (
                "role",
                "suite",
                "version",
                "member_id",
                "binding_id",
                *(("connection_revision",) if "connection_revision" in item else ()),
                "question",
                "expected",
                "rubric",
            )
        ]
    )


def issue(s, n, d):
    key = token_hex(8)
    lens = member(s, n)["lens"]
    hold = d.get("holdout", False)
    require(type(hold) is bool, "请指定是否封存")
    excluded = {x["question"] for x in s.get("exam")}
    # Lazy Fisher-Yates over parameter pairs. Different pairs can render the same prompt.
    swaps = {}
    for remaining in range(VARIANTS, 0, -1):
        position = randbelow(remaining)
        index = swaps.get(position, position)
        swaps[position] = swaps.get(remaining - 1, remaining - 1)
        question, expected = make(lens, index)
        if question not in excluded:
            break
    else:
        raise ValueError("缺少未出现的变式，请另补题族")
    item = dict(
        role=n,
        expected=expected,
        suite=lens,
        question=question,
        holdout=hold,
        rubric="two-exact-v1",
        **profiles.exam_stamp(s, n),
        **text(d, "version"),
    )
    if hold:
        item["seal"] = seal(item)
    s.put("exam", key, **item)
    if hold:
        return dict(key=key, role=n, version=item["version"], holdout=True)
    return dict(
        key=key, role=n, question=question, format="有序提交两个短答案，数字用阿拉伯数字，否定答不能。"
    )


def ledger(s, grade_rows=None):
    """Only released questions are visible. Keep every issued item in its original cohort."""
    groups = {}
    pending_items = []
    reserved = []
    seen = set()
    stamps = {}
    if grade_rows is None:
        grade_rows = s.get("grade")
    grades = {x["key"]: x["values"] for x in grade_rows}
    failures = {x["key"]: x for x in s.get("exam_failure")}
    released = {x["key"] for x in s.get("exam_open")}
    for x in s.get("exam"):
        role, key = x["role"], x["key"]
        pool = "holdout" if x.get("holdout") else "practice"
        group = (
            role,
            x["version"],
            x["suite"],
            x.get("member_id"),
            x.get("binding_id"),
            x.get("connection_revision"),
            pool,
        )
        row = groups.setdefault(
            group,
            dict(
                role=role,
                version=x["version"],
                suite=x["suite"],
                binding_id=x.get("binding_id"),
                connection_revision=x.get("connection_revision"),
                pool=pool,
                issued=0,
                repeated=0,
                graded=0,
                failed=0,
                reserved=0,
                pending=0,
                stale=0,
                seconds=0,
                cost_milli=0,
            ),
        )
        row["issued"] += 1
        if x["question"] in seen:
            row["repeated"] += 1
        seen.add(x["question"])
        grade = grades.get(key)
        failure = failures.get(key)
        if grade is not None:
            row["graded"] += 1
            row["seconds"] += grade[3]
            row["cost_milli"] += grade[4]
            continue
        if failure:
            row["failed"] += 1
            row["seconds"] += failure["seconds"]
            row["cost_milli"] += failure["cost_milli"]
            continue
        if role not in stamps:
            stamps[role] = profiles.exam_stamp(s, role)
        if not profiles.same_exam(x, stamps[role]):
            row["stale"] += 1
        elif x.get("holdout") and key not in released:
            row["reserved"] += 1
            reserved.append({k: x[k] for k in ("key", "role", "version", "suite", "at")})
        else:
            row["pending"] += 1
            pending_items.append({k: v for k, v in x.items() if k not in ("expected", "seal")})
    return dict(exam_counts=list(groups.values()), exams=pending_items, reserved=reserved)
