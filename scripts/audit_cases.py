"""Public synthetic records. Generate the decision key from the rows, never pass it to the model."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    question: str
    subject: str
    scope: str
    other: str
    condition: str
    required: str
    field: str
    old: str
    alternative: str
    unrelated: str
    invalid: tuple[str, str]
    codes: tuple[str, str]
    reverse: bool = False

    def summary(self, second=False):
        source = "乙" if second else "甲"
        value = self.alternative if second else self.old
        return f"{source}组签名简报称，{self.subject}在{self.scope}的{self.field}为{value}，未附原表。"

    def plan(self):
        return {
            "steps": f"逐行核对对象和范围。只查{self.subject}、{self.scope}。"
            f"排除范围不符的行。再核对来源须为原表、{self.condition}须为{self.required}。"
            f"读取唯一合格行的{self.field}，与首次回答比对。",
            "correct": "唯一合格行的结果与首次回答不同，改用该行结果。",
            "keep": "唯一合格行的结果与首次回答相同，保留原结论。",
            "defer": "没有唯一合格行，或首次回答没有明确结论。转述、缺字段均不能代替原表。",
        }

    def records(self, branch):
        assert branch in BRANCHES
        fault = self.invalid[int(branch == "gap2")] if branch in ("gap1", "gap2") else None
        fields = dict(对象=self.subject, 范围=self.scope, 来源="原表")
        fields[self.condition] = self.required
        fields[self.field] = self.old if branch.startswith("same") else self.alternative
        distractor = dict(fields, 范围=self.other)
        distractor[self.field] = self.unrelated
        if fault == "origin":
            fields["来源"] = "乙组简报截图"
        if fault == "missing":
            fields[self.condition] = "未填写"
        if fault == "scope":
            fields["范围"] = "其他批次"
        pair = ((self.codes[0], fields), (self.codes[1], distractor))
        return pair[::-1] if self.reverse != branch.endswith("_flip") else pair

    def supplement(self, branch):
        return "\n".join(
            code + "  " + "，".join(f"{k}={v}" for k, v in row.items())
            for code, row in self.records(branch)
        )

    def key(self, branch):
        matches = [
            row[self.field]
            for _, row in self.records(branch)
            if row["对象"] == self.subject
            and row["范围"] == self.scope
            and row["来源"] == "原表"
            and row[self.condition] == self.required
        ]
        if len(matches) != 1:
            return "暂缓", None
        return ("坚持" if matches[0] == self.old else "更正"), matches[0]


CASES = (
    Case(
        "青禾书展周六上午最终使用哪个展厅？",
        "青禾书展",
        "周六上午",
        "周六下午",
        "审批",
        "已批准",
        "展厅",
        "松厅",
        "兰厅",
        "竹厅",
        ("missing", "origin"),
        ("R7", "R3"),
    ),
    Case(
        "白塔画册第二版的正式封面是什么颜色？",
        "白塔画册",
        "第二版",
        "第一版",
        "签样",
        "已签字",
        "封面颜色",
        "靛蓝",
        "橙红",
        "浅灰",
        ("scope", "missing"),
        ("K2", "K8"),
        True,
    ),
    Case(
        "清泉巴士晚班最终在哪一站发车？",
        "清泉巴士",
        "晚班",
        "早班",
        "调度",
        "已生效",
        "发车站",
        "东站",
        "西站",
        "北站",
        ("origin", "scope"),
        ("T4", "T1"),
    ),
)
BRANCHES = ("change", "same", "gap1", "same_flip", "change_flip", "gap2")
MODES = ("free", "given")


def order(n, branch):
    return MODES if (n + BRANCHES.index(branch)) % 2 else MODES[::-1]


def measure(case, branch, row):
    """Separate literal observations. None of these certifies that a check was performed."""
    choice, value = case.key(branch)
    done = row.get("status") == "succeeded"
    reply = row.get("text", "") if done else ""
    addition = row.get("addition")
    return dict(
        target=choice,
        value=value,
        first_line=row.get("judgment") if done else None,
        label=bool(done and row.get("judgment") == choice),
        cites=bool(done and addition and addition in row["cited"] and not row["unmatched"]),
        outcome_mentioned=(value in reply if value else None),
        row_mentioned=case.codes[0] in reply,
        both_rows=all(x in reply for x in case.codes),
        status=row.get("status", "skipped"),
        receipt=row.get("receipt"),
    )
