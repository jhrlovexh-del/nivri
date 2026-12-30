"""An input on the shelf can only affect the signed project the owner reviewed."""

import asyncio
from copy import deepcopy
from datetime import timedelta
from unittest.mock import patch

import httpx
import pytest
from test_net_benefit import START, batch, execute
from test_outcome_shelf import OPEN, URL, app_for, ask, make, selection

from nivri import net_benefit, opportunity_review
from nivri.connect import agent
from nivri.owner import TTL, OwnerChanges
from nivri.store import database, encode
from nivri.team import member


def form(home, request, pair=2, arm="baseline", **extra):
    facts = {k: request[k] for k in ("ledger", "lines", "impact")}
    return dict(op="outcome_receipt", **selection(home), pair=pair, arm=arm, **deepcopy(facts), **extra)


def preview(owner, s, d, space="personal"):
    return owner.action(s, space, dict(op="owner_preview", change=d))


def confirm(owner, s, d, ticket):
    return owner.action(s, "personal", dict(op="owner_confirm", change=d, permit=ticket["permit"]))


def test_owner_preview_rechecks_displayed_totals_no_persistence_and_one_commit(tmp_path):
    path, now, requests, _ = make(tmp_path, omit="a1")
    d = form(tmp_path, requests["a1"])
    board = OwnerChanges()
    with database(path, now=now) as s:
        with pytest.raises(ValueError):
            preview(board, s, d, space="demo")
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="owner_preview", change=d))
        before = s.conn.total_changes
        ticket = preview(board, s, d)
        assert not any(x in encode(ticket) for x in ("票据", "明细a", "工时a", "补实验报告"))
        v = ticket["view"]
        assert v["owner_seconds"] == 120 and v["paid_cents"] == 80
        assert v["loss_cents"] == 7 and v["line_count"] == 2 and v["previous"] is None
        assert v["delivery"] == d["ledger"]["delivery"]
        assert s.conn.total_changes == before and not s.last("outcome_receipt", "a1")
        result = confirm(board, s, d, ticket)
        assert list(result) == ["id"]
        with pytest.raises(ValueError):
            confirm(board, s, d, ticket)
        assert len(list(s.get("outcome_receipt", "a1"))) == 1
    report = ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]
    assert report["net_savings"]["net_cents"] == 150 and not report["adopted"]


@pytest.mark.parametrize(
    "fail",
    [
        "amount",
        "arm",
        "pair",
        "bool",
        "delivery",
        "currency",
        "work",
        "check",
        "project",
        "ledger",
        "bill",
        "negative",
        "lines",
        "missing",
    ],
)
def test_one_item_must_match_plan_settlement_and_signed_proof(tmp_path, fail):
    path, now, requests, _ = make(tmp_path, omit="a1")
    d = form(tmp_path, requests["a1"])
    if fail == "amount":
        d["ledger"]["payment"]["cents"] += 1
    elif fail == "arm":
        d["arm"] = "candidate"
    elif fail == "pair":
        d["pair"] = 1
    elif fail == "bool":
        d["pair"] = True
    elif fail == "delivery":
        d["ledger"]["delivery"] = requests["a0"]["ledger"]["delivery"]
    elif fail == "currency":
        d["lines"][1]["currency"] = "JPY"
    elif fail == "work":
        d["impact"]["work"] = "其他工作"
    elif fail == "check":
        d["check"] = "1" * 64
    elif fail == "project":
        d.update(project="a0")
    elif fail == "ledger":
        d["ledger"]["source"] = requests["b1"]["ledger"]["source"]
    elif fail == "bill":
        d["ledger"]["payment"]["bill"] = "未知"
    elif fail == "negative":
        d["impact"]["cents"] = -1
    elif fail == "lines":
        d["lines"] = []
    else:
        d["ledger"]["human"] = None
    with database(path, now=now) as s:
        with pytest.raises(ValueError):
            preview(OwnerChanges(), s, d)
        assert not s.last("outcome_receipt", "a1")


@pytest.mark.parametrize("changed", ["tweak", "expired", "cancelled", "other", "withdrawn"])
def test_no_stale_confirmation_or_retry_on_failed_confirmation(tmp_path, changed):
    from test_opportunity_review import advance

    path, now, requests, _ = make(tmp_path, omit="a1")
    board = OwnerChanges()
    d = form(tmp_path, requests["a1"])
    with database(path, now=now) as s:
        ticket = preview(board, s, d)
        actual = deepcopy(d)
        if changed == "tweak":
            actual["impact"]["cents"] += 1
        elif changed == "expired":
            s.now += timedelta(seconds=TTL)
        elif changed == "cancelled":
            board.action(s, "personal", dict(op="owner_cancel", permit=ticket["permit"]))
        elif changed == "other":
            execute(s, requests["a1"])
        else:
            advance(s, "a1", 4)
        with pytest.raises(ValueError):
            confirm(board, s, actual, ticket)
        with pytest.raises(ValueError):
            confirm(board, s, d, ticket)
        assert len(list(s.get("outcome_receipt", "a1"))) == int(changed == "other")


@pytest.mark.parametrize("role", [1, 2, 3, 4])
def test_preview_tracks_only_owner_reviewer_and_reported_workers(tmp_path, role):
    path, now, requests, _ = make(tmp_path, omit="a1")
    board = OwnerChanges()
    d = form(tmp_path, requests["a1"])
    d["ledger"]["member"] = [[2, 0, 50]]
    with database(path, now=now) as s:
        first = preview(board, s, d)
        execute(
            s,
            dict(
                op="member",
                role=role,
                expected=member(s, role)["id"],
                name="新成员",
                authority="合成",
                why="换任",
            ),
        )
        if role != 4:
            with pytest.raises(ValueError, match="重新核对"):
                confirm(board, s, d, first)
            assert s.last("outcome_receipt", "a1") is None
            first = preview(board, s, d)
        confirm(board, s, d, first)
        assert len(list(s.get("outcome_receipt", "a1"))) == 1
    assert (
        ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]["net_savings"]["net_cents"] == 150
    )


def test_current_receipt_correction_cannot_be_replaced_by_another_window(tmp_path):
    path, now, requests, _ = make(tmp_path)
    with database(path, now=now) as s:
        previous = s.last("outcome_receipt", "b1")["id"]
    d = form(tmp_path, requests["b1"], arm="candidate", replaces=previous, reason="更正依据07")
    d["impact"]["cents"] = 202
    owner = OwnerChanges()
    with database(path, now=now) as s:
        first = preview(owner, s, d)
        second = preview(owner, s, d)
        assert first["view"]["previous"] == previous
        confirm(owner, s, d, second)
        with pytest.raises(ValueError):
            confirm(owner, s, d, first)
        assert len(list(s.get("outcome_receipt", "b1"))) == 2
    assert (
        ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]["net_savings"]["net_cents"] == -50
    )


def test_rework_only_costs_personal_time_when_reported_by_owner(tmp_path):
    path, now, requests, _ = make(tmp_path, omit="a1")
    d = form(tmp_path, requests["a1"])
    d["ledger"].update(human=[[0, 60]], maintenance=[], rework=[[30, 90]])
    board = OwnerChanges()
    with database(path, now=now) as s:
        assert preview(board, s, d)["view"]["owner_seconds"] == 60
        d["ledger"]["human"].append([30, 90])
        assert preview(board, s, d)["view"]["owner_seconds"] == 90


def prior_unsettled_receipt(s, request):
    # Earlier builds allowed this locator. Leave timestamps and the entire
    # receipt chain intact, then read the result using today's checks.
    d = deepcopy(request)
    d["ledger"]["payment"]["bill"] = "待出账"
    with patch.object(net_benefit, "_reference", opportunity_review.locator):
        return execute(s, d)


def test_unsettled_older_receipt_can_be_replaced_without_blocking_another_project(tmp_path):
    path = tmp_path / "personal.sqlite3"
    with database(path, now=START) as s:
        _, requests = batch(s)
        now = s.now
        old = prior_unsettled_receipt(s, requests["a0"])
        for k in ("a1", "b1"):
            execute(s, requests[k])
    board = OwnerChanges()
    other = form(tmp_path, requests["b0"], pair=1, arm="candidate")
    other["ledger"]["payment"].update(cents=0, bill="已结清-未付余额0-单17")
    other["lines"] = [dict(other["lines"][0], cents=0)]
    with database(path, now=now) as s:
        confirm(board, s, other, preview(board, s, other))
    report = ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]
    assert report["net_savings"] is None and report["accounting"]["invalid"] == 1
    assert report["accounting"]["receipts"][0] == {"status": "unsettled", "id": old["id"]}
    correction = form(tmp_path, requests["a0"], pair=1, replaces=old["id"], reason="已出账")
    saved_source = correction["lines"][0]["source"]
    correction["lines"][0]["source"] = "正式票据甲"
    with database(path, now=now) as s:
        confirm(board, s, correction, preview(board, s, correction))
        assert len(list(s.get("outcome_receipt", "a0"))) == 2
        other.update(replaces=s.last("outcome_receipt", "b0")["id"], reason="更正行甲")
        other["lines"][0]["source"] = saved_source
        with pytest.raises(ValueError, match="不能重复归属"):
            preview(board, s, other)
    report = ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]
    assert report["net_savings"]["net_cents"] == 210


def test_unsettled_does_not_make_a_broken_chain_editable(tmp_path):
    path, now, requests, _ = make(tmp_path, omit="a1")
    with database(path, now=now) as s:
        old = prior_unsettled_receipt(s, requests["a1"])
        s.conn.execute("update entries set stamp=? where id=?", (START.isoformat(), old["id"]))
    report = ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]
    assert report["accounting"]["receipts"][2] == {"status": "invalid", "id": None}
    correction = form(tmp_path, requests["a1"], replaces=old["id"], reason="补单")
    with database(path, now=now) as s, pytest.raises(ValueError):
        preview(OwnerChanges(), s, correction)


def test_form_newlines_preserve_original_displaced_work(tmp_path):
    original = "课程甲\r\n课程乙"
    path, now, requests, _ = make(tmp_path, omit="b1", last={"displaced": original})
    d = form(tmp_path, requests["b1"], arm="candidate")
    board = OwnerChanges()
    with database(path, now=now) as s:
        d["impact"]["work"] = "课程甲课程乙"
        with pytest.raises(ValueError):
            preview(board, s, d)
        d["impact"]["work"] = "课程甲\n课程乙"
        confirm(board, s, d, preview(board, s, d))
        assert s.last("outcome_receipt", "b1")["evidence"]["impact"]["work"] == original


@pytest.mark.parametrize("bad", [0, 1])
def test_only_latest_correction_counts_and_older_receipts_still_matter(tmp_path, bad):
    path, now, requests, _ = make(tmp_path)
    board = OwnerChanges()
    with database(path, now=now) as s:
        for loss in (202, 72):
            current = s.last("outcome_receipt", "b1")
            d = form(
                tmp_path, requests["b1"], arm="candidate", replaces=current["id"], reason=f"复查{loss}"
            )
            d["impact"]["cents"] = loss
            confirm(board, s, d, preview(board, s, d))
        history = list(s.get("outcome_receipt", "b1"))
        assert [r["previous"] for r in history] == [None, history[0]["id"], history[1]["id"]]
    report = ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]
    assert report["net_savings"]["net_cents"] == 80
    with database(path, now=now) as s:
        s.conn.execute("update entries set stamp=? where id=?", (START.isoformat(), history[bad]["id"]))
    report = ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]
    assert report["net_savings"] is None and report["accounting"]["invalid"] == 1


def test_a_freshly_signed_delivery_waits_for_the_observation_period(tmp_path):
    path = tmp_path / "personal.sqlite3"
    with database(path, now=START) as s:
        _, requests = batch(s, gap=0)
        now = s.now
    d = form(tmp_path, requests["a1"])
    with database(path, now=now) as s:
        with pytest.raises(ValueError):
            preview(OwnerChanges(), s, d)
        s.now += timedelta(seconds=20)
        assert preview(OwnerChanges(), s, d)["permit"]


def test_http_blocks_raw_receipts_demo_and_release_and_hides_private_state(tmp_path):
    path, _, requests, _ = make(tmp_path, omit="a1")
    d = form(tmp_path, requests["a1"])

    async def check(locked):
        app = app_for(tmp_path)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=URL) as client:
            auth = (await client.get("/api/personal")).json()["token"]
            client.headers.update({"origin": URL, "x-nivri": auth})
            cmd = dict(op="owner_preview", change=d)
            assert (await client.post("/api/demo", json=cmd)).status_code == 422
            only = await client.post("/api/personal", json=cmd)
            assert only.status_code == (422 if locked else 200)
            if not locked:
                assert set(only.json()) == {"result"}
                assert (await client.post("/api/personal", json=requests["a1"])).status_code == 422
                permit = only.json()["result"]["permit"]
                cancelled = await client.post(
                    "/api/personal", json=dict(op="owner_cancel", permit=permit)
                )
                assert cancelled.json() == {"result": {"cancelled": True}}
                retry = await client.post(
                    "/api/personal", json=dict(op="owner_confirm", permit=permit, change=d)
                )
                assert retry.status_code == 422
                replacement = await client.post("/api/personal", json=cmd)
                permit = replacement.json()["result"]["permit"]
                saved = await client.post(
                    "/api/personal", json=dict(op="owner_confirm", permit=permit, change=d)
                )
                assert saved.status_code == 200 and list(saved.json()["result"]) == ["id"]
                assert "state" not in saved.json() and "独立案例" not in saved.text

    folder = tmp_path / "work"
    folder.mkdir(exist_ok=True)
    marker = folder / ".release-workspace"
    marker.touch()
    asyncio.run(check(True))
    marker.unlink()
    asyncio.run(check(False))
    with database(path) as s:
        assert len(list(s.get("outcome_receipt", "a1"))) == 1


def test_unsigned_or_mismatched_projects_cannot_use_the_entry_form(tmp_path):
    path, now, requests, _ = make(tmp_path, omit="b1", last=dict(goal="错误材料"))
    item = ask(tmp_path, command=OPEN, **selection(tmp_path))
    assert item["report"]["pairs"][1]["candidate"]["status"] == "mismatch"
    assert (
        item["signed"][3] is None
        and item["signed"][2]["delivery"] == requests["a1"]["ledger"]["delivery"]
    )
    d = form(tmp_path, requests["b1"], arm="candidate")
    with database(path, now=now) as s, pytest.raises(ValueError):
        preview(OwnerChanges(), s, d)


def test_confirming_bad_quality_does_not_hide_the_review(tmp_path):
    path, now, requests, _ = make(tmp_path, omit="b1", last=dict(severe=1))
    d = form(tmp_path, requests["b1"], arm="candidate")
    board = OwnerChanges()
    with database(path, now=now) as s:
        confirm(board, s, d, preview(board, s, d))
    result = ask(tmp_path, command=OPEN, **selection(tmp_path))["report"]
    assert result["decision"] == "retain" and result["net_savings"] is None
    assert result["candidate"]["observed_severe"] == 1 and not result["accounting"]["missing"]
