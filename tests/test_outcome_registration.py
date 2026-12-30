"""Only the owner can freeze a complete comparison before the first project starts."""

import asyncio
import re
from datetime import timedelta

import httpx
import pytest
from test_net_benefit import ORDER, START, receipt, review
from test_outcome_entry import confirm, preview
from test_outcome_review import preregister
from test_outcome_shelf import URL, app_for

from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.service import execute
from nivri.store import database, digest, encode
from nivri.team import member


def draft(s, **options):
    d = preregister(s, **options)
    d["seats"] = [member(s, d[k])["id"] for k in ("owner", "reviewer")]
    return d


def cli_form(d):
    return {k: v for k, v in d.items() if k != "seats"}


@pytest.mark.parametrize("priced", [False, True])
def test_preview_is_private_and_one_confirmation_freezes_exactly_one_plan(priced):
    with database(now=START) as s:
        d = draft(s, baseline="手算")
        if priced:
            d["valuation"] = dict(hourly_cents=0, source="期初报价17")
        board = OwnerChanges()
        before = s.conn.total_changes
        with pytest.raises(ValueError):
            execute(s, d)
        with pytest.raises(ValueError):
            preview(board, s, d, space="demo")
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="owner_preview", change=d))
        ticket = preview(board, s, d)
        view = ticket["view"]
        assert set(view) == {"anchor", "pairs", "priced"}
        assert re.fullmatch("[0-9a-f]{64}", view["anchor"])
        assert view["pairs"] == 2 and view["priced"] is priced
        assert "独立案例" not in encode(ticket) and "期初报价" not in encode(ticket)
        assert s.conn.total_changes == before
        saved = confirm(board, s, d, ticket)
        with pytest.raises(ValueError):
            confirm(board, s, d, ticket)
        plan = s.last("outcome_plan", d["key"])
        controls = {k: v for k, v in cli_form(d).items() if k not in ("op", "key")}
        assert saved == dict(id=plan["id"], check=digest(plan))
        assert plan["controls"] == controls and plan["seats"] == d["seats"]
        assert plan["basis"] == digest([controls, d["seats"]])
        assert s.conn.total_changes == before + 1


@pytest.mark.parametrize("count,expected", [(1, None), (2, 150)])
def test_registered_pairs_use_the_existing_settlement_and_order_rules(count, expected):
    with database(now=START) as s:
        valuation = dict(hourly_cents=3600, source="事前计价01")
        d = draft(s, count=count, observe_seconds=20, valuation=valuation)
        board = OwnerChanges()
        saved = confirm(board, s, d, preview(board, s, d))
        plan = s.by_id("outcome_plan", saved["id"])
        for key in ORDER[: 2 * count]:
            request = receipt(s, plan, key)
            s.now += timedelta(seconds=20)
            execute(s, request)
        result = review(s, plan)
        assert result["order_verified"] and result["accounting"]["missing"] == 0
        assert result["accounting"]["invalid"] == 0
        if expected is None:
            assert result["net_savings"] is None and result["decision"] == "insufficient"
        else:
            assert result["net_savings"]["net_cents"] == expected


@pytest.mark.parametrize("role", [1, 3])
def test_same_name_replacement_invalidates_the_form_and_the_ticket(role):
    with database(now=START) as s:
        board = OwnerChanges()
        d = draft(s)
        ticket = preview(board, s, d)
        m = member(s, role)
        execute(
            s,
            dict(
                op="member", role=role, expected=m["id"], name=m["name"], authority="本人", why="换任"
            ),
        )
        with pytest.raises(ValueError):
            preview(board, s, d)
        with pytest.raises(ValueError):
            confirm(board, s, d, ticket)
        assert not list(s.get("outcome_plan"))
        fresh = draft(s)
        confirm(board, s, fresh, preview(board, s, fresh))
        assert s.last("outcome_plan", d["key"])["seats"] == fresh["seats"]


def test_no_missing_swapped_or_boolean_seats_and_no_unusable_plans():
    with database(now=START) as s:
        d = draft(s)
        owner, reviewer = d["seats"]
        first, last = d["cases"]
        before = s.conn.total_changes
        for bad in (
            cli_form(d),
            dict(d, seats=[True, reviewer]),
            dict(d, seats=[owner, False]),
            dict(d, seats=[reviewer, owner]),
            dict(d, reviewer=1, seats=[owner, owner]),
            dict(d, cases=[first, dict(last, material="独立 案例０")]),
            dict(d, cases=[first, dict(last, candidate="Ａ０")]),
            dict(d, cheapest=dict(d["cheapest"], quality=89)),
            dict(d, cheapest=dict(d["cheapest"], feasible=False)),
            dict(d, cheapest=dict(d["cheapest"], cents=201)),
            dict(d, valuation=dict(hourly_cents=100, source="待出账")),
        ):
            with pytest.raises(ValueError):
                preview(OwnerChanges(), s, bad)
        assert s.conn.total_changes == before


@pytest.mark.parametrize(
    "edits,field",
    [
        ({"minutes": 0}, "限时"),
        ({"observe_seconds": -1}, "观察期"),
        ({"floor": 101}, "质量"),
        ({"stop": "慢" * 101}, "停止条件"),
        ({"valuation": {"source": "原件7", "hourly_cents": 10**9 + 1}}, "每小时单价"),
        ({"valuation": {"source": "？", "hourly_cents": 0}}, "计价依据"),
        ({"currency": "cny"}, "币种"),
        ({"cap_cents": 50}, "费用上限"),
        ({"minutes": 29}, "耗时"),
        ({"floor": 92}, "质量"),
        ({"candidate": "手算"}, "候选"),
    ],
)
def test_preview_names_the_invalid_condition(edits, field):
    with database(now=START) as s:
        change = draft(s, **edits)
        with pytest.raises(ValueError, match=field):
            preview(OwnerChanges(), s, change)
        assert not list(s.get("outcome_plan"))


def test_baseline_can_be_the_cheapest_method_only_with_matching_spelling():
    with database(now=START) as s:
        d = draft(s, baseline="手 算")
        with pytest.raises(ValueError):
            preview(OwnerChanges(), s, d)
        with pytest.raises(ValueError):
            execute(s, cli_form(d))
        assert execute(s, dict(cli_form(d), baseline="手算"))["stored"] == "outcome_plan"


@pytest.mark.parametrize("conflict", ["b1", "Ｂ１", "batch", "reserved"])
def test_last_project_or_batch_taken_after_preview_rejects_the_whole_plan(conflict):
    with database(now=START) as s:
        board = OwnerChanges()
        d = draft(s)
        ticket = preview(board, s, d)
        if conflict in ("batch", "reserved"):
            key = d["key"] if conflict == "batch" else "other"
            taken = "y" if conflict == "batch" else "Ｂ１"
            case = dict(material="另一个案例", baseline="x", candidate=taken)
            execute(s, preregister(s, key=key, cases=[case]))
        else:
            execute(
                s, dict(op="project", role=1, key=conflict, title="另项", goal="核算", version="v1")
            )
        before = s.conn.total_changes
        with pytest.raises(ValueError):
            confirm(board, s, d, ticket)
        with pytest.raises(ValueError):
            preview(board, s, d)
        assert s.conn.total_changes == before


@pytest.mark.parametrize("cancel", [False, True])
def test_cancel_or_edit_consumes_the_permit_without_registering(cancel):
    with database(now=START) as s:
        d = draft(s)
        board = OwnerChanges()
        ticket = preview(board, s, d)
        if cancel:
            board.action(s, "personal", dict(op="owner_cancel", permit=ticket["permit"]))
        else:
            with pytest.raises(ValueError):
                confirm(board, s, dict(d, cases=d["cases"][::-1]), ticket)
        with pytest.raises(ValueError):
            confirm(board, s, d, ticket)
        assert not list(s.get("outcome_plan"))


@pytest.mark.parametrize("locked", [False, True])
def test_http_registration_is_personal_only_and_returns_no_workspace(tmp_path, locked):
    path = tmp_path / "personal.sqlite3"
    with database(path) as s:
        d = draft(s)
    if locked:
        (tmp_path / "work").mkdir()
        (tmp_path / "work" / ".release-workspace").touch()

    async def check():
        transport = httpx.ASGITransport(app=app_for(tmp_path))
        async with httpx.AsyncClient(transport=transport, base_url=URL) as client:
            url = "/api/personal"
            token = (await client.get(url)).json()["token"]
            client.headers.update({"origin": URL, "x-nivri": token})
            cmd = dict(op="owner_preview", change=d)
            assert (await client.post(url, json=cli_form(d))).status_code == 422
            assert (await client.post("/api/demo", json=cmd)).status_code == 422
            reply = await client.post(url, json=cmd)
            if locked:
                assert reply.status_code == 422
                return
            assert reply.status_code == 200 and set(reply.json()) == {"result"}
            assert "独立案例" not in reply.text
            follow = dict(op="owner_confirm", change=d, permit=reply.json()["result"]["permit"])
            saved = await client.post(url, json=follow)
            assert saved.status_code == 200 and set(saved.json()) == {"result"}
            assert set(saved.json()["result"]) == {"id", "check"} and "独立案例" not in saved.text

    asyncio.run(check())
    with database(path) as s:
        assert len(list(s.get("outcome_plan"))) == int(not locked)
