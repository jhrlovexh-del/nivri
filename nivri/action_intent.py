"""Distinguish a request to proceed from identification of its object.

Only the separate resume operation carries a checked task id. No free text can
authorize switching providers or replaying an old action.
"""

import re
import unicodedata
from dataclasses import dataclass

from . import writing_scope
from .store import require

_QUOTES = re.compile(r'《[^》]*》|「[^」]*」|“[^”]*”|‘[^’]*’|"[^"]*"')
_HOLD = re.compile(
    r"(?:先|暂时|现在|暂且)?(?:别动|别发|别跑|别做|别写|别开始|别启动|别执行|不要执行|不要启动|不要运行|"
    r"不执行|先不做|先不跑|暂不|暂停|暂缓|取消本次|等我(?:确认|同意|决定|说)|等一下|等等再|还不确定)"
    r"|^(?:先等|先别|还没决定|暂且不|(?:please[,\s]+)?(?:do not\b|wait\b|stop\b|don['’]t\b|never\b))",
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


# Quotation rules used for new decisions. Do not change the fingerprints of old examples.
_INLINE = re.compile(r"\x60[^\x60\r\n]*\x60|(?<![a-zA-Z])'[^'\r\n]*'(?![a-zA-Z])")
# The gate and the refusal parser must agree on which verbs describe work.
# Negative-only verbs must not make an unsupported request executable.
LOCAL_ACTIONS = (
    r"草拟|起草|撰写|写|拟一|拟个|编制|生成|制作|设计|计划|给我一份|列出|整理|归类|分类|排序|压缩|"
    r"改成|改为|改短|润色|编辑|翻译|总结|归纳|提取|提炼|概括|分析|讲解|解释|比较|对比|核对|"
    r"复核|检查|校对|校验|计算|统计|估算|汇总|核算|核验|找出|选出|筛选|选择|推荐|挑选|挑出|"
    r"求出|给出|准备一[份篇则]"
)
_STOP = re.compile(
    r"(?:不要|不得|不许|不必|不允许|不用|无需|禁止|勿|(?<!能)不能|先不|暂时?不|不准|不需要|不想|"
    r"(?<![分识类级区个特别性鉴辨甄])别|(?:^|[,。;:])不)"
    r"(?:先|再|马上|立刻|立即|现在|直接|擅自|替我|帮我|为我|给我|继续|急着|去|进行){0,4}"
    r"(?:(?:把|将|对|给|为)[^,。;:!?\n]{1,60}?)?"
    rf"(?:{LOCAL_ACTIONS}|拟写|编写|改写|代写|模拟|开发|测试|复算|评估|求|执行|运行|处理|准备|做|产出)"
)
_SUSPEND = re.compile(
    r"(?:(?:先|现在|暂时)?(?:不(?:要|能|必|用)?|禁止|别|勿)(?:急着|着急|立刻|马上|再|现在|直接)?"
    r"(?:派工|安排执行|分配给|派给|交给团队|动手|开工|处理|落实|提交|启动|开始|下发|执行|运行))"
    r"|(?:取消|撤回|停止|中止|终止|搁置)(?:这个|这项|本次|上个|该)(?:任务|委托|操作|请求|协作)"
    r"|(?:我|我们|本人)(?:还|尚)?(?:没|没有|未)(?:批准|授权|同意|答应|决定|确认)"
    r"|(?:暂时|还|尚)?(?:没(?:有)?|未)(?:决定|确定|想好)(?:是否|要不要|要不|能否|需不需要)"
    r"|(?:没|未)(?:批|定|确认|签字|通过|授权)(?:准|好|完|下来)?(?:之前|以前|前)(?:先)?(?:不得|不要|不能|请勿|别)"
    r"|(?:以后|过几天|回头|有空|明天|后天|今晚|晚些?点|下(?:个)?(?:周|星期|月)[一二三四五六日天]?)"
    r"(?:再|才)(?:帮我|给我)?(?:写|生成|做|跑|出|安排|派|整理|处理|分析|计算|启动|开工|执行|说)"
)
# Require evidence that starting depends on an event, not simply an ordered work plan.
_GATE = re.compile(
    r"(?:只有|要是|若|如果|只在|除非)[^。；;！？!?]{1,60}?(?:才|方可|才能)(?:帮我|请|开始|可以|能|允许)?"
    r"(?:写|生成|做|派|出|安排|整理|分析|执行|启动|处理|开工|计算|发给)"
    r"|(?:^|[，,：:。；;])(?:请)?(?:等到?|待|收到|拿到|一旦|经|在)[^。；;！？!?]{1,45}?"
    r"(?:批准|批下|签字|签收|定稿|到齐|齐全|齐了|确认|审核|回复|同意|许可|授权|通过|就绪|发话|说好|点头|答复)"
    r"(?:了|来)?(?:以后|之后|之前|前|后|时|[，,])?(?:[，,])?(?:请|再|才|方可|才能|可以|以后|之后|之前|前|后|时|$)"
    r"|(?:批准|批下来|签字|确认|同意|许可|授权|签收|定稿|通过审批|审核通过|审批通过|收齐|到齐|齐全|到位|就绪|给出答复|收到回复)"
    r"(?:了)?(?:之后|以后|之前|后|前)(?:[，,])?(?:才|再|方可|请|可以|才能|才能够|"
    r"(?:帮我|为我|给我|替我)?(?:写|撰写|起草|整理|生成|制作|准备|安排|派工|开工|计算|运行|处理|启动|执行))"
)
_TALK = re.compile(
    r"能不能(?:给我|帮我)?(?:撰写|写|起草|拟|编写)|"
    r"(?:^|[，,。：:；;])(?:我|我们|请)?(?:暂时|目前|现在|先)?(?:只|仅)(?:是)?(?:想|需要)?(?:讨论|聊|问问|咨询|了解|探讨)"
    r"|(?:先聊聊?|先讨论一下|先谈谈)(?:思路|可行性|可能性|能否|怎么|如何)(?:[。！!]?$|[，,]先不)"
    r"|(?:^|[，,：:。；;])(?:我|这)?(?:只|仅)?(?:是)?(?:举个例子|一个例子|做个假设|举例说明一下)[，,：:]"
    r"|^(?:你觉得|能否说说|可否解释|能否讲讲|我想了解)"
    r"|(?:怎么(?:写|做|算|办|安排|处理)|是否可行|行不行|合适吗|可不可以|能不能做)(?:比较好)?(?:啊|呢|吗)?[。!！]?$"
)
_WAIT_EN = re.compile(
    r"\b(?:hold off\b|only (?:after|when)\b|wait (?:for|until)\b|not yet\b|do not start\b)", re.I
)
_ASK_EN = re.compile(r"^(?:could|can|would) you (?:explain|discuss|tell me)\b", re.I)
_PRIVATE = re.compile(
    r"(?:不必|请勿|不允许)(?:对外)?(?:联网|外发|上传)|"
    r"(?:两名|两位|2名|2位)(?:本机|本地)成员|(?:本机|本地)团队独立(?:选型|核对)|"
    r"(?:仅限?|只(?:能|限)?|限定|限于|必须)(?:在|用|使用|交给|通过)?(?:本地|本机|离线|这台电脑)"
    r"|(?:禁止|不可|不得|不(?:要|能|用|允许|许|可|准)?|别|勿|无需)(?:向外|对外|给外部|自动)?"
    r"(?:上传|上网|联网|外发|外传|发送到云|发送给第三方|(?:用|使用|调用|走|切换到|接入)?"
    r"(?:云端|云服务|云模型|远程模型|外部模型|外部服务|第三方|订阅|chatgpt|gpt))"
    r"|(?:本机|本地)(?:处理|运行|执行|模型)(?:即可|就好|就行|限定)"
    r"|(?:localonly|offlineonly|ondeviceonly|do(?:not|n't)(?:upload|sendexternally)|noexternal(?:services|models))",
    re.I,
)


def visible(goal):
    normalized = unicodedata.normalize("NFKC", goal.strip())
    text = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    return _INLINE.sub("〈引用〉", mask_quotes(text))


def local_only(goal):
    return bool(_PRIVATE.search(re.sub(r"[\s‐‑-]+", "", visible(goal))))


def external_guard(goal):
    require(type(goal) is str and goal.strip(), "请先核对本次目标")
    require(not local_only(goal), "这次要求仅在本机处理，请改选本机模型。未连接外部服务。")


# Whether the sentence names a task is distinct from whether the owner wants it run now.
_DEFER = re.compile(
    r"(?:先|暂时|暂且|仅|只)(?:帮我|替我|给我)?(?:收着|存着|留着|记着|记下|存下|记一下|存一下|收好|记住|"
    r"做个记录|做个备忘|放一放|放着|搁着|保存起来|留个记录|放到待办|放进待办)"
    r"|(?:等我|待我)(?:通知|发话|说开始|回来|回复|点头|看完)|(?:以后|下次|过几天|回头|明天|有空)(?:再做|再执行|再开始|再写|再说)"
    r"|(?:先不|暂时不用|不必|无需|别急着)(?:写|做|跑|发(?!布)|开始|执行|分析|派工|安排)"
)


def execution_hold(goal):
    text = re.sub(r"\s+", "", visible(goal))
    if _DEFER.search(text):
        return "这条指令要求留存或稍后处理，未派工。需要留存时可写入笔记。"
    return ""


def inspect(goal):
    require(type(goal) is str and 0 < len(goal.strip()) <= 1000, "请写下具体目标。")
    # Quoted titles and examples in a requested document are not executable directives.
    text = visible(goal)
    clause = re.sub(r"\s+", "", text)
    if _GATE.search(clause) or _WAIT_EN.search(text):
        return Intent("hold", "开工条件尚待确认，未派工。条件满足后请更新本次目标。")
    if _TALK.match(clause) and not _HOLD.search(text):
        return Intent("consult", "本次只讨论，未派工。可以在「问成员」里继续。")
    if _HOLD.search(text) or _SUSPEND.search(clause) or _STOP.search(clause):
        return Intent("hold", "你提到了暂停或尚待确认，未开始协作。")
    if writing_scope.guidance_only(text):
        return Intent("consult", "这次由你自己完成，未派工。可以在「问成员」里逐步讨论。")
    if (
        _EXAMPLE.search(text)
        or _CONSULT.search(text)
        or _TALK.search(clause)
        or _ASK_EN.search(text)
        or text == "〈引用〉"
    ):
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
