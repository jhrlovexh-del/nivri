"""Public, inline, numeric examples only. The account remains in the local roster."""

from . import group_data as data
from . import group_discovery as discovery
from . import group_lab as lab
from . import group_runtime
from .store import digest, require

BAD = "公开样例仅支持一项目标、两名不同的 GPT 成员和最多四次调用。请单独核对范围。"
GOAL = "请给一句找规律并做成工具的目标，另贴可公开的样例。项目记录只能留在本机。"
ACCOUNT = "请指定同一个人订阅的两个不同 GPT 模型，分别承担开发和复核。"
COLLISION = "测试或开发组与留出、待算组重合，已停止发送。"


def project(sheet):
    """Do not carry names, line numbers, hidden rows or links to a source record."""
    columns = [
        "分组",
        *(f"数值{i + 1}" for i in range(len(sheet.fields))),
        "目标%" if sheet.percent else "目标",
    ]
    cases = tuple(data.Case(f"G{i}", c.rows, c.value, ()) for i, c in enumerate(sheet.development, 1))
    return data.Sheet(tuple(columns), cases, (), ())


def description(visible, sheet):
    return dict(
        columns=list(visible.header),
        development=[
            dict(group=c.name, rows=[list(map(str, r)) for r in c.rows], target=str(c.value))
            for c in visible.development
        ],
        reserved=len(sheet.reserved),
        pending=len(sheet.pending),
    )


def independent(sheet, examples):
    sealed = {c.fingerprint() for c in (*sheet.reserved, *sheet.pending)}
    require(
        not any(
            digest(sorted([list(map(str, row)) for row in e["input"]])) in sealed for e in examples
        ),
        COLLISION,
    )


def roles(chosen):
    require(chosen, ACCOUNT)
    lead, reviewer = chosen[:2]
    require(
        lead["role"] != reviewer["role"]
        and lead["model"].casefold() != reviewer["model"].casefold()
        and all(
            m.get("provider") == "codex" and m["model"].startswith("gpt-") for m in (lead, reviewer)
        )
        and lead["account"] == reviewer["account"],
        ACCOUNT,
    )
    return [
        {
            k: m[k]
            for k in ("role", "member", "binding", "revision", "name", "model", "provider", "tokens")
        }
        for m in (lead, reviewer)
    ]


def prepare(s, p, goal, table, limit, chosen):
    from . import group_flow

    seats = roles(chosen)
    require(type(limit) is int and limit == data.TRIAL_BUDGET, BAD)
    require(
        data.discovering(goal) and not any(word in "".join(goal.split()) for word in ("本机", "项目")),
        GOAL,
    )
    sheet = data.read(table, None, None)
    previous = group_flow.fresh(s, p, sheet)
    hidden = {c.fingerprint() for c in (*sheet.reserved, *sheet.pending)}
    require(not any(c.fingerprint() in hidden for c in sheet.development), COLLISION)
    study, program = lab.train(sheet)
    if program is None:
        raise ValueError(discovery.incomplete(study, sheet.fields))
    discovery.validate(sheet, program)
    visible = project(sheet)
    require(
        len(discovery.rivals(visible, program)) >= 2,
        "开发组还不能支持两种独立反例，请增加有参考值的公开样例。",
    )
    report = description(visible, sheet)
    metadata = dict(
        flow=data.PUBLIC,
        delivery=group_flow.KIND,
        team_seats=seats,
        table=table,
        citation=None,
        previous_tool=previous,
        compiler=group_runtime.CURRENT,
        public_digest=digest(report),
    )
    return metadata, report


def validate(run):
    require(
        run["flow"] == data.PUBLIC
        and run["delivery"] == "group_tool"
        and run["subscription"] is True
        and run["limit"] == data.TRIAL_BUDGET
        and run["citation"] is None
        and "local_seats" not in run
        and data.discovering(run["goal"])
        and run["compiler"] == group_runtime.CURRENT,
        data.BAD,
    )
    a, b = run["team_seats"]
    require(
        a["role"] == run["lead"]
        and b["role"] == run["reviewer"]
        and a["role"] != b["role"]
        and a["provider"] == b["provider"] == "codex"
        and a["model"].casefold() != b["model"].casefold(),
        data.BAD,
    )
    sheet = data.read(run["table"], None, None)
    require(run["public_digest"] == digest(description(project(sheet), sheet)), data.BAD)
    return sheet
