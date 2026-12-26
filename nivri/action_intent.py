"""Distinguish a request to proceed from identification of its object.

Only the separate resume operation carries a checked task id. No free text can
authorize switching providers or replaying an old action.
"""

import re
from dataclasses import dataclass

from .store import require

_QUOTES = re.compile(r'《[^》]*》|「[^」]*」|“[^”]*”|‘[^’]*’|"[^"]*"')
_HOLD = re.compile(
    r"(?:先|暂时|现在|暂且)?(?:别动|别发|别跑|别做|别写|别开始|别启动|别执行|不要执行|不要启动|不要运行|"
    r"不执行|先不做|先不跑|暂不|暂停|暂缓|取消本次|等我(?:确认|同意|决定|说)|等一下|等等再|还不确定)"
    r"|^(?:先等|先别|还没决定|暂且不|do not |wait\b|stop\b|don['’]t\b)",
    re.I,
)
_EXAMPLE = re.compile(
    r"^(?:假如|比如|例如|举例|打个比方|如果我|假设|示例|例子|仅供|只是|只问|请解释一下能否|我想知道|假想)"
)
_CONSULT = re.compile(
    r"^(?:请问|怎么|能不能先|如何|是否|我想咨询|可不可以先|为什么|what\b|how\b|why\b)|[?？]\s*$", re.I
)
_REFERENCE = re.compile(
    r"(?:好的?|可以|行|请|嗯|马上|现在|就|直接|帮我|确认|再次?|接着|继续|开始|允许|同意|按照|按|照办|照|用|"
    r"前面|刚才|刚刚|上次|上一次|之前|刚说|这个|那个|上个|原来|前一个|刚提到|你说|你的|"
    r"的|该|这|那|原|方案|建议|计划|任务|操作|步骤|上面|做|办|执行|启动|运行|跑|开工|开跑|来|下去|"
    r"完|一遍|一次|一下|了|吧|对|没问题|是|落实|推进|处理|提交|ok|yes|run|resume|continue)",
    re.I,
)


@dataclass(frozen=True)
class Intent:
    kind: str
    reason: str = ""


def mask_quotes(goal):
    return _QUOTES.sub("〈引用〉", goal)


# Whether the sentence names a task is distinct from whether the owner wants it run now.
_DEFER = re.compile(
    r"(?:先|暂时|暂且|仅|只)(?:帮我|替我|给我)?(?:收着|存着|留着|记着|记下|存下|记一下|存一下|收好|记住|"
    r"做个记录|做个备忘|放一放|放着|搁着|保存起来|留个记录|放到待办|放进待办)"
    r"|(?:等我|待我)(?:通知|发话|说开始|回来|回复|点头|看完)|(?:以后|下次|过几天|回头|明天|有空)(?:再做|再执行|再开始|再写|再说)"
    r"|(?:先不|暂时不用|不必|无需|别急着)(?:写|做|跑|发|开始|执行|分析|派工|安排)"
)


def execution_hold(goal):
    text = re.sub(r"\s+", "", mask_quotes(goal))
    if _DEFER.search(text):
        return "这条指令要求留存或稍后处理，未派工。需要留存时可写入笔记。"
    return ""


def inspect(goal):
    require(type(goal) is str and 0 < len(goal.strip()) <= 1000, "请写下具体目标。")
    # Quoted titles and examples in a requested document are not executable directives.
    text = mask_quotes(goal.strip())
    if _HOLD.search(text):
        return Intent("hold", "你提到了暂停或尚待确认，未开始协作。")
    if _EXAMPLE.search(text) or _CONSULT.search(text) or text == "〈引用〉":
        return Intent("consult", "这句话像提问或举例，未派工。可以在「问成员」里讨论。")
    compact = re.sub(r"[\s、，,。.!！:：;；]+", "", text)
    pos = 0
    while token := _REFERENCE.match(compact, pos):
        pos = token.end()
    if pos == len(compact):
        return Intent(
            "reference",
            "你希望继续，但还缺具体任务。请打开对应的中断任务选择接续，或补充新的交付目标。",
        )
    return Intent("specified")
