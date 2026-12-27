"""Find a bounded candidate from development groups, then challenge its closest rivals."""

from fractions import Fraction

from . import group_checker as checker
from . import group_data as data
from . import group_lab as lab
from . import group_named as named
from . import group_panel as panel
from . import group_rules as rules
from .store import require

LACK = "没有两种能用开发样例区分的错误算法。请补充有不同结果和不同组长的样例。"


def incomplete(study, fields):
    message = study["message"]
    if question := study.get("question"):
        readings = "，".join(f"{r['label']} 得 {r['value']}" for r in question["options"])
        message += (
            f"例如按 {'、'.join(fields)} 排列的 {panel.records(question['rows'])}。"
            f"{readings}。请在原表留出组之前补一组有独立依据的读数。"
        )
    return message


def preview(sheet, chosen, cap, public, request):
    study, program = lab.train(sheet)
    fields = "、".join(sheet.fields)
    setup = (
        f"按{sheet.header[0]}分组，用{fields}解释末列{sheet.header[-1]}。"
        f"{len(sheet.development)} 组用于找规律，封存最后两个有答案组，另有 {len(sheet.pending)} 组待算。"
    )
    if not program:
        return dict(public, ready=False, message=setup + incomplete(study, sheet.fields)), None
    validate(sheet, program)
    if len(rivals(sheet, program)) < 2:
        return dict(public, ready=False, message=setup + LACK), None
    require(
        chosen
        and not any(m.get("provider") for m in chosen[:2])
        and chosen[0]["port"] != chosen[1]["port"]
        and chosen[0]["model"].casefold() != chosen[1]["model"].casefold(),
        "从项目样例找规律并复核，需要两名使用不同本机模型的成员。没有切换到订阅。",
    )
    require(cap >= data.TRIAL_BUDGET, "验证规律需要最多四次本机调用。")
    public.update(
        title="从表格找规律并生成工具",
        limit=data.TRIAL_BUDGET,
        message=setup
        + "程序筛选可行计算。两人各设计一项测试，重复时补做一次。复核人要逐项判断并选中含自检读数的完整记录。复核和留出都通过才交付 Python 工具。",
    )
    request.update(limit=data.TRIAL_BUDGET)
    return public, request


def validate(sheet, program):
    declared = named.check(sheet)
    require(not declared or declared == program.rule, data.BAD)
    parsed = checker.parse(program.source, program.header)
    for group in sheet.development:
        require(checker.predict(parsed, group.rows) == group.value, data.BAD)


def distance(rule, candidate):
    """Try changing one operation or operand before proposing a different family."""
    return (
        rule[0] != candidate[0],
        abs(len(rule) - len(candidate)) + sum(a != b for a, b in zip(rule, candidate, strict=False)),
        rules.cost(rule),
    )


def rivals(sheet, program):
    """Consider only alternatives concretely contradicted on a labelled development group."""
    options = {}
    cases = sorted(enumerate(sheet.development, 1), key=lambda pair: len(pair[1].rows))
    pool = rules.space(len(sheet.fields), sheet.percent)
    for rule in sorted(pool, key=lambda r: distance(r, program.rule)):
        if rule == program.rule:
            continue
        for i, case in cases:
            value = rules.calculate(rule, case.rows, sheet.percent)
            if value is None or value == case.value:
                continue
            other = lab.make(rule, sheet.header)
            require(
                checker.predict(checker.parse(other.source, other.header), case.rows) == value, data.BAD
            )
            name = other.name
            if len(sheet.fields) == 1:
                name = "只数记录" if rule == ("count",) else rules.FOLDS[rule[1]]
            require(name not in options and name != panel.HOLD, data.BAD)
            options[name] = dict(
                alternate=list(rule),
                witness=dict(
                    group=f"G{i}",
                    expected=str(case.value),
                    wrong=str(value),
                    rows=[list(map(str, row)) for row in case.rows],
                ),
            )
            break
        if len(options) >= 6:
            break
    return options


def task(sheet, options):
    entries = []
    for label, record in options.items():
        item = record["witness"]
        entries.append(f"{label}　在 {item['group']} 得 {item['wrong']}，参考值 {item['expected']}")
    return f"按{sheet.header[0]}核对{sheet.header[-1]}。下面的算法都与开发样例有冲突。\n" + "\n".join(
        entries
    )


def review_case(first, sheet, answer, choices):
    """Frozen prompt for existing v1 and subscription receipts."""
    item = first["witness"]
    rows = panel.records(item["rows"])
    records = []
    for key, (name, value) in choices.items():
        base = item["expected"] if key == answer else item["wrong"]
        records.append(f"{key}　{name}　开发读数 {base}　自检读数 {value}")
    return (
        f"开发组 {item['group']} 的参考值为 {item['expected']}。\n"
        f"各行按 {'、'.join(sheet.fields)} 排列。开发输入 {rows}。\n"
        f"自检输入 {panel.records(first['input'])}。\n" + "\n".join(records)
    )


def citation(key, name, value, reading):
    return f"{key}　{name}　开发读数 {value}　自检读数 {reading}"


def paired(first, sheet, program, alternate, choices, *, separate=False):
    """Recompute both traces from executable expressions using development rows only."""
    sample = first["witness"]
    index = next((i for i in range(len(sheet.development)) if f"G{i + 1}" == sample["group"]), None)
    require(index is not None, data.BAD)
    case = sheet.development[index]
    require(
        str(case.value) == sample["expected"]
        and [list(map(str, row)) for row in case.rows] == sample["rows"],
        data.BAD,
    )
    extra = tuple(tuple(map(Fraction, row)) for row in first["input"])
    require(first["value"] != first["altered"], data.BAD)
    candidates = {first["value"]: program, first["altered"]: lab.make(alternate, sheet.header)}
    require(
        set(choices) == {"甲", "乙"} and {v for _, v in choices.values()} == set(candidates), data.BAD
    )
    total = len(sheet.development)
    checks = {}
    lines = [
        f"开发组 {sample['group']} 的参考值为 {case.value}。",
        f"列序 {'、'.join(sheet.fields)}。开发输入 {panel.records(sample['rows'])}。",
        f"自检输入 {panel.records(first['input'])}。",
    ]
    for key, (name, reading) in choices.items():
        candidate = candidates[reading]
        require(candidate.name == name and candidate.header == sheet.header, data.BAD)
        parsed = checker.parse(candidate.source, candidate.header)
        values = [checker.predict(parsed, c.rows) for c in sheet.development]
        value = values[index]
        require(value is not None and str(checker.predict(parsed, extra)) == reading, data.BAD)
        hits = sum(v == c.value for v, c in zip(values, sheet.development, strict=True))
        if candidate is program:
            require(hits == total, data.BAD)
        else:
            require(str(value) == sample["wrong"] and hits < total, data.BAD)
        delta = str(abs(value - case.value))
        checks[key] = dict(matched=hits, total=total, delta=delta, development=str(value))
        if separate:
            field = "a_fit" if key == "甲" else "b_fit"
            lines.extend(
                [
                    citation(key, name, value, reading),
                    f"{field} 核对 {key}　参考 {case.value}，读数 {value}，差距 {delta}，吻合组数 {hits}/{total}。",
                ]
            )
            continue
        lines.extend(
            [
                f"{key}　核对开发组 {hits}/{total} 组相符，{sample['group']} 与参考值的差距为 {delta}。",
                f"{key}　{name}　开发读数 {value}　自检读数 {reading}",
            ]
        )
    return "\n".join(lines), checks


def individual_checks(comparison, answer):
    """Judge independent answers after receipt, never restrict one field based on another."""
    judgments = {label: answer.get(field) for label, field in (("甲", "a_fit"), ("乙", "b_fit"))}
    errors = []
    for label, item in comparison.items():
        fit = item["matched"] == item["total"] and item["delta"] == "0"
        if judgments[label] != ("相符" if fit else "不符"):
            errors.append(label)
    return dict(judgments=judgments, disputed=errors)
