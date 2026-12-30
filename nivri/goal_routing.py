"""A read-only local preview. Only an exact recompile may open one of the existing executors."""

import re
from dataclasses import dataclass

from . import (
    action_intent,
    bpsk,
    brief_material,
    failure_review,
    group_data,
    group_flow,
    group_reuse,
    intent_memory,
    project_purpose,
    section_planning,
    selection_data,
    selection_plan,
    selection_recall,
    selection_ruling,
    source_revisions,
    table_plan,
    table_replay,
    writer_transfer,
    writing_memory,
    writing_scope,
)
from .store import digest, integer, require

VERSION = "local-goal/10"
STALE = "目标、来源、项目版本或执行条件已变化。请重新查看本机分工。"
UNSUPPORTED = "没有找到能核对这项交付的处理方式。请明确要写的文稿、选型限制、表格指标或 BPSK 实验条件。"
MANY = "当前项目有多份资料符合目标。请指定其中一份，或在目标下一行直接附上本次表格。"
INSTRUCTION = "只在本机处理一项明确目标，未开始协作。"
DOCUMENT = re.compile(
    r"准备一(?:份|篇|则)|"
    r"撰写|起草|拟写|写一|写个|写份|写篇|编写|整理|改写|润色|草拟|生成|制作|拟一|拟个|写出"
)
GENRE = re.compile(
    r"简介|公告|宣传稿|"
    r"文稿|草稿|提纲|大纲|通知|新闻稿|主持稿|发言稿|文章|短文|报告|邀请函?|邮件|文案|讲稿|演讲|说明|介绍|摘要|总结|简报|讲义|教程|计划书|策划书|开场白|清单|台词|指南|读后感|随笔|解说词|演示词|主持词|问答稿|要点|广播稿|一封信"
)
ACTION = re.compile(r"给我写|帮我写|请写|^写|^拟|写给")
EXTERNAL = re.compile(
    r"外发|群发|发给|转发|发到|发送|上传|发布|上架|代交|提交到|买入|付款|付费|下单|下发|发出去|联网|调用.{0,8}(?:订阅|接口)|代我登录|删除|清空|改权限|推送到|(?:chatgpt|claude|gemini|grok|codex)订阅",
    re.I,
)
SECOND = re.compile(
    r"(?:然后|再|并且|同时|并|顺便|接着|还要|[,，;；。])(?:请|帮我|给我|用本机)?(?:运行|执行|选出|比较|模拟|计算|统计|启动|分析|仿真|写一|改写|生成|复核|检测|测试|检索)"
)
NONCOMMAND = re.compile(
    r"^(?:先不|不用|暂时不|等(?:会|下|到)|只看|仅看|能否|能不能|要不要|能不|如果|假定|假设|请问|能帮|可否|问一下|帮我看看能不能|想问|只是想|有空再|考虑|我在想|我打算|我计划|我想|以后|等我|下一次|有时间再|万一)|[吗么呢嘛吧]?[?？]|(?:行不行|好不好|可以吗|能做吗|如何做|能行吗|怎么做|先不做|以后再|先别|先不要|不着急|不需要|等通知|待确认|先留着|说说看|暂时不用|无需执行|不用做|不必做|别急|算了|取消|只是举例|未确认|先放着|看看就好)|(?:吗|呢|么|嘛)[。!！]*$"
)
MODULATION = re.compile("bpsk|二进制相移键控|二相相移键控", re.I)
CHOICE = re.compile("选出|筛选|选择|推荐|挑选|挑出")


@dataclass(frozen=True)
class Source:
    table: str
    ref: dict | None

    @property
    def label(self):
        return self.ref["label"] if self.ref else "本次提供的表格"


def inputs(text):
    require(type(text) is str and 0 < len(text.strip()) <= 7100, INSTRUCTION)
    lines = text.strip().splitlines()
    if (
        len(lines) >= 2
        and "," in lines[1]
        and not lines[1].startswith(("要求", "注意", "包括", "必须包含"))
    ):
        return lines[0].strip(), "\n".join(lines[1:])
    return text.strip(), ""


_METRICS = "|".join(map(re.escape, sorted(table_replay.ALIASES, key=len, reverse=True)))
_METRIC = re.compile(
    r"(?<=[\w)|%])(?:" + _METRICS + r")(?=$|[.,，;；。\n]|和|及|与|、|并求|的[\w]{1,24}$)"
)


def directional(goal):
    text = re.sub(r"\s+", "", action_intent.visible(goal))
    if not project_purpose.mode(goal):
        return False
    if (DOCUMENT.search(text) or ACTION.search(text)) and GENRE.search(text):
        return False
    if project_purpose.mode(goal) in ("update", "deliver", "challenge", "team_challenge"):
        return True
    if brief_material.required(goal) or MODULATION.search(text) or group_data.requested(text):
        return False
    if "方案" in text and (CHOICE.search(text) or "找出" in text):
        return False
    return not re.search(r"(?<=[\w)|%])(?:" + _METRICS + r")(?=$|[.,，;；。\n]|和|及|与|、|并求)", text)


def identify(s, p, goal, csv):
    intent = action_intent.inspect(goal)
    require(intent.kind == "specified", intent.reason)
    if hold := action_intent.execution_hold(goal):
        raise ValueError(hold)
    kind = _delivery(s, p, goal, csv)
    intent_memory.guard(s, p, goal)
    return kind


def _delivery(s, p, goal, csv):
    text, limits = writing_scope.classify(action_intent.visible(goal))
    if limits:
        require(text, INSTRUCTION)
        rest = action_intent.inspect(text)
        require(rest.kind == "specified", rest.reason)
        require(not action_intent.execution_hold(text), "这项要求尚未允许开工。")
    plain = re.sub(r"\s+", "", text)
    require(
        not EXTERNAL.search(plain), "本机自动分工不能代为发送、联网、发布或改变账户。请只指定本机交付。"
    )
    document = (DOCUMENT.search(plain) or ACTION.search(plain)) and GENRE.search(plain)
    executable = writing_scope.notice_text(plain) if document else plain
    require(not NONCOMMAND.search(executable), "可能是提问、暂缓或条件尚未确定，未派工。")
    require(not limits or document, INSTRUCTION)
    if project_purpose.mode(goal) in ("update", "deliver", "challenge", "team_challenge"):
        require(not csv, "项目核对不接收未指定用途的表格。")
        return project_purpose.KIND
    if brief_material.required(goal):
        require(not csv, brief_material.UNBOUND)
        brief_material.instruction(goal)
        return "brief"
    if document:
        require(
            not csv
            and not SECOND.search(plain)
            and not re.search(
                r"执行代码|执行程序|运行仿真|跑一下|跑仿真|实际运行|编写代码|实测后", plain
            ),
            "文稿中还含有其他操作或表格。请先明确本次要完成的一项交付。",
        )
        return "text"
    if MODULATION.search(plain):
        require(not csv, "实验不能把表格当作仿真参数。")
        bpsk.protocol(goal)
        return "bpsk"
    if group_data.requested(plain):
        group_data.instruction(goal)
        return group_flow.KIND
    if group_reuse.requested(s, p, goal):
        return group_flow.KIND
    if "方案" in plain and (CHOICE.search(plain) or "找出" in plain):
        return "selection"
    if directional(goal):
        if _METRIC.search(plain) and (csv or existing(s, p, "calculation", goal)):
            return "calculation"
        require(not csv, "项目核对不接收未指定用途的表格。")
        return project_purpose.KIND
    if csv or _METRIC.search(plain):
        return "calculation"
    raise ValueError(UNSUPPORTED)


def applicable(goal, table):
    # Ambiguity must be decided before computing values. Do not pick a dataset because
    # another one had a zero divisor, unknown observation or out-of-range answer.
    label, _, columns = table_replay.sheet(table)
    items = table_replay.goals(goal, label, columns)
    table_plan.check_names(goal, label, columns, items)


def existing(s, p, kind, goal):
    if kind == "selection":
        return [
            Source(
                s.by_id("note", r["id"])["message"], {k: r[k] for k in ("id", "label", "hash", "role")}
            )
            for r in selection_plan.sources(s, p, goal)
        ]
    choices = []
    for r in source_revisions.candidates(s, p):
        try:
            applicable(goal, r["table"])
        except ValueError:
            continue
        choices.append(Source(r["table"], {k: r[k] for k in ("id", "label", "hash", "role")}))
    return choices


def table_input(s, p, kind, goal, csv, ref):
    if csv:
        require(ref is None, "临时数据不能替换已指定的项目资料。")
        choices = [Source(csv, None)]
    else:
        choices = existing(s, p, kind, goal)
        if ref is not None:
            choices = [row for row in choices if row.ref["hash"] == ref]
            require(len(choices) == 1, STALE)
    if len(choices) > 1:
        return None, dict(ready=False, message=MANY, choices=[row.ref for row in choices])
    require(
        choices,
        "项目内没有与目标匹配的有效"
        + (
            "方案表。请核对指标和单位，或在下一行粘贴方案、来源与数值列。"
            if kind == "selection"
            else "数据表。请核对列名、计算式和指标，或在下一行粘贴 CSV。"
        ),
    )
    source = choices[0]
    if kind == "selection":
        selection_data.certified(selection_data.prepare(goal, source.table))
    else:
        table_plan.prepare(goal, source.table)
    return source, None


def compile_route(s, p, stamp, cmd, chosen, maximum, *, inner=False):
    require(p["mode"] != "core" and stamp == cmd["stamp"], STALE)
    cap = integer(cmd["limit"], group_data.TRIAL_BUDGET, maximum)
    ref = cmd["source_ref"]
    require(ref is None or type(ref) is str and re.fullmatch("[0-9a-f]{64}", ref), STALE)
    goal, csv = inputs(cmd["goal"])
    try:
        kind = identify(s, p, goal, csv)
    except intent_memory.NeedsApproval as exc:
        notice = dict(ready=False, message=str(exc), **exc.fields)
        if not inner and directional(goal) and project_purpose.mode(goal) == "inspect":
            context, _, _ = project_purpose.summary(s, p)
            notice.update(kind=project_purpose.KIND, context=dict(context, directive="inspect"))
        return notice, None
    require(
        cap >= 5
        or (kind == group_flow.KIND and group_data.teamed(goal))
        or (kind == project_purpose.KIND and project_purpose.mode(goal) == "team_challenge"),
        "四次上限仅适用于团队设计测试的分组工具。请重新选择本次调用上限。",
    )
    if kind == project_purpose.KIND:
        require(not inner, project_purpose.MISSING)
        return project_purpose.plan(s, p, cmd, stamp, chosen, maximum, compile_route)
    allow_changes = (
        kind == "text"
        and chosen
        and section_planning.sections(goal)
        and (
            writer_transfer.possible(chosen[2]) or writer_transfer.host(section_planning.sections(goal))
        )
    )
    if "keep_writers" in cmd:
        require(allow_changes and cmd["keep_writers"] is True, STALE)
    if kind == group_flow.KIND:
        if group_reuse.instruction(goal):
            public, request = group_reuse.route(s, p, goal, csv, ref, stamp)
        else:
            public, request = group_flow.route(s, p, goal, csv, ref, stamp, chosen=chosen, cap=cap)
        if request:
            public["proof"] = digest(
                [VERSION, group_data.VERSION, cmd["goal"], ref, cap, request, public]
            )
        return public, request
    if kind == "brief":
        require(ref is None and not csv, STALE)
        material = brief_material.collect(s, p, goal)
        team = material["collaborative"]
        require(not team or chosen, "团队核对需要不同的本机成员和模型。仅做逐行对照可去掉「团队」。")
        limit = brief_material.BUDGET if team else 0
        request = dict(
            op="mission_start",
            key=p["key"],
            expected=p["id"],
            delivery="brief",
            goal=goal,
            material=material,
            stamp=stamp,
            limit=limit,
        )
        public = dict(
            brief_material.public(material), ready=True, kind="brief", limit=limit, source=None
        )
        public["proof"] = digest([VERSION, cmd["goal"], ref, cap, request, public])
        return public, request
    numbered = kind in ("calculation", "selection")
    source = None
    if numbered:
        source, notice = table_input(s, p, kind, goal, csv, ref)
        if notice:
            return notice, None
    else:
        require(not csv and ref is None, STALE)
        require(chosen, "文稿和实验需要两名不同的本机成员及模型，未切换到外部服务。")
    title = {
        "selection": "方案选型",
        "calculation": "表格核算",
        "text": "协作文稿",
        "bpsk": "BPSK 仿真实验",
    }[kind]
    message = {
        "selection": "核对各项限制、排序、并列和复测边界。",
        "calculation": "按原表逐行复算，交付报告和可复现的数据包。",
        "text": "本机团队负责拆解、分工、成稿、复核和必要的返工。",
        "bpsk": "本机团队设计、运行、复核实验并打包。将在隔离的 Docker 中执行生成的算法。",
    }[kind]
    if kind == "text" and (brief := section_planning.sections(goal)):
        message = (
            "按原目标编排"
            + str(len(brief["groups"]))
            + "组。"
            + ("依次撰写" if brief["serial"] else "分开撰写")
            + "，按栏目检查并独立复核，只返工受影响的部分。"
        )
    if kind == "text":
        _, restrictions = writing_scope.classify(action_intent.visible(goal))
        if restrictions:
            message += "只在本机起草。已保留限制「" + "、".join(restrictions) + "」。"
    request = dict(
        op="mission_start",
        key=p["key"],
        expected=p["id"],
        goal=goal,
        stamp=stamp,
        limit=0 if numbered else cap,
    )
    if kind != "text":
        request["delivery"] = kind
    if kind == "selection":
        request.update(
            table="" if source.ref else source.table,
            option_ref=source.ref["hash"] if source.ref else None,
            strategy="calculation",
        )
        if selection_ruling.split(goal)[0]:
            require(
                chosen and not any(m.get("provider") for m in chosen[:2]),
                "双人独立选型需要两名不同的本机成员及模型。未调用订阅。",
            )
            require(cap >= selection_plan.BUDGET, "双人独立选型需要最多 8 次本机调用，本次上限不足。")
            request.update(limit=selection_plan.BUDGET, strategy="witnessed")
            title = "双人独立选型"
            message = "两名本机成员先独立作答，再交叉核对分歧，必要时返工。复核针对末稿，另按原表核算。"
    if kind == "calculation":
        request.update(table=source.table, citation=source.ref)
    public = dict(
        ready=True,
        kind=kind,
        title=title,
        message=message,
        limit=request["limit"],
        origin=source.label if source else None,
        source=source.ref if source else None,
    )
    if kind == "selection" and request["strategy"] == "witnessed":
        study, view = selection_recall.choose(s, p, goal, source.table, chosen)
        if study:
            request["crosscheck"] = study
        if view:
            public["crosscheck"] = view
    if kind == "text" and (finding := failure_review.prior(s, p, goal, chosen)):
        public["history"] = finding
    if allow_changes:
        enabled = not cmd.get("keep_writers")
        hint, memory = writing_memory.choose(s, p, goal, chosen) if enabled else (None, None)
        request["writer_policy"] = dict(enabled=enabled, hint=hint)
        public["writers"] = dict(
            enabled=enabled,
            memory=memory,
            hint=hint,
            reviewer=chosen[1]["role"],
            alternate=writer_transfer.possible(chosen[2]),
            host=writer_transfer.host(brief),
        )
    public["proof"] = digest([VERSION, cmd["goal"], ref, cap, request, public])
    return public, request


def authorize(s, p, stamp, cmd, base, chosen, maximum):
    preview = cmd["op"] == "mission_route"
    require(
        set(cmd)
        == base
        | {"goal", "source_ref", "limit", "stamp"}
        | ({"keep_writers"} if "keep_writers" in cmd else set())
        | (set() if preview else {"delivery", "proof"}),
        INSTRUCTION,
    )
    public, payload = compile_route(s, p, stamp, cmd, chosen, maximum)
    if preview:
        return public
    if public.get("needs_approval"):
        raise ValueError(public["message"])
    require(
        cmd["op"] == "mission_start"
        and cmd["delivery"] == "auto"
        and payload is not None
        and cmd["proof"] == public["proof"],
        STALE,
    )
    return payload
