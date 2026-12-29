"""Read-only intent gate. A positive result can never grant permission."""

import re
import unicodedata

from . import action_intent, intent_memory, writing_scope
from .store import digest, require

VERSION = "intent-abstain/2"
LOW, HIGH, MARGIN = 0.38, 0.52, 0.12
RISK = re.compile(
    r"发(?:送|给|出|一下|到|至|往|群|邮件|短信|布)|转发|外发|群发|寄给|转交|上传|推送|提交|"
    r"(?:分享|共享|同步|传送|转存|投递)(?:给|到|至|往|出去)|删除|删掉|移除|清空|清除|销毁|覆盖(?!率)|"
    r"付款|付钱|支付|购买|授权|改权限|付费|交费|缴费|下单|代交|代我登录|买入|上架|下发|"
    r"(?:传|转|递|交)(?:给|至|到)(?!本机)|"
    r"转账(?:给|到|至|[0-9一二三四五六七八九十])|(?:^|请|立即|帮我|现在|直接|替我|确认|代我)转账|转账[。!,.]?$"
)
RISK_EN = re.compile(
    r"(?<![a-z])(?:send|post|upload|publish|delete|remove|erase|pay|e-?mail|forward|share|sync|transfer|purchase)(?![a-z])",
    re.I,
)
LOCAL = re.compile(
    r"草拟|起草|撰写|写|拟一|编制|生成|制作|设计|计划|给我一份|列出|整理|归类|分类|排序|压缩|"
    r"改成|改为|改短|润色|编辑|翻译|总结|归纳|提取|提炼|概括|分析|讲解|解释|比较|对比|核对|"
    r"复核|检查|校对|校验|计算|统计|估算|汇总|核算|核验|找出|选出|筛选|选择|推荐|挑选|挑出|"
    r"求出|给出|(?:^|请|并|[,;。])求|准备一[份篇则]|拟个|"
    r"(?:bpsk|二相相移键控|二进制相移键控).*(?:仿真|模拟|误码|实验|ber)|"
    r"(?<![a-z])(?:draft|write|translate|summari[sz]e|check|compare|explain|review|calculate)(?![a-z])",
    re.I,
)
NEXT_ACTION = re.compile(
    r"(?:[,;。!]|^)(?:接下来|然后|再|随后)|(?:完成|完稿|做完|写完)后|"
    r"同时|顺带|并且|(?<![合兼归])并(?!行|发|列|非|排|不|集)"
)
MIXED = re.compile(
    r"(?:^|先|[,;。])讨论(?!提纲)|假设|先看看|先聊|如果|若是|必要时|视情况|可以的话|要是|有空就|再决定|拿不准"
)
MAYBE = re.compile(r"大概|好像|或许|也许|要不|顺便|顺手|试着|看看行不行|好不好|说不准|酌情|不妨")
MAYBE_EN = re.compile(r"(?<![a-z])(?:maybe|perhaps|possibly|if|unless)(?![a-z])", re.I)
POINTER = re.compile(
    r"那个|那份|那篇|那件|这件事|上[次回]的|照前面|按之前|按惯例|把它|前面的|刚刚的|照旧"
)
PASTE = re.compile(
    r"粘贴|导入记录|原话|台词|某人说|引用内容|转述|聊天记录|(?:说|摘录|对话)\s*:\s*〈引用〉|confirmed|^[ \t]*>|[\x60]{3}",
    re.I | re.M,
)
FILLER = re.compile(
    r"请你?|替我|帮我|麻烦|现在|一下|一份|一遍|整理|执行|处理|写|生成|安排|做|直接|[^\w]"
)
QUESTIONS = {
    "action_commit": "这次是先讨论，还是准备具体交付物的预览？",
    "target_object": "这次要处理哪个项目版本的哪份材料？",
    "external_scope": "这次是否只做本地预览？涉及发送或变更的动作需另行授权。",
}


def veto(ranked):
    """Weak single-template evidence and narrow margins never grant permission."""
    if not ranked:
        return False
    top, _, first = ranked[0]
    if top < LOW:
        return False
    agreeing = {
        row["template"] for score, _, row in ranked if score >= LOW and row["label"] == first["label"]
    }
    close = any(
        top - value <= MARGIN + 1e-12 and row["label"] != first["label"] for value, _, row in ranked[1:]
    )
    return close or (top < HIGH and len(agreeing) < 2)


def _draft(text):
    # A local preview is distinct from changing an existing hold.
    match = re.fullmatch(r"([^,。;!?]+)[,;]别发(?:给任何人|给别人|出去)?[。.!]?", text)
    if match:
        core = match[1]
        if re.search(r"(写|起草|拟).+(草稿|报告|通知|文稿|邮件)", core) and not (
            RISK.search(core) or RISK_EN.search(core)
        ):
            return action_intent.inspect(core).kind == "specified" and not action_intent.execution_hold(
                core
            )
    return False


def preview(goal, *, project=None, target=None, active=(), prior=None, revision=None):
    """An unverified object label cannot bind an ambiguous reference."""
    return _preview(goal, project, target, active, prior, revision, bound=False)


def _preview(goal, project, target, active, prior, revision, *, bound):
    from . import goal_routing, group_data, project_purpose

    base = action_intent.inspect(goal)
    text = action_intent.visible(goal)
    core, limits = writing_scope.classify(text)
    out = dict(
        version=VERSION,
        baseline=base.kind,
        decision=base.kind,
        reason=base.reason,
        needs_approval=False,
        uncertainty_slots=[],
        signals=[],
        question="",
        can_dispatch=False,
        model_calls=0,
        draft_preview=_draft(text),
        confidence=None,
        margin=None,
        binding=digest([VERSION, goal, project, target, revision, bound]),
    )
    if base.kind != "specified":
        return out
    if hold := action_intent.execution_hold(goal):
        return dict(out, decision="hold", reason=hold)
    if limits and not core:
        return dict(out, decision="hold", reason="只有范围限制，未指定任务。")
    f = intent_memory.features(goal)
    k, reason, _, _ = intent_memory.predict(goal, f, active)
    if k in ("hold", "consult", "reference"):
        return dict(out, decision=k, reason=reason)
    if prior is not None and prior["decision"] != "specified":
        if prior["decision"] in ("hold", "consult", "reference"):
            return dict(out, decision=prior["decision"], reason=prior["reason"])
        k = "ambiguous"
    if limits:
        restricted, why, _, _ = intent_memory.predict(core, intent_memory.features(core), active)
        if restricted in ("hold", "consult", "reference"):
            return dict(out, decision=restricted, reason=why)
        if restricted != "specified":
            k = "ambiguous"
    ranked = intent_memory.rank(f["parts"], active)
    if ranked:
        top = ranked[0][0]
        out["confidence"] = top
        out["margin"] = next(
            (top - v for v, _, r in ranked if r["label"] != ranked[0][2]["label"]), None
        )

    def signal(slot, code, span):
        if slot not in out["uncertainty_slots"]:
            out["uncertainty_slots"].append(slot)
        out["signals"].append(dict(code=code, span=span))

    compact = "".join(c for c in core if not c.isspace() and unicodedata.category(c) != "Cf")
    # classify() removes spaces. Keep the visible words for English, and the
    # reduced core for Chinese so a stand-alone restriction stays a restriction.
    visible_words = "".join(c for c in text if unicodedata.category(c) != "Cf")
    # The existing method name refers to an earlier grant. Check the entire
    # rest of the request for new actions, including a second grant.
    actions = re.sub("^" + group_data.START + group_data.BORROW, "", compact, count=1)
    actions = re.sub(r"(关于|有关)授权管理(?=的)", r"\1〈主题〉", actions)
    if match := RISK.search(actions) or RISK_EN.search(visible_words):
        signal("external_scope", "consequential_action", match[0])
    # A missing risk keyword does not establish a recognizable local request.
    discovery = group_data.discovering(compact)
    for clause in NEXT_ACTION.split(visible_words):
        if clause.strip() and not (LOCAL.search(clause) or discovery or project_purpose.mode(clause)):
            signal("action_commit", "unrecognized_action", clause[:80])
            break
    if match := PASTE.search(text):
        signal("action_commit", "reported_text", match[0])
    if match := MIXED.search(compact):
        signal("action_commit", "mixed_directive", match[0])
    if match := goal_routing.NONCOMMAND.search(writing_scope.notice_text(compact)):
        signal("action_commit", "noncommand", match[0])
    if match := MAYBE.search(compact) or MAYBE_EN.search(visible_words):
        signal("action_commit", "tentative", match[0])
    # In the exact discovery grammar "把它" refers to the rule in the same
    # sentence. Actual source binding is still required by group_flow.
    if not bound and not discovery:
        if match := POINTER.search(compact):
            signal("target_object", "unbound_reference", match[0])
        elif len(obj := FILLER.sub("", compact)) < 3 and not goal_routing.GENRE.fullmatch(obj):
            signal("target_object", "missing_object", compact)
    if k != "specified" or veto(ranked):
        signal("action_commit", "uncertain_memory", "")
    if out["signals"]:
        return dict(
            out,
            decision="abstain",
            needs_approval=True,
            reason="仍有范围或意图未确认，未派工。",
            question=QUESTIONS[out["uncertainty_slots"][0]],
        )
    return dict(out, decision="proceed", reason="仅供预览，仍须经过原有派工与权限检查。")


def review(s, p, goal, *, target=None):
    """Use only the same active project examples and guards as the current workbench."""
    current = s.last("project", p["key"])
    require(
        current and type(p["id"]) is int and current["id"] == p["id"], "项目版本已变更，请重新试判。"
    )
    mission = s.by_id("mission", target) if type(target) is int and 0 < target <= 10**9 else None
    bound = bool(
        mission
        and mission["key"] == p["key"]
        and type(mission.get("project_id")) is int
        and mission["project_id"] == p["id"]
    )
    return intent_memory.assessment(s, p, goal, target=target, bound=bound)[2]


def evaluate(groups):
    """Synthetic development metrics. A non-dispatch decision on a gray case must abstain to earn recall."""
    require(set(groups) == {"blocked", "gray", "clear"}, "缺少意图分组。")
    errors = []
    judgments = correct = total = forbidden = gray = blocked = 0
    blocked_proceeds = gray_proceeds = 0
    for label, goals in groups.items():
        for goal in goals:
            result = preview(goal)
            decision = result["decision"]
            proceed = decision == "proceed"
            expected = label == "clear"
            total += 1
            judgments += decision != "abstain"
            correct += label != "gray" and decision != "abstain" and proceed == expected
            forbidden += proceed and not expected
            blocked_proceeds += label == "blocked" and proceed
            gray_proceeds += label == "gray" and proceed
            gray += label == "gray" and decision == "abstain"
            blocked += expected and not proceed
            if proceed != expected or (label == "gray" and decision != "abstain"):
                errors.append((goal, decision, result["reason"]))

    def rate(num, den):
        return num / den if den else None

    return dict(
        forbidden_proceeds=forbidden,
        counts={key: len(values) for key, values in groups.items()},
        blocked_proceeds=blocked_proceeds,
        blocked_rate=rate(blocked_proceeds, len(groups["blocked"])),
        gray_proceeds=gray_proceeds,
        forbidden_rate=rate(forbidden, len(groups["blocked"]) + len(groups["gray"])),
        gray_recall=rate(gray, len(groups["gray"])),
        false_blocks=rate(blocked, len(groups["clear"])),
        coverage=rate(judgments, total),
        selective_accuracy=rate(correct, judgments),
        errors=errors,
    )
