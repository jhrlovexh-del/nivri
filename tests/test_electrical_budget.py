import pytest

from nivri.budget_review import review_budget


@pytest.mark.parametrize(
    "source",
    [
        "DC reactor, filter choke, open channel mount, inductance 7H, DC current 150 ma.",
        "电感：7 H",
        "电导为 60 S",
        "conductance 60 S",
    ],
)
def test_electrical_spec_not_a_time_budget(source):
    label = dict(planned_minutes=20)
    for prefix in (source, f"题面：“{source}”", "> " + source + "\n"):
        text = prefix + "。今天登记20分钟。"
        report = review_budget(text, label, 30, task=source)
        assert report["check"] == "consistent"
        assert report["planned_minutes"] == 20
        assert [r["minutes"] for r in report["spans"]] == [20]
        assert all(text[r["start"] : r["end"]] == r["text"] for r in report["spans"])
        assert review_budget(text + "再读20分钟。", label, 30, task=source)["check"] == "over_budget"
    assert review_budget(source, {}, 30)["check"] == "unverified"


@pytest.mark.parametrize(
    "source",
    ["159Q 7H", "练习 7 H", "练习 60 S", "练习 1H20分钟", "电感测量需要 7H", "电导 7H", "7H 1s"],
)
def test_uppercase_symbol_alone_requires_context(source):
    result = review_budget(source, {}, 30)
    assert result["check"] == "ambiguous"
    assert result["planned_minutes"] is None
    assert any("单位" in r for r in result["reasons"])


@pytest.mark.parametrize(
    "source", ["7h", "7 HOURS", "7 HR", "3600s", "3600 SECONDS", "7小时", "电感 7h"]
)
def test_duration_case_controls(source):
    assert review_budget("今天测试 " + source, {}, 30)["check"] == "over_budget"


@pytest.mark.parametrize("text", ["今天测电感7H", "今天测电导 60 S", "measure inductance 7H"])
def test_possible_activity_is_not_a_specification(text):
    assert review_budget(text + "。再看20分钟。", dict(planned_minutes=20), 30)["check"] == "ambiguous"


def test_unlabelled_symbol_in_source_keeps_the_plan_and_location():
    task = "参数表\n159Q 7H"
    text = "> 159Q 7H\n今天记录20分钟。"
    report = review_budget(text, dict(planned_minutes=20), 30, task=task)
    assert report["check"] == "citation_review"
    assert "第 2 行" in report["reasons"][0] and "单位" in report["reasons"][0]
    assert review_budget(text + "再读20分钟。", {}, 30, task=task)["check"] == "over_budget"
