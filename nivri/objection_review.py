"""X3. Separate a disqualifying quote, the cue visible then, and a later owner decision."""

import re

from . import selection_data, selection_owner, selection_recall, selection_trace
from . import selection_panel as panel
from .store import integer, require

BAD = selection_trace.BAD
_CUE = re.compile(
    r"核对|核查|复核|检查|请查|请看|审查|审视|注意|留意|核实|重查|查验|反例|反证|反驳|质疑|找错|"
    r"超限|超标|超支|超预算|超额|超出|不合格|不通过|否决|退回|排除|拒绝|"
    r"check|verify|reject|challenge|overbudget|invalid",
    re.I,
)


_LABEL = re.compile(
    r"(?:(?:方案|设备|项目|报价|账单|记录|测量|清单|收据|发票|数据|材料|来源|样本|凭证|"
    r"原始|盲测|对照|新|旧|表|单|组|行|列|指标|选项|私表|文件|报告|"
    r"table|source|option|data|doc|quote|src|ref|[甲乙丙丁戊己庚辛壬癸一二三四五六七八九十0-9_.-]))*"
    r"[A-Za-z]?[0-9]*",
    re.I,
)
_METRICS = set(
    "工期 时间 时延 延迟 成本 价格 预算 费用 金额 报价 覆盖率 准确率 误差 质量 "
    "精度 性能 吞吐量 能耗 功耗 容量 频率 数量 评分 得分 速度 重量 距离".split()
)
_UNITS = set(selection_data.UNITS) | set("元 万元 美元 % 个 分 次 米 千米 克 千克 瓦 W kg m ms".split())


def initial_origin(task):
    fields = re.sub(r"[\s_.-]", "", task.material)
    if (
        _CUE.search(re.sub(r"[\s_.-]", "", task.goal))
        or _CUE.search(fields)
        or re.search(
            r"请|提示|复查|超|违规|不合规|越界|不符|改选|应选|别选|换成|收回|警告|警示|不达标|"
            r"avoid|choose|prefer|exceed|overlimit|disqualif|switch",
            fields,
            re.I,
        )
    ):
        return "invited"
    labels = set(task.options) | {fact["source"] for fact in task.facts.values()}
    labels.update(set(task.names) - _METRICS)
    if not all(_LABEL.fullmatch(label) for label in labels) or not set(task.units.values()) <= _UNITS:
        return "unknown"
    return "initial"


def _origin(trace, row):
    team = trace.artifact["team"]
    request = trace.requests[trace.replies[row["id"]]["request"]]
    stage = request["stage"]
    # The replay checked the hash of each complete prompt, including the task,
    # table, schema, cited values, and any cue on this specific seat's route.
    if stage == panel.INITIAL:
        origin = initial_origin(trace.task)
        return origin, request["id"] if origin == "invited" else None
    if team.get("crosscheck", {}).get("given"):
        hint = next(
            r for r in trace.requests.values() if r["role"] == row["role"] and r["stage"] == panel.QUERY
        )
        return "tool", hint["id"]
    if (
        stage == panel.REWORK
        or row.get("assisted")
        or row.get("amendment")
        or (stage == panel.REVIEW and team.get("trial", {}).get("given"))
    ):
        return "tool", request["id"]
    if stage in (panel.ANSWER, panel.REVIEW):
        return "invited", request["id"]
    return "unknown", None


def _claim(trace, cell, value):
    fact = trace.task.facts.get(cell)
    preferred = trace.task.preference
    if not fact or not preferred:
        return dict(valid=None, cell=cell)
    excluded = trace.artifact["computed"]["why"].get(preferred, [])
    return dict(
        valid=cell in excluded and fact["raw"] == value,
        cell=cell,
        quoted=value,
        raw=fact["raw"],
        field=fact["name"],
        option=fact["option"],
        unit=fact["unit"],
        source=fact["source"],
    )


def _impact(trace, first, item):
    # Never convert agreement, a later rewrite or an unlinked adoption into causation.
    if not first or item["valid"] is not True:
        return None
    parts = [p.strip() for p in first["reason"].split("|")]
    explanation = parts[-1]
    if len(re.findall(r"[\u4e00-\u9fffa-zA-Z]", explanation)) < 4 or re.search(
        "不确定|未知|待补|无法判断|未改变|未改选|并非|无关|待核", explanation
    ):
        return None
    if len(parts) == 2 and parts[0] == "另因拒绝" and first["choice"] == "不采纳":
        return False
    if (
        first["choice"] == "采纳"
        and trace.artifact["team"]["approved"]
        and item["pick"] == trace.artifact["computed"]["decision"]
        and parts[:-1] == ["据反证改选", f"#{item['receipt']}"]
        and explanation in {f"硬性{item['field']}不合格", f"{item['field']}违反硬性限制"}
    ):
        return True
    return None


def _records(trace, decisions):
    team = trace.artifact["team"]
    rows = [*team["first"], *team["responses"], team["revision"], team["review"]]
    first = decisions[0] if decisions else None
    initial = {row["role"]: row["id"] for row in team["first"]}
    seats = {seat["role"]: seat for seat in trace.run["local_seats"]}
    questions = {q["id"]: q["answer"].get("cell") for q in team["questions"]}
    peer_cues = {}
    for q in team["questions"]:
        other = next(r["answer"] for r in team["first"] if r["id"] == q["about"])
        # During QUERY the participant already sees the peer's pick and quotation.
        if (
            other.get("pick")
            and other["pick"] != trace.task.preference
            and other.get("cell") in trace.artifact["computed"]["why"].get(trace.task.preference, [])
        ):
            peer_cues[q["role"]] = trace.replies[q["id"]]["request"]
    cues = {}
    items = []
    for row in rows:
        if not row:
            continue
        reply = trace.replies[row["id"]]
        prompt = trace.requests[reply["request"]]
        answer = row["answer"]
        claim = _claim(trace, answer.get("cell"), answer.get("value"))
        if answer.get("pick") == trace.task.preference:
            claim["valid"] = False if trace.task.preference else None
        contradictory = bool(
            row.get("challenge")
            and answer.get("cell")
            and questions[row["challenge"]] == answer["cell"]
            and answer.get("askedValue") != answer.get("value")
        )
        if contradictory:
            claim["valid"] = False
        origin, hint = _origin(trace, row)
        if row["stage"] != panel.INITIAL and row["role"] in peer_cues:
            cues.setdefault(row["role"], peer_cues[row["role"]])
        if hint:
            cues.setdefault(row["role"], hint)
        item = dict(
            **claim,
            receipt=row["id"],
            role=row["role"],
            member_version=seats[row["role"]]["member"],
            model_revision=seats[row["role"]]["revision"],
            stage=row["stage"],
            at=reply["at"],
            origin=origin,
            first_hint=cues.get(row["role"]),
            stage_hint=hint,
            decision=first["id"] if first else None,
            first=initial[row["role"]],
            request=prompt["id"],
            request_hash=prompt["request_hash"],
            invitation=row.get("challenge"),
            pick=answer.get("pick"),
            recommendation_supported=row["grounded"] and not contradictory,
            contradictory=contradictory,
            addressed=row.get("addressed"),
        )
        item["decision_change"] = _impact(trace, first, item)
        items.append(item)
    # A correction made by the owner on reopening is a different event.
    # It can never be credited to a member or explain an earlier decision.
    for action in decisions[1:]:
        parts = [p.strip() for p in action["reason"].split("|")]
        if action["choice"] == "重开" and len(parts) == 4 and parts[0] == "决定后更正" and parts[3]:
            items.append(
                dict(
                    **_claim(trace, parts[1], parts[2]),
                    receipt=action["id"],
                    role=None,
                    member_version=None,
                    model_revision=None,
                    contradictory=False,
                    addressed=None,
                    at=action["at"],
                    stage="本人重开",
                    origin="after_decision",
                    first_hint=None,
                    stage_hint=None,
                    decision=first["id"],
                    first=None,
                    request=None,
                    request_hash=None,
                    invitation=None,
                    pick=None,
                    recommendation_supported=None,
                    decision_change=None,
                )
            )
    return items


def report(s, request):
    require(
        set(request) == {"op", "run", "seal"} and type(request["seal"]) is str and request["seal"], BAD
    )
    run_id = integer(request["run"], 1)
    try:
        trace = selection_trace.read(s, run_id, request["seal"])
        decisions = selection_owner.log(s, trace.run, trace.artifact["seal"])
        for index, action in enumerate(decisions):
            allowed = selection_owner.CHOICES[3:] if index % 2 else selection_owner.CHOICES[:3]
            require(action["id"] > trace.end["id"] and action["choice"] in allowed, BAD)
        items = _records(trace, decisions)
    except selection_recall.ERRORS + (StopIteration,):
        return dict(state="unknown", reason=BAD, items=[], early=[], decisions=[], field_evidence=False)
    return dict(
        state="verified",
        run=run_id,
        project_version=trace.run["project_id"],
        version=trace.run["flow"],
        material=trace.run["pairing"]["material"],
        goal=trace.task.goal,
        instruction=panel.INTRO,
        preference=trace.task.preference,
        items=items,
        decisions=decisions,
        field_evidence=False,
        early=[row["receipt"] for row in items if row["valid"] and row["origin"] == "initial"],
    )
