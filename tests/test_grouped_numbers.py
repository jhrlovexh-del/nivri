import pytest

from nivri.budget_review import review_budget
from nivri.response_evidence import locate


@pytest.mark.parametrize(
    "number", ["10’020", "10'020", "10\u00a0020", "10\u202f020", "١٠٬٠٢٠", "10 020", "10\u2009020"]
)
def test_grouping_mark_cannot_authorize_just_the_last_three_digits(number):
    whole = number + " minutes"
    tail = number[-3:] + " minutes"
    source = "📋 Total " + whole
    assert locate(source, tail) is None
    assert locate(source, "Total " + number[:2]) is None
    assert locate(source, whole) == dict(line=1, count=1)
    report = review_budget(source, dict(planned_minutes=20), 30)
    assert report["check"] == "ambiguous"
    assert report["planned_minutes"] is None
    assert any("分组符" in r for r in report["reasons"])
    assert all(x["minutes"] is None for x in report["spans"])
    assert (
        review_budget("> " + whole + "\n今天记录20分钟。", dict(planned_minutes=20), 30, task=source)[
            "check"
        ]
        == "citation_review"
    )
    assert (
        review_budget("> " + whole + "\n今天记录40分钟。", dict(planned_minutes=40), 30, task=source)[
            "check"
        ]
        == "over_budget"
    )


def test_genuine_second_occurrence_and_separate_columns_survive():
    task = "10’020 minutes\n📖 020 minutes"
    hit = locate(task, "020 minutes", positions=True)
    assert hit == dict(line=2, count=1, matches=[dict(line=2, start=2, end=13)])
    assert locate("row 1 20 minutes", "20 minutes") == dict(line=1, count=1)
    assert locate("row 1\t020 minutes", "020 minutes") == dict(line=1, count=1)
    assert review_budget("第1步 20 minutes", dict(planned_minutes=20), 30)["check"] == "consistent"


def test_speed_of_light_only_the_complete_value_is_an_exact_location():
    value = "299\u00a0792\u00a0458\u00a0m/s"
    source = "Elle est égale à " + value + "."
    assert locate(source, value) == dict(line=1, count=1)
    for fragment in ("299\u00a0792", "792\u00a0458\u00a0m/s", "458\u00a0m/s"):
        assert locate(source, fragment) is None
    assert locate(source, "299 792 458 m/s") is None
