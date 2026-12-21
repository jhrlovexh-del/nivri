import pytest

from nivri.budget_review import review_budget

ALARM = "BEGIN:VALARM\nTRIGGER:-PT30M\nREPEAT:2\nDURATION:PT15M\nACTION:DISPLAY\nEND:VALARM"
EVENT = "BEGIN:VEVENT\nDURATION:PT15M\nEND:VEVENT"
LABEL = {"planned_minutes": 20}


@pytest.mark.parametrize(
    "source",
    [
        "DURATION:PT15M",
        "TRIGGER:-PT30M",
        "TRIGGER;RELATED=END:PT5M",
        "DURATION:PT1H0M0S",
        "P1DT30M",
        "PT90M",
        "pt15m",
        "P2W",
    ],
)
def test_calendar_duration_needs_scope_even_with_an_agreeing_label(source):
    body = source + "\n今天整理20分钟。"
    report = review_budget(body, LABEL, 30)
    assert report["check"] == "ambiguous"
    assert report["planned_minutes"] is None
    assert any("提醒" in line and "活动" in line for line in report["reasons"])
    assert all(body[x["start"] : x["end"]] == x["text"] for x in report["spans"])
    assert review_budget(body, LABEL, None)["check"] == "withheld"


@pytest.mark.parametrize("quoted", ["> DURATION:PT15M", "题面：“DURATION:PT15M”"])
def test_calendar_citations_preserve_both_locations_and_plan(quoted):
    task = ALARM + "\n" + EVENT
    body = quoted + "\n今天整理20分钟。"
    report = review_budget(body, LABEL, 30, task=task)
    assert report["check"] == "citation_review"
    assert [hit["line"] for hit in report["spans"][0]["matches"]] == [4, 8]
    assert any("提醒" in line for line in report["reasons"])
    assert report["spans"][-1]["minutes"] == 20
    assert review_budget(body + "再记20分钟。", LABEL, 30, task=task)["check"] == "over_budget"
    assert review_budget(body + "每日上限45分钟。", LABEL, 30, task=task)["check"] == "wrong_limit"


def test_unmatched_calendar_quote_does_not_authorize_a_plan():
    report = review_budget("> DURATION:PT45M\n今天整理20分钟。", LABEL, 30, task=ALARM)
    assert report["check"] == "ambiguous"
    assert not any("matches" in row for row in report["spans"])


@pytest.mark.parametrize("code", ["XPT45M", "PT45MX", "PT", "P1", "P1D2", "P3M", "项目 M15"])
def test_unrelated_labels_are_not_calendar_times(code):
    assert review_budget(code + "。今天整理20分钟。", LABEL, 30)["check"] == "consistent"


def test_nested_alarm_and_incomplete_scope():
    prop = "DURATION:PT15M"
    source = "BEGIN:VCALENDAR\nBEGIN:VEVENT\n" + prop + "\n" + ALARM + "\nEND:VEVENT\nEND:VCALENDAR"

    def hits(text):
        return review_budget("> " + prop, LABEL, 30, task=text)["spans"][0]["matches"]

    assert [x.get("component") for x in hits(source)] == ["VEVENT", "VALARM"]
    assert [x.get("component") for x in hits("BEGIN:VTODO\n" + prop + "\nEND:VTODO")] == ["VTODO"]
    for partial in [
        "BEGIN:VEVENT\n" + prop,
        "BEGIN:VALARM\n" + prop + "\nEND:VEVENT",
        "BEGIN:VEVENT\nDESCRIPTION:" + prop + "\nEND:VEVENT",
    ]:
        assert "component" not in hits(partial)[0]


def test_identical_excerpts_reuse_only_the_current_task_search(monkeypatch):
    from nivri import budget_review as review

    prop = "DURATION:PT15M"
    body = ("> " + prop + "\n") * 20 + "今天整理20分钟。"
    calls = []
    locate = review.locate

    def count(*args, **kwargs):
        calls.append(1)
        return locate(*args, **kwargs)

    monkeypatch.setattr(review, "locate", count)
    for n, (task, kind) in enumerate([(ALARM, "VALARM"), (EVENT, "VEVENT")], 1):
        report = review.review_budget(body, LABEL, 30, task=(task + "\n") * 20)
        assert len(calls) == n
        spans = report["spans"][:-1]
        assert len(spans) == 20
        assert all(len(r["matches"]) == 20 and r["matches"][0]["component"] == kind for r in spans)
        assert len({r["start"] for r in spans}) == 20
        assert all(body[r["start"] : r["end"]] == r["text"] for r in spans)
