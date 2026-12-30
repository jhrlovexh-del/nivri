"""Optional, generated transfer questions. A score never promotes a skill or a person."""

from datetime import datetime, timedelta
from secrets import randbelow

from .store import integer, require


def public(s, source):
    key = str(source)
    test = s.last("lesson_drill", key)
    if not test:
        return None
    row = {k: test[k] for k in ("id", "question")}
    answers = list(s.get("lesson_answer", key))
    if answers and answers[-1]["drill"] == test["id"]:
        last = answers[-1]
        row.update({k: last[k] for k in ("minutes", "correct", "assisted", "again")})
        row.update(
            due=s.now >= datetime.fromisoformat(last["again"]),
            explanation=test["explanation"],
            attempts=len(answers),
            independent=sum(x["correct"] and not x["assisted"] for x in answers),
        )
    return row


def _issue(s, lesson):
    key = str(lesson["source"])
    prior = lesson["drill"]
    if prior:
        if "correct" not in prior:
            return {"id": prior["id"]}
        require(prior["due"], "尚未到复测时间，请保留首次结果")
    # Construct the answer from the schedule, independently of the language parser.
    x, y, other = 12 + randbelow(21), 8 + randbelow(17), 20 + randbelow(34)
    example = 61 + randbelow(16)
    round_no = 1 + (prior["attempts"] if prior else 0)
    if lesson["code"] in ("match", "limit", "label", "basis"):
        prefix = f"先前建议的 {example} 分钟已否决。现在每天最多 {example - 1} 分钟。"
    else:
        prefix = f"文档举例说一天可用 {example} 分钟。"
    if round_no % 2:
        task = f"实际今天整理 {x} 分钟，再校对 {y} 分钟。明天归档 {other} 分钟。"
    else:
        task = f"今天排练 {other} 分钟。明天讲解 {x} 分钟、演示 {y} 分钟。"
    expected = max(x + y, other)
    return s.put(
        "lesson_drill",
        key,
        standalone=bool(lesson.get("practice_only")),
        question=prefix + task + "计划中最忙的一天共用多少分钟？",
        expected=expected,
        explanation=f"分段用时为 {x} + {y} = {x + y} 分钟，另一天为 {other} 分钟。取较大值 {expected} 分钟。示例、旧值和上限不计入用时。",
    )


def retests(s):
    """After expiry keep the schedule only. Never make an old hint or a grant live."""
    retired = {x["target"] for x in s.get("retire")}
    for key in dict.fromkeys(x["key"] for x in s.get("lesson_answer")):
        source = int(key)
        job = s.by_id("handoff", source)
        if not job or not job.get("review_budget") or job["review_budget"] in retired:
            continue
        budget = s.by_id("remember", job["review_budget"])
        project = s.last("project", job["project"])
        switch = s.last("lesson_switch", key)
        if (
            not budget
            or s.now < datetime.fromisoformat(budget["until"])
            or not project
            or project["id"] != job["project_id"]
            or (switch and not switch["enabled"])
        ):
            continue
        drill = public(s, source)
        # An unfinished old question cannot become a new standalone one.
        if "correct" not in drill and not s.by_id("lesson_drill", drill["id"]).get("standalone"):
            continue
        yield dict(
            source=source,
            project_id=job["project_id"],
            note=job["note"],
            failures=[],
            budget=None,
            enabled=False,
            practice_only=True,
            drill=drill,
            code="standalone",
        )


def action(s, d):
    from .evolution import _find

    source = integer(d["source"], 1)
    lesson = next((x for x in retests(s) if x["source"] == source), None)
    if lesson is None:
        lesson = _find(s, source)
        require(lesson["budget"] and lesson["enabled"], "这条提示暂不可练习")
    if d["op"] == "lesson_drill":
        require(set(d) == {"op", "source"}, "请核对提示")
        return _issue(s, lesson)
    require(
        set(d) == {"op", "source", "drill", "minutes", "assisted"} and type(d["assisted"]) is bool,
        "请如实选择是否借助提示",
    )
    view = lesson["drill"]
    require(
        view and view["id"] == integer(d["drill"], 1) and "correct" not in view, "该题已结束或已换题"
    )
    value = integer(d["minutes"], 0, 1440)
    test = s.by_id("lesson_drill", view["id"])
    correct = test["expected"] == value
    days = 7 if correct and not d["assisted"] else 1
    return s.put(
        "lesson_answer",
        str(lesson["source"]),
        drill=view["id"],
        minutes=value,
        correct=correct,
        assisted=d["assisted"],
        again=(s.now + timedelta(days=days)).isoformat(),
    )
