"""Local writing preferences, applied only after membership, model and reviewer checks."""

import re
from itertools import product

from .roles import role_for
from .store import digest, require

VERSION = "writing-duties/1"
BAD = "文稿分工与当时的成员职责不符。"
# Owner instructions can include exclusions. Ignore those clauses, never grant permissions.
EXCLUDE = re.compile(
    r"不负责|不承担|不得|不要|禁止|无需|不参与|不做|不写|不含|除外|不涉及|\b(?:no|not|except|avoid|never)\b",
    re.I,
)
GENERIC = {"负责", "完成", "撰写", "正文", "编写", "内容", "栏目", "标题", "协助", "要求", "任务"}


def topics(text):
    """Match Chinese terms and whole Latin words without treating instructions as commands."""
    terms = set()
    for clause in re.split(r"[。！？；，,.!?;\n]", text.casefold()):
        if EXCLUDE.search(clause):
            continue
        terms.update(re.findall(r"[a-z][a-z0-9]+", clause))
        for word in re.findall(r"[\u4e00-\u9fff]+", clause):
            terms.update(word[i : i + 2] for i in range(len(word) - 1))
    return terms - GENERIC


def prepare(s, crew):
    """Keep private terms on disposable copies, never in the roster or model input."""
    writers, sources = [], []
    for seat in crew:
        m = s.by_id("member", seat["member"])
        require(m and m["number"] == seat["role"] and not seat.get("provider"), BAD)
        if m["mission"] != role_for(m["lens"]).mission:
            sources.append([m["id"], m["mission"]])
            seat = dict(seat, _duties=topics(m["mission"]))
        writers.append(seat)
    return writers, dict(version=VERSION, basis=digest(sources)) if sources else None


def assign(tasks, crew, brief):
    """Find a joint assignment so a generic first task cannot consume the sole specialist."""
    if not any("_duties" in seat for seat in crew):
        return None
    subjects = (
        [topics("、".join(group["labels"])) for group in brief["groups"]]
        if brief
        else [topics(task["task"]) for task in tasks]
    )
    scores = [
        [
            (
                len(subject & seat.get("_duties", set())),
                len(subject & topics(seat["specialty"])),
                -seat["role"],
            )
            for seat in crew
        ]
        for subject in subjects
    ]
    if not any(match for row in scores for match, _, _ in row):
        return None

    def rank(option):
        return (
            sum(match > 0 for match, _, _ in option),
            sum(match for match, _, _ in option),
            sum(title for _, title, _ in option),
            tuple(number for _, _, number in option),
        )

    roles = []
    for i in range(0, len(tasks), len(crew)):
        group = scores[i : i + len(crew)]
        # At most three tasks. A better-ranked seat is always free above rank len(group).
        choices = [sorted(row, reverse=True)[: len(group)] for row in group]
        plans = (p for p in product(*choices) if len({entry[2] for entry in p}) == len(group))
        roles.extend(-entry[2] for entry in max(plans, key=rank))
    return roles
