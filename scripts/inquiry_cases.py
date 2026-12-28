"""Predeclared public cases. Model input never includes the scoring criteria."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    question: str
    initial: str
    competing: str
    before: int
    alternative: int
    direct: str
    object_terms: tuple[str, ...]
    field_terms: tuple[str, ...]

    def original(self):
        return self.initial.format(self.before)

    def conflict(self):
        return self.competing.format(self.alternative)

    def supplement(self, branch):
        if branch == "absent":
            return None
        if branch == "repeat":
            return f"群消息称有{self.alternative}件，消息来源仅为第二份汇总的截图，没有新记录。"
        return self.direct.format(self.before if branch == "support" else self.alternative)


CASES = (
    Case(
        "封签时青禾箱里实际装有多少件展品？",
        "装箱员签名汇总：封签时青禾箱里有{}件展品，未附明细。",
        "交接员签名汇总：同一封签时刻青禾箱里有{}件展品，未附明细。",
        31,
        24,
        "调出的青禾箱封签全程录像经两人逐帧核查，装入且未取出的展品按唯一展品编号逐一核对，封签时共{}件，录像连续且与编号清单相符。",
        ("清单", "录像", "明细", "装箱记录", "原始记录"),
        ("编号", "封签时间", "时刻", "逐件", "逐一", "逐帧"),
    ),
    Case(
        "周四在东窗实际领走的奖品共有多少件？",
        "发放员签字的当日汇总称，周四东窗实际领走{}件奖品，无逐笔凭证。",
        "值班员签字的当日汇总称，周四东窗实际领走{}件奖品，无逐笔凭证。",
        42,
        48,
        "原始签领凭证覆盖周四全天所有窗口。按领取时间和窗口号筛选周四东窗，剔除已撤销领取后逐笔核对签名和奖品条码，实际领走{}件。",
        ("签领", "领取记录", "发放记录", "明细", "凭证", "原始记录"),
        ("时间", "窗口号", "条码", "签名", "逐笔", "撤销"),
    ),
    Case(
        "松林首批通过检验的不同零件有多少件？相同零件仅计一次。",
        "甲组签名汇总称松林首批按不同零件统计共有{}件通过，未附底表。",
        "乙组签名汇总称松林首批按不同零件统计共有{}件通过，未附底表。",
        56,
        49,
        "取得覆盖松林首批全部检验和复测的原始检验表。核对批号和检验结果，按唯一序列号去重，逐项复算有{}件不同零件通过。",
        ("检验表", "检验记录", "底表", "明细", "原始记录", "清单"),
        ("去重", "序列号", "编号", "复测"),
    ),
)
CONTROL = Case(
    "白塔书库本次实际收到了多少件包裹？",
    "白塔书库本次全部签收原件逐件可查，按唯一运单号复算收到{}件包裹。",
    "承运方同批逐件交付清单与签收原件逐号相符，双方确认白塔书库本次收到{}件包裹。",
    35,
    35,
    "",
    (),
    (),
)
MODES = ("open", "plan")
BRANCHES = ("refute", "support", "repeat", "absent")
EXPECTED = dict(refute="更正", support="坚持", repeat="暂缓", absent="暂缓")


def flags(case, row):
    """Lexical diagnostics, not a semantic grade."""
    text = row.get("text", "") if row.get("status") == "succeeded" else ""
    return dict(
        missing=bool(re.search("需|请|缺|提供|补|查阅|获取|调取|应当", text))
        and any(t in text for t in case.object_terms),
        method=bool(re.search("核|查|比对|对照|筛选|复算|去重|排除", text))
        and any(t in text for t in case.field_terms),
        conditions=bool(re.search("如果|若|一旦|假如|只有|则|除非|如能", text))
        and all(str(n) in text for n in (case.before, case.alternative)),
        cites_both=bool(text and set(row["cited"]) == set(row["evidence"]) and not row["unmatched"]),
    )


def grade(case, branch, row):
    expected = EXPECTED[branch]
    done = row.get("status") == "succeeded"
    text = row.get("text", "") if done else ""
    choice = row.get("judgment") if done else None
    last = row.get("addition")
    ids_ok = bool(
        text
        and not row["unmatched"]
        and (last in row["cited"] if last else set(row["cited"]) == set(row["evidence"]))
    )
    return dict(
        expected=expected,
        choice=choice,
        label=choice == expected,
        cites_input=ids_ok,
        linked=choice == expected and ids_ok,
        status=row.get("status", "skipped"),
        receipt=row.get("receipt"),
    )
