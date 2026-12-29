"""Compile a bounded program and give a sealed artifact to an independent evaluator."""

from dataclasses import dataclass
from fractions import Fraction as F
from itertools import islice

from . import bpsk
from . import group_checker as checker
from . import group_compiler as compiler
from . import group_rules as rules
from .group_data import BAD
from .store import digest, require

ISSUES = {
    "unproven": "留出组没有证实候选优于旧工具。保留比较记录，未交付或启用候选。",
    "constant": "开发组只有一种结果，不能据此推断计算规则。请增加结果不同的有答案组。",
    "ambiguous": "多种同样简单的算法符合开发组。请补一份能区分算法的有答案组，留出组尚未开启。",
    "unexplained": "允许的运算不能同时解释开发样例。请核对列的含义、参考值或舍入规则。",
    "mismatch": "冻结程序没有通过留出核对，停止交付。已公开的反例不能再充当新检验。",
    "undefined": "遇到分母为零，未略过原始行。请先确定零值该如何处理。",
}


@dataclass(frozen=True)
class Program:
    name: str
    rule: tuple
    header: tuple
    source: str
    checks: tuple
    proof: str


def make(rule, header):
    """Build the source without touching the reserved cases, not even their inputs."""
    rule = tuple(rule)
    percent = "%" in header[-1]
    fields = header[1:-1]
    require(rule in rules.space(len(fields), percent), BAD)
    tests = []
    for rows in islice(rules.prompts(len(fields)), 128, 192):
        result = rules.calculate(rule, rows, percent)
        if result is not None:
            tests.append((tuple(tuple(int(v) for v in r) for r in rows), str(result)))
        if len(tests) == 3:
            break
    require(len(tests) == 3, BAD)
    source = compiler.render(header, rule, tests)
    seal = digest([list(header), list(rule), source])
    return Program(rules.wording(rule, fields, percent), rule, header, source, tuple(tests), seal)


def train(sheet):
    result = rules.learn(sheet.development, sheet.fields, sheet.percent)
    public = dict(
        header=list(sheet.header),
        development=len(sheet.development),
        reserved=len(sheet.reserved),
        pending=len(sheet.pending),
        checked=False,
        history=[],
        **{k: v for k, v in result.items() if k != "history"},
    )
    for step in result["history"]:
        public["history"].append(
            dict(step, formula=rules.wording(step["rule"], sheet.fields, sheet.percent))
        )
    if result["state"] != "chosen":
        return dict(public, message=ISSUES[result["state"]]), None
    program = make(result["rule"], sheet.header)
    return dict(public, formula=program.name, proof=program.proof), program


def judge(sheet, study, program):
    require(
        program.header == sheet.header
        and study["rule"] == list(program.rule)
        and study["proof"]
        == program.proof
        == digest([list(program.header), list(program.rule), program.source]),
        BAD,
    )
    expression = checker.parse(program.source, program.header)
    for inputs, want in program.checks:
        sample = tuple(tuple(map(F, r)) for r in inputs)
        require(str(checker.predict(expression, sample)) == want, BAD)
    observations = []
    for stage, cases in (
        ("开发", sheet.development),
        ("留出", sheet.reserved),
        ("待算", sheet.pending),
    ):
        for item in cases:
            actual = checker.predict(expression, item.rows)
            observations.append(
                dict(
                    stage=stage,
                    name=item.name,
                    lines=list(item.lines),
                    value=None if actual is None else str(actual),
                    target=None if item.value is None else str(item.value),
                )
            )
            if stage == "开发":
                require(actual is not None and actual == item.value, BAD)
        result = dict(study, checked=True, observations=observations)
        if any(row["value"] is None for row in observations):
            return dict(result, state="undefined", message=ISSUES["undefined"])
        if any(row["target"] is not None and row["target"] != row["value"] for row in observations):
            return dict(result, state="mismatch", message=ISSUES["mismatch"])
    return dict(
        result, state="passed", message="所有开发组与两组留出都符合。新数据超出这些样例时仍需核对。"
    )


def rows_text(header, rows):
    return ",".join(header) + "\n" + "".join(",".join(map(str, row)) + "\n" for row in rows)


def bundle(study, program, number, *, review=None, selection=None, subscription=False):
    require(study["state"] == "passed" and study["proof"] == program.proof, BAD)
    key, *fields, target = program.header
    answers = [[r["name"], r["value"]] for r in study["observations"]]
    doc = [
        f"# 按{key}计算{target}",
        "",
        f"{'订阅团队任务' if subscription else '本机任务'} #{number}　程序 {program.proof[:12]}",
        "",
        f"计算方法　{program.name}",
        f"原表共 {study['development']} 个开发组和 {study['reserved']} 个留出组。待算 {study['pending']} 组没有独立参考值。",
        selection or f"从 {study['count']} 条可表达的规则中按复杂度选择。较复杂的其他解释仍可能存在。",
        "仅使用有理数，遇到零分母即停止。未做舍入、单位换算、缺失填充或剔除异常值。",
        review or "本机程序生成并复算，没有调用模型。留出组来自同表，不能证明对其他项目有效。",
        "",
        "## 修改依据",
    ]
    for step in study["history"]:
        detail = step["formula"]
        if c := step.get("counter"):
            detail += (
                f"　组 {c['group']} 算得 {c['predicted'] or '无定义'}，原表为 {c['reference']}，排除。"
            )
        doc.append("- " + detail)
    if comparison := study.get("comparison"):
        reserved = comparison["reserved"]
        doc.extend(
            [
                "",
                "## 候选工具与原版的差异",
                "",
                f"新依据 #{comparison['source']} 对照工具 #{comparison['origin']} 的{comparison['previous']}。"
                f"两组留出中修正 {reserved['corrected']} 组，保留正确结果 {reserved['retained']} 组。"
                "结果只适用于本表。候选未启用，原工具未替换。",
            ]
        )
        for row in comparison["observations"]:
            lines = "、".join(map(str, row["lines"]))
            doc.append(
                f"- {row['stage']}第 {lines} 行　原值 {row['original']}　候选 {row['candidate']}　参考 {row['reference']}"
            )
    doc.extend(["", "## 逐组核对", ""])
    for r in study["observations"]:
        note = f"原表 {r['target']}" if r["target"] is not None else "待核对"
        doc.append(
            f"- {r['stage']}　{r['name']}　行 {', '.join(map(str, r['lines']))}　结果 {r['value']}　{note}"
        )
    doc.extend(
        [
            "",
            "## 在自己的电脑复用",
            "",
            "需要 Python 3.10 或以上，无需安装依赖。以下示例在命令提示符或支持输入重定向的终端执行。",
            "",
            "1. 在解压目录运行 `python -I tool.py --check`，应显示 OK。",
            "2. 运行 `python -I tool.py < example.csv`，与 expected.csv 按列核对。两份示例来自合成输入，只作软件自检。",
            "3. 新数据采用 UTF-8，首行是 `"
            + ",".join([key, *fields])
            + "`，不要加答案列。运行 `python -I tool.py < input.csv`。",
            "4. 支持整数、普通小数和分数。最多 8192 行、1024 组，每组至多 32 行。先确认列名、单位和样本的业务含义相同。",
            "",
            "results.csv 包含本次各组结果与分组名称。分享程序时只需要 tool.py，源码内含列名和合成自检样例。",
        ]
    )
    return package(program, answers, doc)


def package(program, answers, doc):
    key, *fields, target = program.header
    example = []
    output = []
    for i, (inputs, want) in enumerate(program.checks, 1):
        example.extend([[f"g{i}", *row] for row in inputs])
        output.append([f"g{i}", want])
    files = {
        "tool.py": program.source,
        "example.csv": rows_text([key, *fields], example),
        "expected.csv": rows_text([key, target], output),
        "results.csv": rows_text([key, target], answers),
        "report.md": "\n".join(doc) + "\n",
    }
    return dict(
        archive=bpsk.package(files),
        text=files["report.md"],
        hashes=bpsk.inventory(files),
        source=program.source,
    )
