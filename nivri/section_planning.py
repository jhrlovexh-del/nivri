"""Compile declared sections without inferring new work. Reconstruct provenance after review."""

import re

from . import action_intent, incident
from .store import require

VERSION = "sections/1"
EDITING = "sections/2"
BOUNDED = "sections/3"
TRANSFER = "sections/4"
LIMITED = (BOUNDED, TRANSFER)
EDITOR_VERSIONS = (EDITING, *LIMITED)
BAD = "请列出 2 至 10 个不同的简短栏目，使用顿号分隔。未拆除或合并你的要求。"
LABEL = re.compile(r"[\w -]{1,24}")
BOUNDARY = "。；;\n"
SEQUENTIAL = re.compile(
    r"承接|前文|上一(?:节|段|部分|项)|依次(?:撰写|写|完成|续写|执行)|逐段续写|串行|先后依赖|上文|循序渐进"
)


def ordered(goal):
    hits = [
        m
        for m in incident._LIST.finditer(goal)
        if not goal[: m.start()].rstrip(" \t")
        or goal[: m.start()].rstrip(" \t").endswith(tuple(BOUNDARY))
    ]
    if not hits:
        return []
    labels = [part.strip() for m in hits for part in re.split("[、,，]", m[1])]
    require(
        2 <= len(labels) <= 10 and all(LABEL.fullmatch(x) and re.search(r"[^\W_]", x) for x in labels),
        BAD,
    )
    require(len({re.sub(r"[\s_-]+", "", x).casefold() for x in labels}) == len(labels), BAD)
    require(incident.requirements(goal) == sorted(labels), BAD)
    return labels


def sections(goal):
    labels = ordered(goal)
    if not labels:
        return None
    common = incident._LIST.sub("", goal).strip(" \t。；;\n")
    require(bool(common), "还需要说明文稿的主题。")
    sequential = bool(SEQUENTIAL.search(action_intent.mask_quotes(common)))
    width = min(len(labels), 3)
    q, extra = divmod(len(labels), width)
    groups = []
    start = 0
    for n in range(width):
        size = q + int(n < extra)
        own = labels[start : start + size]
        task = (
            "只撰写"
            + "、".join("「" + x + "」" for x in own)
            + "的正文。每个标题单独起行，按“标题：具体内容”给出可直接使用的文字。"
        )
        groups.append(dict(labels=own, task=task, after=n if sequential else 0))
        start += size
    return dict(source="用户明确的栏目", topic=common, labels=labels, groups=groups, serial=sequential)


def descriptors(brief):
    return [dict(task=item["task"], after=item["after"]) for item in brief["groups"]]


def focus(brief, part):
    own = brief["groups"][part - 1]
    return (
        "共同目标（仅供取材，不重写其他栏目）\n"
        + brief["topic"]
        + "\n负责栏目\n"
        + "、".join(own["labels"])
        + "\n"
    )


def feedback(error):
    return {
        "task": "每项 task 必须为 4 至 180 个字符，请展开短标题，写清要写的具体内容。",
        "duplicate": "两个任务内容重复或没有实质文字。分配互不重复的内容，不用数字区分同一任务。",
        "dependency": "每项只给出 task 和 after。第一项的 after 为 0，以后只允许引用已经列出的任务序号，不能引用自己。",
        "plan": "tasks 必须是只有 2 至 3 项的数组，仅输出包含 tasks 的对象。",
    }.get(str(error), "上次不是可解析的 JSON 对象。请只输出含 tasks 数组的 JSON。")


def parse_sections(labels, text):
    """Conservative joining only. A free-form draft still needs the editor and review."""
    rx = re.compile(
        r"(?m)^[ \t]*(?:#{1,6}\s+)?(?:\*\*)?("
        + "|".join(map(re.escape, sorted(labels, key=len, reverse=True)))
        + r")(?:\*\*)?[ \t]*[：:]"
    )
    hits = list(rx.finditer(text))
    if not hits or text[: hits[0].start()].strip():
        return []
    return [
        (m[1], text[m.end() : hits[n + 1].start() if n + 1 < len(hits) else None].strip())
        for n, m in enumerate(hits)
    ]


def assemble(brief, parts):
    if not brief or len(parts) != len(brief["groups"]):
        return None
    seen = set()
    for group, part in zip(brief["groups"], parts, strict=True):
        contents = parse_sections(brief["labels"], part["text"])
        if [name for name, _ in contents] != group["labels"]:
            return None
        for _, body in contents:
            normalized = re.sub(r"[\W_]+", "", body).casefold()
            if (
                len(normalized) < 6
                or normalized in seen
                or re.search(r"待补充|尚未填写|请自行|此处省略|占位符|TODO|TBD", body, re.I)
            ):
                return None
            seen.add(normalized)
    return "\n".join(part["text"].strip() for part in parts)


def kept(goal, parts, tasks, final):
    """Record one exclusive literal match per final contribution, never an influence score."""
    out = []
    for n, (record, task) in enumerate(zip(parts, tasks, strict=True)):
        others = [goal, *(s["text"] for i, s in enumerate(parts) if i != n)]
        text = record["text"]
        hit = None
        for width in (20, 14, 10, 8):
            for i in range(len(text) - width + 1):
                fragment = text[i : i + width]
                if (
                    "\n" in fragment
                    or not fragment[0].isalnum()
                    or not fragment[-1].isalnum()
                    or len(re.sub(r"[\W_]+", "", fragment)) < 8
                    or fragment not in final
                ):
                    continue
                if not any(fragment in origin for origin in others):
                    hit = fragment
                    break
            if hit:
                break
        out.append(dict(part=task["index"], role=task["role"], receipt=record["id"], quote=hit))
    return out
