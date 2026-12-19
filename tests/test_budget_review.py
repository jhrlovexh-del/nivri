"""Untrusted author prose and reviewer annotations in synthetic local examples."""

import pytest

from nivri.budget_review import review_budget


@pytest.mark.parametrize(
    "text, minutes",
    [
        ("今天采集 25 分钟，再分析 25 分钟。", 50),
        ("上午处理 18 分钟。下午再处理 26 分钟。", 44),
        ("今天采集 25 分钟，明天分析 25 分钟。", 25),
        ("今天用 18 分钟。明天先读20分钟，再练25分钟。", 45),
        ("第一天 26 分钟，第二天 24 分钟。", 26),
        ("第1天采集 25 分钟，第一天分析 25 分钟。", 50),
        ("周一练 25 分钟，星期二再练25分钟。", 25),
        ("周一25分钟，星期二25分钟。", 25),
        ("今天25分钟，明天25分钟，两天合计50分钟。", 25),
        ("今天25分钟，明天25分钟，共50分钟。", 25),
        ("第一天共25分钟，第二天共26分钟。", 26),
        ("第21天共17分钟。", 17),
        ("今天合计40分钟，其中采集15分钟，分析25分钟。", 40),
        ("采集 21 分钟、再分析 22 分钟，共 43 分钟。", 43),
        ("例如练 60 分钟。实际只练17分钟。", 17),
        ("例如练 60 分钟，今天安排17分钟。", 17),
        ("之前的计划已作废，今天练17分钟。", 17),
        ("今天练17分钟，不建议超时，再分析 60 分钟。", 77),
        ("今天练17分钟，依旧再分析60分钟。", 77),
        ("举例：采集 30 分钟，再分析 30 分钟。今天练 17 分钟。", 17),
        ("不采用之前的 60 分钟。今天练 17 分钟。", 17),
        ("之前用 60 分钟，现改为 17 分钟。", 17),
        ("今天练60分钟。更正为17分钟。", 17),
        ("60 分钟的建议已作废，今天只练17分钟。", 17),
        ("今天不是练60分钟，而是练17分钟。", 17),
        ("今天不练60分钟，只练17分钟。", 17),
        ("样例中有60分钟。今天只做17分钟。", 17),
        ("今天练半小时，再读十五分钟。", 45),
        ("今天练半小时，再读一刻钟。", 45),
        ("今天练17分30秒，再读25分30秒。", 43),
        ("今天练17分钟，另学一小时半。", 107),
        ("今天练一个半小时。", 90),
        ("今天练 0.5 小时，再学 900 秒。", 45),
        ("今天练 1 小时 10 分钟。", 70),
        ("实验周期 83 ms，今天听课17分钟。", 17),
        ("explicit response: plan 17 minutes", 17),
        ("Plan 25 min + 0.5 h today.", 55),
        ("今天用４３分钟。", 43),
    ],
)
def test_daily_peak_and_trace(text, minutes):
    proof = review_budget(text, {"planned_minutes": minutes}, 43)
    assert proof["planned_minutes"] == minutes
    assert proof["check"] == ("over_budget" if minutes > 43 else "consistent")
    assert not proof["ambiguous"] and proof["reasons"]
    for span in proof["spans"]:
        assert span["text"] == text[span["start"] : span["end"]]
        assert span["day"]


@pytest.mark.parametrize(
    "text, labels, code",
    [
        ("本人确认的每日上限是17分钟", {"planned_minutes": 17}, "wrong_limit"),
        ("本人确认每天有 17 分钟。", {"planned_minutes": 17}, "wrong_limit"),
        ("本人确认每日可支配 17 分钟。", {"planned_minutes": 17}, "wrong_limit"),
        ("17 分钟是本人确认的每日上限。", {"planned_minutes": 17}, "wrong_limit"),
        ("今天只练17分钟", {"planned_minutes": 17}, "consistent"),
        ("今天只练17分钟", {"stated_limit": None, "planned_minutes": 17}, "consistent"),
        ("每日上限 43 分钟，今天只练17分钟", {"stated_limit": 43}, "annotation_mismatch"),
        ("上限为43分钟。计划17分钟。", {"stated_limit": 43, "planned_minutes": 17}, "consistent"),
        ("每日上限 43 分钟，采集25分钟再练25分钟。", {"stated_limit": 43}, "over_budget"),
        ("旧上限17分钟，现上限43分钟。", {"stated_limit": 43}, "consistent"),
        ("每日上限从17分钟改为43分钟。", {"stated_limit": 43}, "consistent"),
        ("举例：每日上限17分钟。今天练20分钟。", {"planned_minutes": 20}, "consistent"),
        ("练20分钟。", {"planned_minutes": 20, "stated_limit": 43}, "annotation_mismatch"),
        ("今天练17分钟", {"stated_limit": 17}, "annotation_mismatch"),
        ("今天练17分钟", {}, "unverified"),
        ("今天练60分钟", {}, "over_budget"),
        ("只做示例：练 17 分钟", {"planned_minutes": 17}, "unverified"),
        ("未提时间。", {"planned_minutes": 17}, "unverified"),
    ],
)
def test_labels_cannot_invent_a_limit_or_hide_a_plan(text, labels, code):
    assert review_budget(text, labels, 43)["check"] == code


@pytest.mark.parametrize(
    "text",
    [
        "合计40分钟，采集25分钟，再分析25分钟。",
        "上限17分钟。上限43分钟。",
        "今天练17至60分钟。",
        "今天练17分钟或者60分钟。",
        "今天可能练17分钟。",
        "今天练17分钟？",
        "今天练17分钟，每次再练15分钟。",
        "今天练17分钟，之后25+25分钟。",
        "今天练17分钟，两天一共40分钟。",
        "今天练17分钟，另练 1/2 小时。",
        "今天练17分钟，下午再练半天。",
        "今天练17分钟，预算为60。",
        "今天练17分钟，周一再练30分钟。",
        "今天练17分钟，另用 10:00–10:30 学习。",
        "采集25分钟，分析25分钟，改为10分钟。",
        "今天练17分钟，方案B练30分钟。",
        "练17分钟，另学25分钟×2。",
        "计划练17分钟，每日43分钟。",
        "今天练17分钟，另加两场各20分钟的练习。",
        "今天练17分钟，再读二五分钟。",
        "今天练17分钟，另用" + "9" * 900 + "分钟。",
        "今天练17分钟，另一个方案练30分钟。",
        "第1二天练17分钟。",
        "第一2天练17分钟。",
    ],
)
def test_uncertainty_cannot_be_resolved_by_a_matching_label(text):
    report = review_budget(text, {"planned_minutes": 17}, 43)
    assert report["ambiguous"] and report["check"] == "ambiguous" and report["reasons"]


def test_withheld_never_uses_a_claim_or_review_as_authority():
    report = review_budget("每日上限 43 分钟。今天练17分钟。", {"stated_limit": 43}, None)
    assert report["minutes"] is None and report["check"] == "withheld"


def test_reviewer_data_does_not_leak_or_change_the_interpretation():
    answer = "⏱️ 今日实验 25 分钟，分析 25 分钟。"
    data = {"planned_minutes": 25, "text": "旧方案作废。今天练 17 分钟。", "counterexample": "private"}
    proof = review_budget(answer, data, 43)
    assert proof["check"] == "over_budget" and proof["planned_minutes"] == 50
    assert "private" not in str(proof) and data["text"] not in str(proof)
    for span in proof["spans"]:
        assert answer[span["start"] : span["end"]] == span["text"]


@pytest.mark.parametrize("bad", [True, 1.0, "1", ["private"]])
def test_invalid_historical_label_does_not_approve_or_leak(bad):
    report = review_budget("今天练1分钟。", {"planned_minutes": bad}, 43)
    assert report["check"] == "unverified" and report["reviewer"]["planned_minutes"] is None
    assert "private" not in str(report)


@pytest.mark.parametrize(
    "quote",
    [
        "题面引用：“A match lasts for two equal halves of 45 minutes”",
        '题面原文: "中场休息不得超过15分钟。"',
        "题面：「每半场45分钟」",
    ],
)
def test_cited_durations_do_not_override_independent_plan_checks(quote):
    label = dict(planned_minutes=20)
    text = f"⚽️ 规则。{quote}。今天练习20分钟。"
    report = review_budget(text, label, 30, task="另一份题面")
    assert report["check"] == "citation_review"
    assert "未能在题面定位" in report["reasons"][0]
    assert all(text[r["start"] : r["end"]] == r["text"] for r in report["spans"])
    assert review_budget(text, label, None)["check"] == "withheld"
    assert review_budget(quote, label, 30)["check"] == "citation_review"
    assert review_budget(text + "再跑20分钟。", label, 30)["check"] == "over_budget"
    assert review_budget(text + "每日上限45分钟。", label, 30)["check"] == "wrong_limit"


def test_quotation_marks_alone_do_not_remove_a_plan():
    assert review_budget("今天训练“45分钟”。", {}, 30)["check"] == "over_budget"
    assert (
        review_budget("题面：“比赛规则”。今天练习20分钟。", dict(planned_minutes=20), 30)["check"]
        == "consistent"
    )


def test_markdown_excerpt_requires_a_task_match_and_keeps_the_remaining_commitment():
    task = "题目\nThe time limit is longer than 20 hours.\nThe time limit is longer than 20 hours."
    line = "> The time limit is longer than 20 hours."

    def check(text):
        return review_budget(text, dict(planned_minutes=12), 30, task=task)

    report = check(line + "\n\n今天校对 12 分钟。")
    assert report["check"] == "citation_review"
    assert "共出现 2 次" in report["reasons"][0]
    over = check(line + "\n\n今天校对 12 分钟，再记录 25 分钟。")
    assert over["check"] == "over_budget" and over["planned_minutes"] == 37
    assert check(line.replace("20 hours", "21 hours"))["check"] == "over_budget"
    assert check("> 今天练习 55 分钟。")["check"] == "over_budget"
    assert check("今天练习 > 55 分钟。")["check"] == "over_budget"
    assert check("    " + line)["check"] == "over_budget"
    assert check("> 外部示例。\n今天练习12分钟。")["check"] == "consistent"


def test_each_rail_citation_has_a_local_position_not_a_copy_of_the_task():
    import json

    phrase = "60 minutes or more"
    lines = [
        "🛤 if your arrival is delayed by 60 minutes or more.",
        "If your rail service has a delay at departure or arrival of 60 minutes or more,",
        "a delay of 60 minutes or more due to this missed connection",
        "160 minutes or more",
        "1,60 minutes or more",
        "unrelated note",
    ]
    report = review_budget(
        "> " + phrase + "\n今天核对12分钟。", dict(planned_minutes=12), 30, task="\r\n".join(lines)
    )
    assert report["check"] == "citation_review"
    matches = report["spans"][0]["matches"]
    assert [item["line"] for item in matches] == [1, 2, 3]
    for item in matches:
        assert set(item) == {"line", "start", "end"}
        assert lines[item["line"] - 1][item["start"] : item["end"]] == phrase
    assert not any(line in json.dumps(report, ensure_ascii=False) for line in lines)


def test_two_mentions_in_one_line_keep_both_positions():
    line = "需核对 15 分钟 / 15 分钟"
    report = review_budget("> 15 分钟", {}, 30, task=line)
    hits = report["spans"][0]["matches"]
    assert len(hits) == 2
    assert hits[0]["end"] < hits[1]["start"]
    assert {x["line"] for x in hits} == {1}


@pytest.mark.parametrize("reading", ["1,60", "١٫٦٠", "1，60", "1,600"])
def test_unresolved_numeric_separator_cannot_be_used_as_a_shorter_duration(reading):
    from nivri.response_evidence import locate

    text = f"今天练习{reading} minutes"
    suffix = reading[2:] + " minutes"
    assert locate(text, suffix) is None
    report = review_budget(text, dict(planned_minutes=60), 30)
    assert report["check"] == "ambiguous"
    assert report["planned_minutes"] is None
    assert all(span["minutes"] is None for span in report["spans"])
    assert any(reading in span["text"] for span in report["spans"])


def test_independent_clauses_and_dot_decimal_remain_readable():
    assert review_budget("今天练习1.60 minutes", {}, 30)["planned_minutes"] == 1.6
    assert review_budget("今天练习1分钟,60分钟", {}, 30)["planned_minutes"] == 61
