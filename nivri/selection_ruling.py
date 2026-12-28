"""Bounded handoff for the two final selection stages, never used in blind answers."""

import re

from . import mission_flow

VERSION = "selection-ruling/1"
NOTICE = "返工和复核时由程序配对格号与原值，成员选择依据。通过票只针对所列末稿，核算仍独立执行。"
_MEMBER = re.compile(
    r"^(?:请)?(?:让|由|安排)?(?:两名|两位|2名|2位)(?:本机|本地)?成员"
    r"(?:(?:分别|独立)(?:选型|核对|评估)[，,]|(?:分别|独立)(?=选出|筛选出|选择|推荐|找出|挑选|挑出))"
    r"|^(?:请)?(?:让|由)?(?:本机|本地)?团队独立(?:选型|核对)[，,]"
)


def split(goal):
    """A directive must open the sentence. Keep the complete goal in the record."""
    plain = re.sub(r"[ \t\r\n]+", "", goal.strip())
    rest, n = _MEMBER.subn("", plain, count=1)
    return bool(n), rest


def prepare(task, options, *, reviewing, other):
    """Offer every source cell and no ranking, eligibility or answer key."""
    sources = [f"{k}={v['raw']}" for k, v in task.facts.items()]
    fields = dict(quote=dict(type="string", enum=sources))
    if reviewing:
        primary = other["answer"].get("pick")
        accept = [f"通过｜{primary}"] if primary in options else []
        choices = accept + [f"{v}｜{k}" for v in ("退回", "暂缓") for k in options]
        fields["ruling"] = dict(type="string", enum=choices)
        prompt = (
            f"独立复核末稿 #{other['id']}。ruling 写裁决｜你自己的方案。"
            "仅当末稿的方案及引用都成立才能通过。有错误选退回，证据不足选暂缓。"
            "若末稿无效，不能通过。"
        )
    else:
        fields["pick"] = dict(type="string", enum=options)
        prompt = "根据原表和核对意见修订建议，pick 写本次方案。"
    return (
        prompt + "quote 从原表选一条支持你判断的格号=原值。只输出 JSON。",
        "\n引用备选 " + " ".join(sources),
        mission_flow._object(**fields),
    )


def normalize(answer):
    """Only after the exact schema membership check. Never fix a participant's choice."""
    if not answer:
        return {}
    cell, value = answer["quote"].split("=", 1)
    if "ruling" in answer:
        verdict, pick = answer["ruling"].split("｜", 1)
        return dict(pick=pick, cell=cell, value=value, verdict=verdict)
    return dict(pick=answer["pick"], cell=cell, value=value)
