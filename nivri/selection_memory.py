"""Collective hard-limit errors. Never prompt the two initial independent opinions."""

from . import selection_constraints as constraints
from .store import digest, require

LEGACY = "selection-memory/1"
VERSION = "selection-memory/2"
STALE = "选型经验、成员、旧证据或本次方案已变化，请重新预览。"
REMIND = "remind"
WITHDRAW = "withdraw"
CONTRAST = "contrast"


def sample(task):
    """Ignore relabelled columns, row order, decimal spelling and unit conversions."""
    rows = {}
    for cell, f in task.facts.items():
        rows.setdefault(cell.split("C")[0], []).append(str(f["value"]))
    return digest(sorted(sorted(row) for row in rows.values()))


def shared(task, truth, first, relation=None):
    if len(first) != 2 or not all(row["answer"] for row in first):
        return None
    name = first[0]["answer"]["pick"]
    if name != first[1]["answer"]["pick"] or name not in truth["why"]:
        return None
    sheet = constraints.check(task, truth, first[0])
    return next(
        (
            item
            for item in sheet["violations"]
            if item["option"] == name and (relation is None or item["required"] == relation)
        ),
        None,
    )


def freeze(study):
    return dict(
        version=study["version"],
        phase=study["phase"],
        source=study["origin"],
        relation=study["relation"],
        method="pre_review_challenge"
        if study["phase"] == CONTRAST
        else "same_ineligible_after_blind_reveal",
        basis=digest(study),
    )


def validate_plan(run, task):
    m = run["crosscheck"]
    require(
        "witness" in run
        and m["version"] in (LEGACY, VERSION)
        and m["phase"] in (REMIND, WITHDRAW, CONTRAST)
        and ("policy" in m) == (m["phase"] == CONTRAST)
        and type(m["origin"]) is int
        and 0 < m["origin"] < run["id"]
        and m["scope"] == digest([run["project_id"], run["lead"], run["reviewer"], run["local_seats"]])
        and m["new"] == sample(task)
        and m["new"] not in m["seen"]
        and m["relation"] in {item[0] for item in task.limits.values()},
        STALE,
    )


def assess(study, task, truth, first):
    row = shared(task, truth, first, study["relation"])
    given = bool(row and study["phase"] == REMIND)
    count = sum(r["grounded"] for r in first)
    graded = all(r["answer"] for r in first)
    check = dict(
        phase=study["phase"],
        origin=study["origin"],
        relation=study["relation"],
        learned_from=study["responses"],
        before=[r["id"] for r in first],
        before_supported=count,
        complete=graded,
        repeat=bool(row),
        given=given,
    )
    if row:
        check["evidence"] = row
    return check


def exhibit(check):
    require(check["given"], STALE)
    w = check["evidence"]
    return (
        f"程序核对本次原件：{w['cell']} {w['option']} · {w['source']} · {w['field']} "
        f"{w['observed']} {w['relation']} {w['bound']}，要求 {w['required']} {w['bound']}。"
    )


def clue(check):
    return exhibit(check) + "请核对这条反例能否推翻建议。保留独立意见。"


def follow(check, responses, approved):
    return dict(
        **check,
        after=[r["id"] for r in responses],
        after_supported=sum(r["grounded"] for r in responses) if len(responses) == 2 else None,
        final=approved,
    )


def lines(check, *, legacy=False):
    rows = [
        f"依据任务 #{check['origin']}，两份首答均在出示反例前封存。"
        f"本次首答中有 {check['before_supported']} 人的建议及依据均通过原表核对。"
    ]
    if not check["complete"]:
        rows.append("存在无效首答，不能据此判断是否复发。")
    elif legacy:
        # The original report text is part of the signed delivery. Only replay uses v1 wording.
        rows.append(
            "两人再次选中同一项，且违反同类硬条件。"
            if check["repeat"]
            else "未出现两人共同选中违反同类硬条件的方案。其他错误另计。"
        )
    elif check["repeat"]:
        rows.append(
            f"两人的首答选中了同一方案。本次违反的限制与原题的比较符号都是「{check['relation']}」。"
            "字段和单位可能不同，不能据此认定同因。"
        )
    else:
        rows.append(f"两人的首答没有共同选中违反「{check['relation']}」限制的同一方案。其他错误另计。")
    if check["given"]:
        rows.append(exhibit(check) + "这项提示只在交叉核对时给出。")
    elif check["phase"] == WITHDRAW:
        rows.append("本轮撤去上次交叉核对时的专门提示。后续常规返工不算独立答题。")
    elif check["phase"] == CONTRAST:
        rows.append("交叉核对时未提示。末稿提交后，另查复核前的原件对照。")
    else:
        rows.append("本轮未触发专门提示。")
    if check["after_supported"] is not None:
        rows.append(
            f"交叉答复后有 {check['after_supported']} 人的建议及依据通过。不能据此认定长期进步。"
        )
    return rows
