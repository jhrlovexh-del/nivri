"""Read-only, per-seat explanations from verified blind and assisted selection replies."""

from . import selection_constraints as constraints
from . import selection_memory as memory


def _result(row):
    if not row["answer"]:
        return "回件无效，无法判断"
    if row["grounded"]:
        return "建议和依据通过"
    if not row["accurate"]:
        return "引用值与原件不符"
    return "建议相符但依据不足" if row["position"] else "建议未通过"


def _blind(task, truth, row, relation):
    """A shared operator need not stand for the same quantity in different tasks."""
    pick = row["answer"].get("pick")
    if pick in truth["why"]:
        sheet = constraints.check(task, truth, row)
        failed = [w for w in sheet["violations"] if w["option"] == pick]
        matching = [w for w in failed if w["required"] == relation]
        witness = (matching or failed)[0]
        label = "再次违反相同符号的限制，是否同因需核对字段和单位" if matching else "违反其他条件"
        return (
            f"选择{pick}，{label}。{witness['cell']} {witness['field']}为{witness['observed']}，"
            f"要求 {witness['required']} {witness['bound']}"
        )
    if pick == "均不满足" and truth["shortlist"]:
        return "误排了全部可行方案"
    if pick and not row["position"] and truth["issues"]:
        return "存在可能改变决定的缺件或冲突，仍给出了判断"
    return _result(row)


def _after(row):
    note = _result(row)
    if row["answer"] and not row["addressed"]:
        note += "，但未准确回答追问"
    return f"#{row['id']} {note}"


def lines(run, task, artifact, assisted):
    team = artifact["team"]
    check = team.get("crosscheck")
    if not check:
        return None
    notes = memory.lines(check)
    replies = {r["role"]: r for r in team["responses"]}
    origins = dict(zip((run["lead"], run["reviewer"]), check["learned_from"], strict=True))
    for row in team["first"]:
        role = row["role"]
        job = "主笔" if role == run["lead"] else "复核人"
        items = [f"{job}（席位 {role}）· 旧首答 #{origins[role]}"]
        if role in assisted:
            items.append("上次提示后 " + _after(assisted[role]))
        items.append(
            f"本次首答 #{row['id']} " + _blind(task, artifact["computed"], row, check["relation"])
        )
        if role in replies:
            items.append(("提示后 " if check["given"] else "交叉后 ") + _after(replies[role]))
        notes.append("。".join(items) + "。")
    draft = team["revision"] or replies.get(run["lead"]) or team["first"][0]
    review = team["review"]
    if review and review["answer"].get("verdict") == "退回" and draft["grounded"]:
        message = (
            "仍有追问未解决，不能认定误退"
            if team["unanswered"]
            else "建议与依据通过却被退回，请核对是否误退"
        )
        notes.append(f"末稿 #{draft['id']} · 复核 #{review['id']}。{message}。")
    notes.append(
        f"按条件符号「{check['relation']}」比较，指标和限值可能不同。交叉答复和返工另计，不能当作独立掌握。"
    )
    return notes
