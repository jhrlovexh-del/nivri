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
    r"(?:写|撰写|起草|拟写|草拟|编写|改写|代写|润色|生成|制作|整理|编制|拟一|拟个|总结|翻译)"
)
_PRACTICE = re.compile(r"(?:由)?我(?:想|要|准备|打算)?(?:先)?(?:自己|来(?:写|做|想))")
_NO_SOLUTION = re.compile(
    r"(?:请)?(?:别|勿|不要|不用)(?:直接)?(?:代做|(?:剧透|给[我出]?|告诉我|揭晓)(?:完整|最终)?答案)"
)
_GUIDANCE = re.compile(
    r"(?:请你?|你们?|我)?(?:先)?(?:只|仅)(?:需要?|要|想要?|负责)?"
    r"(?:提问|问我问题|引导我?|点拨我?|(?:给[我出]?|提供)?"
    r"[一二两三四五六七八九十几0-9]{0,2}(?:[条个些]|点点?)?(?:提示|线索|思路|方向))(?:就好|即可|就行)?"
)


def forbidden(text):
    return bool(_STOP.search(text))


def _clauses(visible):
    return _BOUNDARY.split(re.sub(r"[^\S\r\n]+", "", visible))


def guidance_only(visible):
    """A role in the requested script can also '只提问'. Require an owner-facing cue."""
    parts = [part for part in _clauses(visible)[::2] if part]
    hints = [part for part in parts if _GUIDANCE.fullmatch(part)]
    limits = [part for part in parts if _NO_SOLUTION.fullmatch(part)]
    if not hints and not limits:
        return False
    if len(parts) == 1 or (hints and limits) or any(_PRACTICE.match(part) for part in parts):
        return True
    return any("我" in part or part.startswith(("请", "你")) for part in hints) or any(
        "我" in part or "代做" in part for part in limits
    )


def classify(visible):
    """Return only the routing copy and the exact constraints that were separated."""
    clauses = _clauses(visible)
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
