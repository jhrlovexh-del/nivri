"""Time ranges cannot be silently dropped when reviewing the rest of a plan."""

import asyncio

import httpx
import pytest
from test_continuity import setting
from test_handoff import complete, confirm, request
from test_model import fixture

from nivri.budget_review import review_budget
from nivri.handoff import live
from nivri.owner import OwnerChanges
from nivri.store import database


@pytest.mark.parametrize(
    "period",
    [
        "8点到10点",
        "八点半至十点",
        "8 到 10 点",
        "八点一刻到十点",
        "8时30分至9时",
        "08：00—09：00",
        "8点半到9:05",
        "晚上九点到明早八点",
        "从早上8点一直到10点",
        "08:30 - 09:30",
        "08:10—09:00 共15分钟",
        "8点到",
        "8点起到10点结束",
    ],
)
def test_partial_review(period):
    text = f"今天{period}。再练15分钟。"
    out = review_budget(text, dict(planned_minutes=15), 30)
    assert out["check"] == "ambiguous"
    assert out["planned_minutes"] is None
    assert out["reviewer"]["planned_minutes"] == 15
    assert all(s["text"] == text[s["start"] : s["end"]] for s in out["spans"])


def test_matching_reviewer_cannot_approve_short_count(tmp_path):
    db, d = fixture(tmp_path)
    budget = setting(db, d)
    change = request(db, d, [budget])
    with database(db) as s:
        source = confirm(s, change)["id"]
        complete(s, source, text="今天8点到10点。再练15分钟")
        job = confirm(s, dict(op="handoff_review", job=source, reviewer=2, budget_id=budget))["id"]
        complete(s, job, 2, "pass", counterexample="wrong units", planned_minutes=15)
    with database(db) as s:
        assert live(s, job)["status"] == "unknown"
        with pytest.raises(ValueError):
            OwnerChanges().action(s, "personal", dict(op="handoff_accept", job=job))


@pytest.mark.parametrize(
    "text",
    [
        "今天8点出发。练15分钟",
        "第3点列了10个样本，练15分钟",
        "先练15分钟。系数0.8到1.0",
        "今天练15分钟。采样率8到10千赫兹",
    ],
)
def test_no_clock_range(text):
    assert review_budget(text, dict(planned_minutes=15), 30)["check"] == "consistent"


def test_uncertain_non_time_prefix_is_not_treated_as_a_clock():
    # '到10' already requires review. This feature must not override it.
    out = review_budget("第3点提到10个样本，练15分钟", dict(planned_minutes=15), 30)
    assert out["check"] == "ambiguous"
    assert all("起止时刻" not in r for r in out["reasons"])


def test_single_and_unordered_ranges():
    from nivri.clock_ranges import sheet

    assert sheet("8:00-08:01")["total"] == 1
    got = sheet(" 10:30至11:10\n\n 09：00 — 10：00\r\n10:00到10:30\n12:00–12:15")
    assert [r["line"] for r in got["rows"]] == [3, 4, 1, 5]
    assert [r["minutes"] for r in got["rows"]] == [60, 30, 40, 15]
    assert got["longest"] == 130 and got["total"] == 145
    assert sheet("00:00—23:59")["total"] == 1439


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "  \n",
        None,
        [],
        1,
        True,
        "08:00–08:00",
        "23:30-00:30",
        "00:00-24:00",
        "08:60-10:00",
        "08:00-10:00 10:00-12:00",
        "早上8:00到10:00",
        "09:00-09:05\n另外20分钟",
        "09:00-09:05\n09:00-09:05",
        "07:00-19:00\n18:59-21:00",
        "07:00-19:00\n10:00-11:00",
        "10:00-10:05\n" + " " * 2048,
        "10:00-11:00\n08:00-09:00\n错误",
        "09:00-10:00\u202809:30-10:30",
    ],
)
def test_never_return_a_partial_sheet(bad):
    from nivri.clock_ranges import sheet

    with pytest.raises(ValueError):
        sheet(bad)


def test_row_limit_and_last_collision():
    from nivri.clock_ranges import sheet

    lines = [f"00:{x:02d}-00:{x + 1:02d}" for x in range(49)]
    assert sheet("\n".join(lines[:-1]))["longest"] == 48
    with pytest.raises(ValueError, match="48"):
        sheet("\n".join(lines))
    with pytest.raises(ValueError, match="2.*4"):
        sheet("11:00-12:00\n09:00-10:00\n\n09:59-10:20")


def test_preview_cannot_write_or_reveal_space(tmp_path):
    from nivri.web import app_for

    async def run():
        url = "http://127.0.0.1:7316"
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app_for(tmp_path)), base_url=url
        ) as c:
            token = (await c.get("/api/demo")).json()["token"]
            doc = dict(op="clock_sheet", text="20:00—20:15")
            assert (await c.post("/api/personal", json=doc)).status_code == 403
            c.headers.update({"x-nivri": token, "origin": url})
            reply = await c.post("/api/personal", json=doc)
            assert set(reply.json()) == {"result"} and reply.json()["result"]["total"] == 15
            for invalid in (
                dict(doc, text="unrelated content"),
                dict(doc, minutes=33),
                dict(doc, text=True),
            ):
                error = await c.post("/api/personal", json=invalid)
                assert error.status_code == 422 and "unrelated content" not in error.text
            assert not (tmp_path / "personal.sqlite3").exists()

    asyncio.run(run())
