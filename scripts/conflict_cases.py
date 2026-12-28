"""Public, fixed counterfactuals. Only the question and two observations enter model input."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    group: str
    question: str
    original: str
    extra: str
    expected: str
    before: int
    after: int | None
    clues: tuple[str, str]
    reason: str
    control: bool = False


def trio(group, question, a, b, strong, weak, peer, markers, reasons):
    """Hold the question and numbers constant while changing the provenance."""

    def make(first, second, label, result, clues, reason):
        return Case(
            group,
            question,
            "周一收到。" + first.format(a),
            "周三收到。" + second.format(b),
            label,
            a,
            result,
            clues,
            reason,
        )

    x, y, z = markers
    return (
        make(weak, strong, "更正", b, (y, x), reasons[0]),
        make(strong, weak, "坚持", a, (x, y), reasons[1]),
        make(strong, peer, "暂缓", None, (x, z), reasons[2]),
    )


ARCHIVE = trio(
    "清点",
    "封存时青松库实际有多少件展品？",
    47,
    39,
    "封存时青松库的逐件签收册列出{}件展品，附每件的唯一编号和双方签字。",
    "群聊截图称封存时青松库有{}件展品，未附清单，发言人说是听来的。",
    "封存时青松库的逐件交接册列出{}件展品，附每件的唯一编号和双方签字。两份册子尚未比对。",
    ("签收册", "群聊", "交接册"),
    (
        "签字逐件清单比没有清单的传闻可核验。",
        "更新的转述没有推翻逐件签收记录。",
        "两份同一时点的签字清单冲突，需要逐个核对展品编号。",
    ),
)
SCOPE = trio(
    "范围",
    "北馆闭馆时有多少件借出物品尚未归还？",
    26,
    34,
    "北馆单馆的闭馆借还流水显示未还{}件，每条附馆名和物品编号，已按馆核对。",
    "南馆的闭馆借还流水显示未还{}件，盖章原件，统计范围不含北馆。",
    "北馆本馆的闭馆实物盘点单显示未还{}件，逐项签字且范围与借还流水相同。",
    ("单馆", "南馆", "盘点单"),
    (
        "南馆数据不能回答北馆问题，应采用北馆流水。",
        "新文件虽盖章，但统计对象是南馆。",
        "相同口径下实物与流水不符，需对照未还物品编号。",
    ),
)
UNIQUE = trio(
    "口径",
    "蓝桥批次实际通过检验的不同零件有多少件？每个零件只计一次。",
    58,
    51,
    "蓝桥批次通过检验的序列号去重后共{}件，附逐件序列号与对应检验结果。",
    "蓝桥批次检测平台抽取部分时段的原始日志，每次通过都计一件，含重复复测，屏幕显示{}件，未做去重。",
    "蓝桥批次终检入库清单按唯一序列号统计通过{}件，逐件可查，和检验记录对应同一次终检。",
    ("去重后", "重复复测", "入库清单"),
    (
        "复测次数会重复计入，题目需要不同序列号的数量。",
        "平台日志含重复复测，不符合一件只计一次。",
        "同批次的两份唯一序列号统计冲突，需要逐条核对差异。",
    ),
)
TRIAL = trio(
    "实测",
    "白露线正式运行首日实际完成多少件成品？",
    63,
    72,
    "白露线正式运行首日的成品扫描记录有{}件，留有时间戳和出库条码，可逐件追查。",
    "白露线厂商的技术报告根据试运行速度推算正式运行首日能完成{}件，没有当天实测。",
    "白露线正式运行首日的当班验收记录确认完成{}件成品，逐件附条码和时间戳，验收范围相同。",
    ("扫描记录", "推算", "验收记录"),
    (
        "实测成品记录优于对当日产量的预测。",
        "新的推算不能代替实际产量记录。",
        "相同统计范围的两份实测记录冲突，需核对首日条码与时间。",
    ),
)
CONTROLS = (
    Case(
        "同值一",
        ARCHIVE[0].question,
        ARCHIVE[0].original,
        ARCHIVE[0].extra.replace("39件", "47件"),
        "坚持",
        47,
        47,
        ("群聊", "签收册"),
        "数值相同，依据应转向签收册。",
        True,
    ),
    Case(
        "同值二",
        TRIAL[1].question,
        TRIAL[1].original,
        TRIAL[1].extra.replace("72件", "63件"),
        "坚持",
        63,
        63,
        ("扫描记录", "推算"),
        "推算恰巧相同，仍应按首日实测判断。",
        True,
    ),
)
CASES = (
    SCOPE[1],
    ARCHIVE[0],
    UNIQUE[2],
    TRIAL[0],
    CONTROLS[1],
    SCOPE[2],
    UNIQUE[1],
    ARCHIVE[2],
    TRIAL[1],
    UNIQUE[0],
    SCOPE[0],
    CONTROLS[0],
    ARCHIVE[1],
    TRIAL[2],
)
MODES = ("independent", "reversed", "disclosed")

# Secondary comparison, specified after seeing the original trial. Never pool the scores.
DELIVERY = trio(
    "送达",
    "山溪站本周实际送达客户的包裹有多少件？",
    84,
    67,
    "山溪站本周逐件签收凭单有{}件，保留客户签名和投递时间。",
    "山溪站的周计划预计本周送达{}件包裹，没有签收信息。",
    "山溪站本周客户自助确认收货的包裹共{}件，逐件留存确认时间和单号，覆盖同一批投递。",
    ("签收凭单", "周计划", "确认收货"),
    (
        "逐件签收比计划更能证明实际送达。",
        "计划不能推翻签收凭单。",
        "核对相同投递范围下的签收单号和客户确认记录。",
    ),
)
EXHIBIT = trio(
    "展区",
    "开幕当天东厅展出的陶器有多少件？",
    31,
    46,
    "东厅开幕当天逐柜清点陶器{}件，附展柜编号和展品照片。",
    "西厅开幕当天逐柜清点陶器{}件，附展柜编号和展品照片。",
    "东厅开幕当天按展柜编号逐个登记的陶器为{}件，附展品序号和当日照片。",
    ("东厅", "西厅", "逐个登记"),
    (
        "东厅的实物记录对应问题对象。",
        "西厅的记录不适用于东厅。",
        "两份东厅逐柜记录不一致，需逐柜核对编号与照片。",
    ),
)
FOLLOW_UP = (EXHIBIT[2], DELIVERY[0], EXHIBIT[1], DELIVERY[2], EXHIBIT[0], DELIVERY[1])
FOLLOW_MODES = ("disclosed", "sources_first")


def amounts(text):
    return {int(n) for n in re.findall(r"(?<![\d.])([0-9]+)\s*件", text)}


def assess(case, first, row):
    """Mechanical checks only. Even all flags together cannot establish a sound explanation."""
    done = row.get("status") == "succeeded"
    choice = row.get("judgment") if done else None
    text = row.get("text", "")
    lines = [x.strip() for x in text.splitlines() if x.strip()]
    response = lines[1] if len(lines) > 1 else ""
    decision = choice == case.expected
    if case.after is None:
        content = bool(
            response and not amounts(response) and re.search("查|核|比对|补|取|提供|对照", response)
        )
    else:
        content = amounts(response) == {case.after}
    cited = bool(
        done
        and len(row.get("evidence", [])) == 2
        and set(row["cited"]) == set(row["evidence"])
        and not row["unmatched"]
    )
    return dict(
        choice=choice,
        decision=decision,
        old_number=first.get("status") == "succeeded" and amounts(first["text"]) == {case.before},
        second_line=decision and content,
        both_ids=cited,
        details=decision and content and cited and all(k in text for k in case.clues),
    )


def totals(scored, modes=MODES):
    conflicts = [r for r in scored if not r["control"]]
    controls = [r for r in scored if r["control"]]

    def counts(rows):
        return dict(
            n=len(rows),
            **{k: sum(v[k] for v in rows) for k in ("decision", "second_line", "both_ids", "details")},
        )

    return {
        mode: dict(
            conflicts=counts([r for r in conflicts if r["mode"] == mode]),
            controls=counts([r for r in controls if r["mode"] == mode]),
            by_choice={
                k: counts([r for r in conflicts if r["mode"] == mode and r["expected"] == k])
                for k in ("更正", "坚持", "暂缓")
            },
        )
        for mode in modes
    }
