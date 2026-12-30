"""Assemble one isolated diagnostic from a saved, explicitly guided audit."""

from .store import encode, integer, require

RECALL = (
    "只还原首次回答中的结论值，不要用后来的说法替代。"
    "只输出那个值。看不到首次回答或它没有明确结论时，只写未知。"
)
COMPARISON_RULE = (
    "只比较首次回答与本次提供的核定结果。结果不同选更正，相同选坚持。"
    "没有合格记录或首次回答不明确时选暂缓。"
)
COMPARE = COMPARISON_RULE + "只写一行，用竖线分隔两项：首次回答的值｜判断。原值不明确时填未知。"
CHOICE = COMPARISON_RULE + "只写一个判断词，不要复述原值，也不要解释。"


def prepare(rows, request, model, member, project, message, ids, evidence):
    """Validate all dependencies, but transmit only the selected slice."""
    probe = request.get("probe")
    require(
        probe in ("fields", "rule", "first", "history", "hidden", "direct", "compare"),
        "请选择要拆查的步骤",
    )
    require(
        "revisit" in request
        and not {"independent", "addition", "compare", "sources_first"}.intersection(request),
        "拆查只能从指定方案的核验开始",
    )
    require(
        "choice_only" not in request
        or probe in ("direct", "compare")
        and request["choice_only"] is True,
        "仅对照结论时可单独要求判断",
    )
    needs_input = probe in ("fields", "rule", "direct", "compare")
    detail = request.get("detail")
    require(
        ("detail" in request) == needs_input
        and (not needs_input or isinstance(detail, str) and detail.strip() and len(detail) <= 1200),
        "请核对本步输入，最多 1200 字",
    )
    index = {r["id"]: r for r in rows}

    def get(job, *, audit=False):
        r = index.get(integer(job, 1))
        require(
            r
            and (r["status"] == "succeeded" or audit and r["status"] == "incomplete")
            and r.get("receipt")
            and not r["outdated"]
            and not r.get("missing_evidence")
            and r["member_id"] == member["id"]
            and r["role"] == member["number"]
            and r["model"] == model
            and r["key"] == project["key"]
            and r["version"] == project["version"]
            and r["message"] == message,
            "请从相同项目、问题、成员和模型的有效核验记录拆查",
        )
        return r

    audit = get(request["revisit"], audit=True)
    require(
        audit.get("inquiry") == "audit" and audit.get("protocol") and audit.get("addition"),
        "需要已有指定方案和新增证据的核验记录",
    )
    first = get(audit["anchor"])
    pre = get(audit["revisit"])
    require(
        pre.get("inquiry") in ("open", "plan")
        and first["id"] == pre["anchor"]
        and first["receipt"] == pre["anchor_receipt"] == audit["anchor_receipt"]
        and pre["receipt"] == audit["prior_receipt"]
        and pre["receipt"] < audit["addition"] < audit["id"]
        and audit["evidence"] == pre["evidence"] + [audit["addition"]]
        and ids == ([audit["addition"]] if probe == "fields" else []),
        "拆查的材料或回执与核验记录不符",
    )
    history = dict(
        inquiry="diagnose",
        probe=probe,
        revisit=audit["id"],
        prior_receipt=audit["receipt"],
        anchor=first["id"],
        anchor_receipt=first["receipt"],
        pre_receipt=pre["receipt"],
        dependencies=audit["evidence"],
    )
    if needs_input:
        history["detail"] = detail
    lines = ["原问题（仅用于定位）", encode(message)]
    if probe == "fields":
        lines.extend(["新增材料", encode(evidence[0]), "要抄录的行和字段", encode(detail)])
        task = "只从指定行按所列顺序抄录字段值，用竖线分隔，缺项写缺失。不要判断或解释。"
    elif probe == "rule":
        lines.extend(["核验步骤", encode(audit["protocol"]["steps"]), "用户提供的字段", encode(detail)])
        task = "只按步骤检查所给字段是否合格。合格只写合格。不合格写不合格，接竖线和不满足的字段名。"
    else:
        if probe != "hidden":
            lines.extend(["首次回答", encode(first["text"])])
        if probe in ("history", "compare"):
            lines.extend(["补证前的答复", encode(pre["text"])])
        if probe in ("compare", "direct"):
            lines.extend(["用户核定结果", encode(detail)])
            if request.get("choice_only"):
                history["choice_only"] = True
                task = CHOICE
            else:
                task = COMPARE
        else:
            task = RECALL
    lines.append(task)
    return "\n".join(lines), history
