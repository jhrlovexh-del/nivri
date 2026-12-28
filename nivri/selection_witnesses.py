"""A separate, attributable table lookup. Only the respondent can correct a reply."""

from . import selection_data as data
from .store import digest, require

VERSION = "selection-witnesses/1"
BAD = "所问原件与交叉答复不一致。"
DECLINE = "保留异议"
NOTICE = "查表由程序完成。成员原答保留，事后更正不计为独答正确。"
AFTER = "以下为事后核对。当时没有提供更正机会，原答与裁决不变。"


def gaps(task):
    """Return the actual ambiguity in the input, with no ranking or answer key."""
    result = {}
    for name in task.options:
        for axis in dict.fromkeys([*task.limits, task.rank]):
            facts = data.by_cell(task, name, axis)
            known = {row["value"] for row in facts.values() if row["value"] is not None}
            if len(known) == 1:
                continue
            reason = "多份原值冲突" if known else "没有提供原值"
            refs = "、".join(f"{k} {f['source']}={f['raw']}" for k, f in facts.items())
            for key, fact in facts.items():
                if not known or fact["value"] is not None:
                    result[key] = f"{name}的{axis}（{fact['unit']}）{reason}，{refs}"
    return result


def lookup(task, question, reply):
    """Record a mismatch without guessing which row the respondent actually read."""
    key = question["answer"].get("cell")
    require(
        key in task.facts
        and reply["challenge"] == question["id"]
        and reply["role"] == question["target"]
        and reply["role"] != question["role"]
        and reply["id"] > question["id"],
        BAD,
    )
    fact = task.facts[key]
    raw = reply["answer"].get("askedValue")
    if raw == fact["raw"]:
        return None
    matches = [k for k, v in task.facts.items() if v["name"] == fact["name"] and v["raw"] == raw]
    result = dict(
        asked=question["id"],
        response=reply["id"],
        role=reply["role"],
        cell=key,
        material=digest([task.goal, task.material]),
        source=fact["source"],
        option=fact["option"],
        field=fact["name"],
        unit=fact["unit"],
        original=fact["raw"],
        given=raw,
        matches=matches,
        can_correct=raw is not None,
    )
    return dict(result, proof=digest(result))


def compare(task, questions, responses):
    by_question = {row["challenge"]: row for row in responses}
    return [
        found
        for q in questions
        if q["id"] in by_question and (found := lookup(task, q, by_question[q["id"]]))
    ]


def describe(row):
    given = row["given"] if row["given"] is not None else "未取得合规答复"
    matched = "，与同列" + "、".join(row["matches"]) + "相同" if row["matches"] else ""
    return (
        f"追问 #{row['asked']} 指定 {row['cell']}，{row['option']} · {row['source']} · "
        f"{row['field']}（{row['unit']}），原值 {row['original']}。"
        f"答复 #{row['response']} 填写 {given}{matched}。"
    )


def prepare(task, check, prompt, facts, form):
    """Offer every row in the column and dissent, not a preselected correction."""
    choices = [
        f"{key}={value['raw']}" for key, value in task.facts.items() if value["name"] == check["field"]
    ]
    choices.append(DECLINE)
    form["properties"]["correction"] = dict(type="string", enum=choices)
    form["required"].append("correction")
    prompt += "另核对自己先前的答复。correction 只填写被问格号=原值，若不同意可选保留异议。"
    facts += "\n程序查表 " + describe(check) + "\n更正备选 " + " ".join(choices)
    return prompt, facts, form


def amend(check, role, value):
    require(check["role"] == role and check["can_correct"], BAD)
    return dict(
        asked=check["asked"],
        response=check["response"],
        proof=check["proof"],
        value=value,
        corrected=value == f"{check['cell']}={check['original']}",
    )


def summarize(checks, revision, review):
    rows = []
    for check in checks:
        reply = next((r for r in (revision, review) if r and r["role"] == check["role"]), None)
        update = reply and reply.get("amendment")
        if update:
            require(update == amend(check, reply["role"], update["value"]), BAD)
        rows.append(
            dict(
                **check,
                amendment=reply["id"] if update else None,
                correction=update["value"] if update else None,
                corrected=bool(update and update["corrected"]),
            )
        )
    return rows


def lines(rows, *, historical=False):
    out = []
    for row in rows:
        line = describe(row)
        if not historical:
            if row.get("amendment"):
                line += f"同一成员在 #{row['amendment']} 选择 {row['correction'] or '无有效内容'}。"
            line += "在程序提示下已更正。" if row["corrected"] else "仍未解决。"
        out.append(line)
    return out


def view(task, run, team):
    if "witnesses" in team:
        return dict(label=NOTICE, rows=lines(team["witnesses"]), receipt=team["lookup"])
    if "witness" not in run and team.get("responses"):
        problems = compare(task, team["questions"], team["responses"])
        if problems:
            return dict(label=AFTER, rows=lines(problems, historical=True), receipt=None)
    return None
