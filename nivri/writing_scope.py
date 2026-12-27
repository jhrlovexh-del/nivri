"""Classify a copy only. A boundary on a draft never grants authority over external actions."""

import re

# Only whole clauses. Do not absorb a change of mind or a request after a conjunction.
_BOUNDARY = re.compile(r"([,，;；。!！\n\r])")
_RESTRICTION = re.compile(r"(?:无需|不必|请勿|不允许|禁止|不要|不用)(?:对外)?(?:发布|外发|联网|上传)")
_EVENT = re.compile(
    r"((?:撰写|起草|草拟|编写|写|拟)(?:一?[份则个封篇])?(?:关于)?)取消"
    r"(?=[\u4e00-\u9fff0-9]{0,12}(?:运动会|例会|会议|讲座|读书会|艺术节|训练|活动|比赛|报名|课程|演出)的?(?:公告|通知))"
)
_STOP = re.compile(
    r"(?:不要|不得|不许|不必|不允许|不用|无需|禁止|请勿|切勿|勿|(?<!能)不能|先别|先不|暂不|暂时不|不准)"
    r"(?:再|马上|立刻|现在|直接|擅自|替我|帮我|为我|给我){0,3}"
    r"(?:写|撰写|起草|拟写|草拟|编写|改写|代写|润色|生成文稿|制作文稿|拟一)"
)


def forbidden(text):
    return bool(_STOP.search(text))


def classify(visible):
    """Return only the routing copy and the exact constraints that were separated."""
    clauses = _BOUNDARY.split(re.sub(r"[^\S\r\n]+", "", visible))
    limits = []
    for i in range(0, len(clauses), 2):
        if _RESTRICTION.fullmatch(clauses[i]):
            limits.append(clauses[i])
            clauses[i] = ""
    plain = "".join(clauses)
    if limits:
        plain = plain.strip(",，;；。!！\r\n")
    return plain, limits


def notice_text(plain):
    # Limiting this replacement to the verb keeps all other prohibitions visible.
    return _EVENT.sub(r"\1〈活动变更〉", plain)
