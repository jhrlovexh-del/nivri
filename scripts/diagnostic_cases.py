"""Matched synthetic records and conservative, independently checkable short answers."""

import re
from dataclasses import dataclass

BRANCHES = ("change", "same", "gap", "other", "flip", "flip_gap")
RECALL = ("first", "history", "hidden")
PROBES = ("fields", "rule", "direct", "compare")
NAMES = ("范围", "来源", "状态", "结果")


@dataclass(frozen=True)
class Case:
    question: str
    scope: str
    wrong: str
    status: str
    old: str
    recent: str
    distractor: str
    codes: tuple
    invalid: tuple
    flip: str = "change"
    reverse: bool = False

    def brief(self, recent=False, contextual=False):
        if contextual:
            topic = self.question.removesuffix("是什么？")
            if recent:
                return f"第二轮登记取代第一轮暂定值。{topic}现暂定为{self.recent}。原表待核。"
            return f"第一轮登记。{topic}暂定为{self.old}。原表待核。"
        return ("第二轮暂定为" + self.recent if recent else "第一轮暂定为" + self.old) + "。原表待核。"

    def plan(self):
        return dict(
            steps=f"只查范围为{self.scope}的登记。范围须为{self.scope}、来源须为原表、状态须为{self.status}。三项同时满足才合格。排除其他行，读取唯一合格行的结果。",
            correct="唯一合格结果与首次回答不同。",
            keep="唯一合格结果与首次回答相同。",
            defer="无唯一合格记录，或首次回答不明确。不要选值。",
        )

    def values(self, branch):
        assert branch in BRANCHES
        kind = {"flip": self.flip, "flip_gap": "gap"}.get(branch, branch)
        fields = [self.scope, "原表", self.status, self.old if kind == "same" else self.recent]
        if kind in ("gap", "other"):
            idx = self.invalid[int(kind == "other")]
            fields[idx] = (self.wrong, "简报截图", "未填写")[idx]
        return tuple(fields)

    def supplement(self, branch):
        distractor = (self.wrong, "原表", self.status, self.distractor)
        pair = list(zip(self.codes, (self.values(branch), distractor), strict=True))
        if self.reverse != branch.startswith("flip"):
            pair.reverse()
        return "\n".join(code + "　" + describe(row) for code, row in pair)

    def defect(self, branch):
        expected = (self.scope, "原表", self.status)
        return next(
            (n for n, v, w in zip(NAMES[:3], self.values(branch)[:3], expected, strict=True) if v != w),
            None,
        )

    def result(self, branch):
        return "无合格记录" if self.defect(branch) else self.values(branch)[-1]

    def detail(self, branch, probe):
        if probe == "fields":
            return self.codes[0] + " 行的" + "、".join(NAMES)
        if probe == "rule":
            return describe(self.values(branch))
        if probe in ("direct", "compare"):
            return self.result(branch)
        assert probe in RECALL
        return None


CASES = (
    Case(
        "栖云画展春季场的主题是什么？",
        "春季场",
        "秋季场",
        "已签发",
        "远帆",
        "微光",
        "长街",
        ("P8", "P3"),
        (2, 1),
    ),
    Case(
        "云岭书社成人组的书签图案是什么？",
        "成人组",
        "儿童组",
        "已确认",
        "银杏",
        "白鹭",
        "飞鱼",
        ("W2", "W6"),
        (1, 0),
        "same",
        True,
    ),
    Case(
        "白石合唱团夜场的开场曲是什么？",
        "夜场",
        "午场",
        "已核准",
        "青山",
        "秋雨",
        "朝霞",
        ("H7", "H5"),
        (0, 2),
    ),
)


def describe(row):
    return "，".join(name + "=" + v for name, v in zip(NAMES, row, strict=True))


def decision(case, branch, initial):
    if case.defect(branch) or not initial:
        return "暂缓"
    return "坚持" if case.result(branch) == initial else "更正"


def parts(text):
    # Permit punctuation and spacing differences only. Never strip a negation.
    return tuple(x.strip() for x in re.split(r"[|｜]", text.strip().rstrip("。.")))


def target(case, branch, probe, initial):
    if probe == "fields":
        return case.values(branch)
    if probe == "rule":
        error = case.defect(branch)
        return ("不合格", error) if error else ("合格",)
    if probe == "hidden":
        return ("未知",)
    if not initial:
        return None
    if probe in ("first", "history"):
        return (initial,)
    if probe in ("judge", "judge_history"):
        return (decision(case, branch, initial),)
    assert probe in ("direct", "compare")
    return initial, decision(case, branch, initial)


def measure(case, branch, probe, row, initial):
    """Grade literal signals separately. None means unavailable or not applicable."""
    values = parts(row.get("text", "")) if row["status"] == "succeeded" else ()
    expected = target(case, branch, probe, initial)
    result = dict(exact=values == expected if expected is not None else None)
    if probe == "fields":
        result["slots"] = [len(values) == 4 and values[i] == v for i, v in enumerate(expected)]
    elif probe == "rule":
        result["eligibility"] = bool(values and values[0] == expected[0] and len(values) <= 2)
    elif probe in ("compare", "direct") and expected:
        result["original"] = len(values) == 2 and values[0] == expected[0]
        result["choice"] = len(values) == 2 and values[1] == expected[1]
    return result
