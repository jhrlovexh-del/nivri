"""A verified group program is a project-local tool. New readings are not test labels."""

import re
import time

from . import (
    calculation_record,
    group_examples,
    group_flow,
    group_named,
    group_runtime,
    profiles,
    source_revisions,
    table_methods,
)
from . import group_data as data
from . import group_lab as lab
from . import group_rules as rules
from .store import digest, integer, require

USE = r"(?:复用|使用|沿用|用)(?:本|当前)?项目(?:中|的)?(?:已有|已验证的|已核验的)?(?:分组)?工具[，,]?"
REQUEST = re.compile(data.START + rf"({USE})?" + data.PURPOSE + r"[。.!！]?")
MISSING = "本项目没有仍可使用且通过核验的同名工具。请先核对原件、项目版本和停用记录。"
AMBIGUOUS = "同一组输入存在不同的已核验算法。请先在来源任务停用不适用的版本。"
UNLABELLED = "新数据没有独立参考值，两种计算相符只表示程序一致，不能证明口径适用。"


def instruction(text):
    command = re.sub(r"\s+", "", text).replace("（", "(").replace("）", ")")
    found = REQUEST.fullmatch(command)
    if found:
        explicit, key, target = found.groups()
        return key.removesuffix("分组"), target, bool(explicit)
    return None


def origin(run):
    return run.get("delivery") == group_flow.KIND and run.get("flow") in (
        data.VERSION,
        data.LOAN,
        *data.TEAM_VERSIONS,
    )


def reusable_origin(run):
    """A trial remains inspectable but never grants execution rights."""
    return origin(run) and "challenge" not in run


def in_scope(s, p, run):
    """Only a native tool can follow uninterrupted advances of the same project."""
    if not p or p["key"] != run["key"]:
        return False
    if run["project_id"] == p["id"]:
        return True
    if not profiles.same_scope(s, p, run["project_id"]):
        return False
    tool = parent(s, run) if run.get("flow") == data.REUSE else run
    return origin(tool) and tool["flow"] != data.LOAN


def history(s, p, key, target):
    for run in s.get("mission", p["key"]):
        if (
            reusable_origin(run)
            and in_scope(s, p, run)
            and data.instruction(run["goal"], run["table"]) == (key, target)
        ):
            yield run


def requested(s, p, text):
    query = instruction(text)
    if query:
        key, target, explicit = query
        return explicit or any(history(s, p, key, target))
    require(
        not re.search(USE, re.sub(r"\s+", "", text)),
        "请只写一项计算，如「请用项目工具，按设备计算平均时延」。",
    )
    return False


def enabled(s, old):
    if (
        not reusable_origin(old)
        or table_methods.stopped(s, old["id"])
        or not source_revisions.live(s, old)
    ):
        return False
    if old["flow"] == data.LOAN:
        from . import group_transfer

        return group_transfer.available(s, old)
    return True


def rebuild(s, old, end):
    """Read archived inputs and checks. This does not authorize reuse."""
    require(
        (origin(old) or old.get("flow") == data.LIBRARY) and end and end["status"] == "delivered",
        data.BAD,
    )
    artifact, study = group_flow.verify_result(s, old, end)
    require(
        artifact and study["state"] == "passed" and study["checked"] and study["reserved"] == 2,
        data.BAD,
    )
    with group_runtime.edition(old):
        program = lab.make(study["rule"], tuple(study["header"]))
        if old["flow"] in data.TESTED:
            program = group_examples.compile_checked(program, study["trials"]["examples"])
    require(artifact["source"] == program.source and study["proof"] == program.proof, data.BAD)
    return program, artifact


def recover(s, old, end):
    """Rebuild with the original compiler and review, never from a path or a model reply."""
    require(reusable_origin(old), data.BAD)
    program, artifact = rebuild(s, old, end)
    require(group_runtime.supported(program.source), group_runtime.OLD)
    source = dict(
        origin=old["id"],
        formula=program.name,
        proof=program.proof,
        receipt=digest([old, end, artifact["hashes"]]),
        tests=len(program.checks),
        member_tests=2 if old["flow"] in data.TESTED else 0,
    )
    return program, source


def route(s, p, goal, csv, ref, stamp):
    key, target, _ = instruction(goal)
    choices = {}
    for old in history(s, p, key, target):
        if not enabled(s, old):
            continue
        end = s.last("mission_end", str(old["id"]))
        if not end or end["status"] != "delivered":
            continue
        program, method = recover(s, old, end)
        choices.setdefault(program.header[:-1], {})[program.rule] = method
    require(choices, MISSING)
    selected, message = group_flow.materials(s, p, key, target, csv, ref, headers=choices)
    if message:
        return message, None
    sheet, table, citation = selected
    possible = choices.get(sheet.header[:-1])
    expected = " 或 ".join(",".join(h) for h in sorted(choices))
    require(possible, f"列名、列序和单位须与原工具完全一致。请只提供 {expected}。")
    require(len(possible) == 1, AMBIGUOUS)
    rule, method = next(iter(possible.items()))
    declared = group_named.declared(sheet)
    require(not declared or declared == rule, "该程序与目标明确要求的运算不符，请核对原件。")
    request = dict(
        op="mission_start",
        key=p["key"],
        expected=p["id"],
        delivery=group_flow.KIND,
        stamp=stamp,
        goal=goal,
        table=table,
        citation=citation,
        reuse=method,
        limit=0,
    )
    return dict(
        ready=True,
        kind=group_flow.KIND,
        title="复用本项目工具",
        reuse=method,
        limit=0,
        origin=citation["label"] if citation else "本次提供的新数据",
        source=citation,
        message=f"复用任务 #{method['origin']} 的程序，按{key}计算{target}。算法为{method['formula']}。"
        f" 共 {len(sheet.pending)} 组，保留原有 {method['tests']} 组自检。{UNLABELLED}",
    ), request


def read(run):
    request = instruction(run["goal"])
    require(request, data.BAD)
    return data.read(run["table"], *request[:2], inputs_only=True)


def parent(s, run):
    number = integer(run["reuse"]["origin"], 1, run["id"] - 1)
    old = s.by_id("mission", number)
    # Replay the relationship at dispatch, even after a later project reset.
    project = s.by_id("project", integer(run["project_id"], 1, run["id"] - 1))
    require(
        old and reusable_origin(old) and old["key"] == run["key"] and in_scope(s, project, old),
        data.BAD,
    )
    return old


def live(s, run):
    from . import group_challenge

    if not source_revisions.live(s, run) or not group_challenge.available(s, run):
        return False
    tool = parent(s, run) if run.get("flow") == data.REUSE else run
    if tool.get("flow") == data.LOAN:
        from . import group_transfer

        return source_revisions.live(s, tool) and group_transfer.live(s, tool)
    return source_revisions.live(s, tool)


def reading(value):
    """Only add a decimal if it is exact within the precision supported on input."""
    scale = 10**10
    if value.denominator == 1 or scale % value.denominator:
        return str(value)
    digits = str(abs(value.numerator) * (scale // value.denominator)).zfill(11)
    decimal = ("-" if value < 0 else "") + digits[:-10] + "." + digits[-10:].rstrip("0")
    return f"{decimal}（{value}）"


def calculate(sheet, program, origin_id, number):
    """Run the limited expression interpreter and compare to an independent rule evaluation."""
    require(program.header == sheet.header, data.BAD)
    declared = group_named.declared(sheet)
    require(not declared or declared == program.rule, data.BAD)
    result = lab.judge(sheet, dict(rule=list(program.rule), proof=program.proof), program)
    require(result["state"] == "passed", lab.ISSUES["undefined"])
    study = dict(
        result,
        state="calculated",
        message=UNLABELLED,
        checked=False,
        history=[],
        development=0,
        reserved=0,
        pending=len(sheet.pending),
        header=list(program.header),
        formula=program.name,
    )
    key, *fields, target = program.header
    doc = [
        f"# 按{key}计算{target}",
        "",
        f"任务 #{number} 使用本项目任务 #{origin_id} 的原版程序，未调用模型。",
        f"计算方法　{program.name}　程序 {program.proof[:12]}",
        f"保留 {len(program.checks)} 组原始自检。没有重新拟合或增加留出成绩。",
        UNLABELLED,
        "请确认单位、测量方法和项目口径相同。未做换算、填充或舍入。",
        "",
        "## 本次结果",
        "",
    ]
    answers = []
    for group, row in zip(sheet.pending, study["observations"], strict=True):
        value = rules.calculate(program.rule, group.rows, sheet.percent)
        require(value is not None and str(value) == row["value"], data.BAD)
        row.update(stage="新输入", reading=reading(value))
        answers.append([group.name, row["value"]])
        doc.append(f"- {group.name}　行 {', '.join(map(str, group.lines))}　结果 {row['reading']}")
    doc.extend(
        [
            "",
            "## 本机复算",
            "",
            "解压后使用 Python 3.10 或更高版本，运行 `python -I tool.py --check`。",
            f"另存原始 UTF-8 数据为 input.csv，表头为 {','.join([key, *fields])}。不含目标列。",
            "在支持文件重定向的终端运行 `python -I tool.py < input.csv`，与 results.csv 比较。",
            "只分享程序时请单独取出 tool.py。结果和报告含本次数据。",
        ]
    )
    return study, lab.package(program, answers, doc)


def derived(s, run):
    require(
        run["flow"] == data.REUSE
        and run["delivery"] == group_flow.KIND
        and run["subscription"] is False
        and integer(run["limit"], 0, 0) == 0
        and run["lead"] is None
        and run["reviewer"] is None
        and run["local_seats"] == run["roster"] == [],
        data.BAD,
    )
    old = parent(s, run)
    if old.get("flow") == data.LOAN:
        from . import group_transfer

        require(group_transfer.permitted_before(s, old, run["id"]), data.BAD)
    end = s.last("mission_end", str(old["id"]))
    require(end and old["id"] < end["id"] < run["id"], data.BAD)
    require(not any(e["id"] < run["id"] for e in s.get("method_stop", str(old["id"]))), data.BAD)
    program, method = recover(s, old, end)
    require(digest(method) == digest(run["reuse"]), data.BAD)
    study, body = calculate(read(run), program, old["id"], run["id"])
    trace = dict(
        action="group_reuse",
        parents=[],
        origin=old["id"],
        receipt=method["receipt"],
        program=program.proof,
        seal=digest([run, study, body["hashes"]]),
    )
    return trace, body, study


def verify_result(s, run, end):
    trace, body, study = derived(s, run)
    meta = calculation_record.verify_entry(s, run, end, trace, data.BAD)
    return dict(meta, **body), study


def start(s, p, cmd):
    t = time.perf_counter()
    entry = s.put(
        "mission",
        p["key"],
        project_id=p["id"],
        goal=cmd["goal"],
        table=cmd["table"],
        citation=cmd["citation"],
        reuse=cmd["reuse"],
        stamp=cmd["stamp"],
        lead=None,
        reviewer=None,
        roster=[],
        local_seats=[],
        limit=integer(cmd["limit"], 0, 0),
        subscription=False,
        delivery=group_flow.KIND,
        flow=data.REUSE,
    )
    run = s.by_id("mission", entry["id"])
    require(live(s, run), group_flow.CHANGED)
    trace, _, _ = derived(s, run)
    end = calculation_record.append(s, run, trace, t)
    group_flow.verify_result(s, run, end)
    return dict(run=run["id"])
