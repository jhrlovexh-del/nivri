"""Explicit, unranked feasibility checks. A tool result is never a participant's reply."""

from . import mission_flow
from . import selection_data as data
from .store import digest, require

VERSION = "selection-constraints/1"
BAD = "筛查记录和原始证据不一致。"
NOTICE = "程序给出超限算式和原表中的可选依据。返工与复核有程序辅助，首答单独保留。"
AFTER = "事后按原表复查，未向当时的成员提供这份筛查，不改变原裁决。"


def _fails(value, op, bound):
    # All three are on the same exact scale. Strict inequalities reject equality.
    relation = "<" if value < bound else ">" if value > bound else "="
    return relation if relation not in op else None


def check(task, truth, candidate):
    pick = candidate["answer"].get("pick")
    if pick not in truth["why"]:
        return None
    rejected, missing, viable, witnesses = {}, {}, [], []
    for option in task.options:
        absent = []
        for field in dict.fromkeys([*task.limits, task.rank]):
            cells = [
                (key, fact)
                for key, fact in task.facts.items()
                if fact["option"] == option and fact["name"] == field and fact["raw"] != "?"
            ]
            values = {data.numeric(fact["raw"], fact["unit"]) for _, fact in cells}
            if len(values) != 1:
                absent.append(field)
                continue
            if field not in task.limits:
                continue
            op, bound, original = task.limits[field]
            relation = _fails(values.pop(), op, bound)
            if not relation:
                continue
            key, fact = cells[0]
            rejected.setdefault(option, []).append(key)
            witnesses.append(
                dict(
                    option=option,
                    cell=key,
                    field=field,
                    source=fact["source"],
                    observed=fact["raw"] + fact["unit"],
                    relation=relation,
                    required=op,
                    bound=original,
                )
            )
        if option in rejected:
            continue
        if absent:
            missing[option] = absent
        else:
            viable.append(option)
    require(
        rejected == truth["why"]
        and missing == truth["uncertain"]
        and set(viable) == set(truth["shortlist"] + truth["reserve"]),
        BAD,
    )
    # Do not serialize any ordering from the ranking pass.
    result = dict(
        version=VERSION,
        proposal=candidate["id"],
        pick=pick,
        violations=witnesses,
        options=viable,
        rejected=list(rejected),
        uncertain=missing,
        material=digest([task.goal, task.material]),
    )
    return dict(result, proof=digest(result))


def lines(sheet):
    rows = []
    for w in sheet["violations"]:
        rows.append(
            f"{w['option']} · {w['cell']} {w['source']} · {w['field']} "
            f"{w['observed']} {w['relation']} {w['bound']}，要求 {w['required']} {w['bound']}，排除。"
        )
    rows.append("条件已满足，按原表列出，未排序。" + ("、".join(sheet["options"]) or "暂无"))
    for option, fields in sheet["uncertain"].items():
        rows.append(f"{option} 的{'、'.join(fields)}缺失或冲突，需补证。")
    return rows


def _choices(task, sheet, gaps=None):
    """Every eligible row, tie, abstention and challenge. No unique option is injected."""
    normal = []
    other = []
    limited = []
    for key, fact in task.facts.items():
        name = fact["option"]
        item = f"{key}={fact['raw']}"
        if fact["name"] == task.rank and name in sheet["options"]:
            normal.append(f"{name}｜{item}")
            other.append("并列｜" + item)
        if key in gaps if gaps is not None else fact["name"] in sheet["uncertain"].get(name, []):
            other.append("待补证｜" + item)
    for row in sheet["violations"]:
        key = row["cell"]
        item = f"{key}={task.facts[key]['raw']}"
        limited.append(f"{row['option']}｜{item}")
    anchor = limited[0].split("｜", 1)[1]
    other.append("均不满足｜" + anchor)
    if gaps is None:
        other.append("待补证｜" + anchor)
    return normal + other, limited


def prepare(task, sheet, *, reviewing, other, gaps=None):
    normal, excluded = _choices(task, sheet, gaps)
    requirement = f"从合格项中比较{task.rank}，取" + ("最高" if task.direction == 1 else "最低") + "。"
    if reviewing:
        name = "ruling"
        primary = other["answer"].get("pick")
        approvals = ["通过｜" + v for v in normal if v.split("｜", 1)[0] == primary]
        choices = approvals + [act + "｜" + v for act in ("退回", "暂缓") for v in normal + excluded]
        instruction = (
            f"独立检查末稿 #{other['id']} 的方案和引用。结论及依据都对才通过，"
            "有错误就退回，未能确认就暂缓。ruling 填裁决｜你选择的方案｜格号=原值。"
        )
    else:
        name = "proposal"
        choices = normal + ["异议｜" + v for v in excluded]
        instruction = (
            "修订未通过的原建议。proposal 填方案｜格号=原值。"
            "若质疑证据可保留异议，明确写异议｜原方案｜格号=原值。"
        )
    prompt = instruction + requirement + "缺件可能改变结果时选待补证。只输出 JSON。"
    if gaps is not None and not gaps:
        prompt = instruction + requirement + "原表未发现相关缺值或冲突。只输出 JSON。"
    form = mission_flow._object(**{name: dict(type="string", enum=choices)})
    facts = "\n本机约束核对\n" + "\n".join(lines(sheet)) + "\n可比原件 " + " ".join(normal)
    return prompt, facts, form


def normalize(answer):
    if not answer:
        return {}
    raw = answer.get("proposal") or answer["ruling"]
    parts = raw.split("｜")
    cell, value = parts[-1].split("=", 1)
    result = dict(pick=parts[-2], cell=cell, value=value)
    if "ruling" in answer:
        result["verdict"] = parts[0]
    elif parts[0] == "异议" and len(parts) == 3:
        result["dissent"] = True
    return result


def view(task, artifact):
    team = artifact["team"]
    if team.get("constraints"):
        return dict(
            applied=True,
            label=NOTICE,
            rows=lines(team["constraints"]),
            proposal=team["constraints"]["proposal"],
            pick=team["constraints"]["pick"],
        )
    if not team["revision"]:
        return None
    proposal = (team["responses"] or team["first"])[0]
    historical = check(task, artifact["computed"], proposal)
    if not historical:
        return None
    return dict(
        applied=False,
        label=AFTER,
        rows=lines(historical),
        proposal=historical["proposal"],
        pick=historical["pick"],
    )
