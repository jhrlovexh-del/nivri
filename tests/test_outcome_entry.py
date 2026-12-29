"""An input on the shelf can only affect the signed project the owner reviewed."""

import asyncio
from copy import deepcopy
from datetime import timedelta

import httpx
import pytest
from test_net_benefit import START, batch, execute
from test_outcome_shelf import OPEN, URL, app_for, ask, make, selection

from nivri.connect import agent
from nivri.owner import TTL, OwnerChanges
from nivri.store import database, encode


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
