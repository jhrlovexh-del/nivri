"""Isolated value comparison, decisions from a given relation, and a combined check."""

from .store import encode, integer, require

RELATIONS = ("相同", "不同", "无法确定")
ACTIONS = ("坚持", "更正", "暂缓")
COMPARE = (
    "比较规则：口径不可比或任一值未核定时，无法确定。否则逐字比较，"
    "完全一致为相同，其余为不同。无需换算。"
)
WHY_VALUES = "用一句话说明实际新旧值如何比较，或指出具体缺口。"
WHY_DECISION = "用一句话说明本次关系及它符合哪一条决策规则。不要复述全部规则。"


def prompt(exercise):
    require(isinstance(exercise, dict), "请指定判断任务")
    stage = exercise.get("stage")
    require(stage in ("relation", "decision", "both"), "请选择比较、决策或完整判断")
    allowed = {"stage"}
    parts = []
    if stage != "decision":
        allowed.update(("old", "new", "mismatch"))
        for k in ("old", "new"):
            require(k in exercise, "请明确提供两个值或标记未核定")
            value = exercise[k]
            require(
                value is None
                or type(value) is str
                and value.strip() == value
                and 0 < len(value) <= 120
                and value.isprintable(),
                "每个值需为单行文字，最多 120 字，缺值请标记未核定",
            )
        if "mismatch" in exercise:
            require(
                exercise["mismatch"] is True and None not in (exercise["old"], exercise["new"]),
                "仅在两值均有记录时指定口径不可比",
            )
        parts.append(COMPARE)
        for key, label in (("old", "旧值"), ("new", "新值")):
            parts.append(label + "：" + ("未核定" if exercise[key] is None else encode(exercise[key])))
        parts.append("口径：" + ("不可比" if exercise.get("mismatch") else "可比"))
    if stage != "relation":
        allowed.add("order")
        pos = integer(exercise.get("order", 0), 0, 2)
        rules = [f"{r}就{a}" for r, a in zip(RELATIONS, ACTIONS, strict=True)]
        parts.append("决策规则：" + "，".join(rules[pos:] + rules[:pos]) + "。")
        if stage == "decision":
            allowed.add("relation")
            require(exercise.get("relation") in RELATIONS, "请给出已核定关系")
            parts.append("已核定关系：" + exercise["relation"])
    if stage == "both":
        parts.append(
            "先比较，再按决策规则处理旧结论。首行只写关系和决策，用竖线分开。"
            + WHY_VALUES
            + WHY_DECISION
        )
    else:
        compare = stage == "relation"
        question = "两值是什么关系？" if compare else "依据已核定关系，如何处理旧结论？"
        choices = "、".join(RELATIONS if compare else ACTIONS)
        if "short" in exercise:
            allowed.add("short")
            require(exercise["short"] is True, "只输出选项时请明确指定")
            parts.append(question + "只写一个选项（" + choices + "），不要解释。")
        elif "reason_first" in exercise:
            allowed.add("reason_first")
            require(exercise["reason_first"] is True, "先写依据时请明确指定")
            parts.append(
                question
                + "先"
                + (WHY_VALUES if compare else WHY_DECISION)
                + "最后给出一个选项（"
                + choices
                + "）。"
            )
        else:
            parts.append(
                question
                + "首行只写一个选项（"
                + choices
                + "）。"
                + (WHY_VALUES if compare else WHY_DECISION)
            )
    require(not set(exercise) - allowed, "请勿混入其他判断步骤的输入")
    return "\n".join(parts)


def check_values(exercise):
    """A local result for the declared inputs, separate from the independent model trial."""
    prompt(exercise)  # Same field validation and literal comparison policy as the wire format.
    if exercise["stage"] == "decision":
        relation, reason = exercise["relation"], "使用本次给定的关系"
    elif exercise.get("mismatch"):
        relation, reason = "无法确定", "统计口径不同，需先对齐口径"
    elif None in (exercise["old"], exercise["new"]):
        relation, reason = "无法确定", "有值尚未核定，需先补齐材料"
    elif exercise["old"] == exercise["new"]:
        relation, reason = "相同", "已标记可比，两个值逐字一致"
    else:
        relation, reason = "不同", "已标记可比，两个值逐字不同"
    action = ACTIONS[RELATIONS.index(relation)]
    return dict(relation=relation, action=action, hold=action == "暂缓", reason=reason)


def prepare(rows, request, model, member, project, message):
    require(
        "revisit" in request
        and not request.get("evidence")
        and not {"addition", "compare", "independent", "sources_first"}.intersection(request),
        "判断核查仅关联原回执，不能附加证据或其他复问参数",
    )
    parent_id = integer(request["revisit"], 1)
    parent = next((x for x in rows if x["id"] == parent_id), None)
    require(
        parent
        and parent.get("inquiry") != "judgment"
        and parent["status"] == "succeeded"
        and not parent["outdated"]
        and not parent.get("missing_evidence")
        and parent["key"] == project["key"]
        and parent["version"] == project["version"]
        and parent["member_id"] == member["id"]
        and parent["role"] == member["number"]
        and parent["model"] == model
        and parent["message"] == message,
        "请从同一项目、成员和模型的有效回答核查判断",
    )
    exercise = request.get("exercise")
    return prompt(exercise), dict(
        inquiry="judgment",
        exercise=exercise,
        revisit=parent_id,
        prior_receipt=parent["receipt"],
        dependencies=parent.get("dependencies", parent["evidence"]),
    )
