"""Start only the next registered arm. A failed confirmation leaves the whole store intact."""

import asyncio
import sqlite3
from datetime import timedelta

import httpx
import pytest
from test_net_benefit import ORDER, START, review
from test_opportunity_review import advance, evaluate, ledger, sign
from test_outcome_entry import confirm, preview
from test_outcome_review import preregister, run
from test_outcome_shelf import OPEN, URL, app_for

from nivri.connect import agent
from nivri.owner import TTL, OwnerChanges
from nivri.service import execute
from nivri.store import database, digest, encode
from nivri.team import member


def register(s, **options):
    created = execute(s, preregister(s, **options))
    plan = s.by_id("outcome_plan", created["id"])
    return plan, dict(op="owner_next_comparison", number=plan["id"], check=digest(plan))


def next_item(s, cmd):
    from nivri.outcome_project import next_item as read

    return read(s, cmd)


def form(target, **extra):
    return dict(
        op="outcome_project",
        number=target["number"],
        check=target["check"],
        anchor=target["anchor"],
        title="复算",
        version="v1",
        mode="collab",
        value="核算",
        displaced="补实验报告",
        why_now="交付",
        salvage="用例",
        cost="两次请求",
        proof="原件位置",
        **extra,
    )


def start(s, cmd):
    d = form(next_item(s, cmd))
    board = OwnerChanges()
    return confirm(board, s, d, preview(board, s, d))


def settle(s, plan, key):
    delivery = sign(s, key)
    cents = 80 if key.startswith("a") else 60
    log = ledger(delivery, dict(bill="账单" + key, currency="CNY", cents=cents))
    log["source"] = "工时" + key
    line = dict(delivery=delivery, start=0, end=1380, currency="CNY", cents=cents, source="明细" + key)
    impact = dict(
        work="补实验报告", consequence="unaffected", cents=0, currency="CNY", source="挤占" + key
    )
    execute(
        s,
        dict(
            op="outcome_receipt",
            key=plan["key"],
            expected=plan["id"],
            project=key,
            ledger=log,
            lines=[line],
            impact=impact,
        ),
    )


def test_four_confirmations_stop_at_assessment_and_existing_cli_can_sign_and_settle():
    with database(now=START) as s:
        plan, cmd = register(s, valuation=dict(hourly_cents=3600, source="事前单价"))
        spec = plan["controls"]
        board = OwnerChanges()
        for i, key in enumerate(ORDER):
            pair, arm = i // 2 + 1, "baseline" if key.startswith("a") else "candidate"
            before = s.conn.total_changes
            target = next_item(s, cmd)
            assert (target["key"], target["pair"], target["arm"]) == (key, pair, arm)
            assert target["material"] == spec["cases"][pair - 1]["material"]
            assert target["method"] == spec[arm] and target["needs_choice"] is False
            assert target["seats"] == plan["seats"]
            for field in "owner reviewer test stop minutes floor cap_cents currency cheapest".split():
                assert target[field] == spec[field]
            d = form(target)
            ticket = preview(board, s, d)
            view = ticket["view"]
            assert set(view) == {"anchor", "pair", "arm"} and (view["pair"], view["arm"]) == (pair, arm)
            assert "独立案例" not in encode(ticket) and s.conn.total_changes == before
            saved = confirm(board, s, d, ticket)
            origin, proposal = s.get("project", key)
            opp = s.last("opportunity_plan", key)
            assert saved == dict(id=proposal["id"], key=key, opportunity=opp["id"])
            assert origin["stage"] == 0 and origin["goal"] == target["material"]
            assert origin["title"] == d["title"] and origin["mode"] == d["mode"]
            for field in "value displaced why_now salvage cost proof".split():
                assert proposal[field] == d[field]
            assert proposal["stage"] == 1 and proposal["previous"] == origin["id"]
            assert proposal["alternative"] == spec["cheapest"]["method"]
            assert opp["proposal"] == proposal["id"] and opp["method"] == spec[arm]
            assert opp["basis"] == digest([origin, proposal]) and not s.last("review", key)
            with pytest.raises(ValueError):
                next_item(s, cmd)
            settle(s, plan, key)
        with pytest.raises(ValueError):
            next_item(s, cmd)
        result = review(s, plan)
        assert result["order_verified"] and result["net_savings"]["net_cents"] == 40
        assert not result["adopted"] and not result["field_evidence"]


def test_unpriced_batch_requires_a_current_independent_failure_or_signoff_even_after_timeout():
    with database(now=START) as s:
        plan, cmd = register(s)
        start(s, cmd)
        for stage in (2, 3, 4, 5):
            advance(s, "a0", stage)
        s.now += timedelta(seconds=3601)
        assert review(s, plan)["pairs"][0]["baseline"]["censored"]
        with pytest.raises(ValueError):
            next_item(s, cmd)
        evaluate(s, "a0", dict(quality=70, severe=1), result="fail")
        assert next_item(s, cmd)["key"] == "b0"
        advance(s, "a0", 4)
        with pytest.raises(ValueError):
            next_item(s, cmd)


@pytest.mark.parametrize("problem", ["b0", "a0", "Ａ０", "method", "reviewer", "withdrawn"])
def test_later_or_unrelated_projects_and_mismatched_history_do_not_unlock_a_new_item(problem):
    with database(now=START) as s:
        _, cmd = register(s)
        if problem == "method":
            run(s, "a0", method="团队")
        elif problem == "reviewer":
            run(s, "a0", reviewer=4)
        elif problem == "withdrawn":
            run(s, "a0")
            advance(s, "a0", 4)
        else:
            execute(s, dict(op="project", key=problem, role=1, goal="无关", version="v1", title="另项"))
        before = s.conn.total_changes
        with pytest.raises(ValueError):
            next_item(s, cmd)
        assert s.conn.total_changes == before


def test_a_frozen_cheapest_baseline_needs_a_distinct_noncontradictory_alternative():
    with database(now=START) as s:
        _, cmd = register(s, baseline="手算")
        target = next_item(s, cmd)
        assert target["needs_choice"] is True
        choice = dict(method="另购", feasible=True, quality=91, minutes=30, cents=100)
        board = OwnerChanges()
        with pytest.raises(ValueError):
            preview(board, s, form(target))
        for patch in (
            dict(method="手 算"),
            dict(feasible=False),
            dict(quality=89),
            dict(minutes=61),
            dict(cents=99),
            dict(minutes=29),
        ):
            with pytest.raises(ValueError):
                preview(board, s, form(target, choice=dict(choice, **patch)))
        d = form(target, choice=choice)
        confirm(board, s, d, preview(board, s, d))
        assert s.last("project", "a0")["alternative"] == choice["method"]
        assert s.last("opportunity_plan", "a0")["choices"] == [choice]


@pytest.mark.parametrize("failed", [False, True])
@pytest.mark.parametrize(
    "cents,minutes,valid", [(99, 30, False), (100, 29, False), (201, 30, False), (100, 30, True)]
)
def test_a_prior_cli_item_must_respect_the_same_alternative_rule(failed, cents, minutes, valid):
    with database(now=START) as s:
        plan, cmd = register(s, baseline="手算")
        key = "a0"
        execute(s, dict(op="project", key=key, title="评估", goal="独立案例0", role=1, version="v1"))
        assessed = advance(s, key, 1, alternative="另购")
        alt = dict(method="另购", feasible=True, minutes=minutes, cents=cents, quality=92)
        execute(
            s,
            dict(
                op="opportunity_plan",
                key=key,
                expected=assessed["id"],
                method="手算",
                choices=[alt],
                floor=90,
                currency="CNY",
            ),
        )
        if failed:
            for stage in (2, 3, 4, 5):
                advance(s, key, stage)
            evaluate(s, key, dict(quality=60, severe=1), result="fail")
        else:
            sign(s, key)
        if valid:
            assert next_item(s, cmd)["key"] == "b0"
        else:
            with pytest.raises(ValueError):
                next_item(s, cmd)
            assert review(s, plan)["pairs"][0]["baseline"]["status"] == "mismatch"
        assert not s.last("project", "b0")


def test_frozen_fields_cannot_be_supplied_or_selected_by_the_caller():
    with database(now=START) as s:
        _, cmd = register(s)
        board = OwnerChanges()
        before = s.conn.total_changes
        for bad in (dict(cmd, check="0" * 64), dict(cmd, arm="candidate"), dict(cmd, number=True)):
            with pytest.raises(ValueError):
                next_item(s, bad)
        target = next_item(s, cmd)
        d = form(target)
        for field in "key material owner reviewer minutes floor method pair arm seats".split():
            with pytest.raises(ValueError):
                preview(board, s, dict(d, **{field: target[field]}))
        for bad in (dict(d, choice=target["cheapest"]), dict(d, anchor="0" * 64), dict(d, mode="auto")):
            with pytest.raises(ValueError):
                preview(board, s, bad)
        with pytest.raises(ValueError):
            preview(board, s, d, space="demo")
        for bad in (cmd, d, dict(op="owner_preview", change=d)):
            with pytest.raises(ValueError):
                agent(s, 1, bad)
        assert s.conn.total_changes == before


@pytest.mark.parametrize("change", ["cancel", "expired", "edited", 1, 3])
def test_invalidated_ticket_never_writes_or_replays(change):
    with database(now=START) as s:
        _, cmd = register(s)
        board = OwnerChanges()
        d = form(next_item(s, cmd))
        ticket = preview(board, s, d)
        if change == "cancel":
            board.action(s, "personal", dict(op="owner_cancel", permit=ticket["permit"]))
        elif change == "expired":
            s.now += timedelta(seconds=TTL)
        elif change != "edited":
            m = member(s, change)
            edit = dict(role=change, name=m["name"], expected=m["id"], authority="本人", why="换任")
            execute(s, dict(op="member", **edit))
            with pytest.raises(ValueError):
                next_item(s, cmd)
        actual = dict(d, cost="不同资源") if change == "edited" else d
        before = s.conn.total_changes
        with pytest.raises(ValueError):
            confirm(board, s, actual, ticket)
        with pytest.raises(ValueError):
            confirm(board, s, d, ticket)
        assert s.conn.total_changes == before and not list(s.get("project"))


def test_second_window_cannot_roll_forward_to_the_next_project():
    with database(now=START) as s:
        _, cmd = register(s)
        board = OwnerChanges()
        d = form(next_item(s, cmd))
        first, second = preview(board, s, d), preview(board, s, d)
        confirm(board, s, d, first)
        sign(s, "a0", seconds=1)
        assert next_item(s, cmd)["key"] == "b0"
        for ticket in (first, second):
            with pytest.raises(ValueError):
                confirm(board, s, d, ticket)
        with pytest.raises(ValueError):
            preview(board, s, d)
        assert not s.last("project", "b0") and not s.last("opportunity_plan", "b0")


def test_caught_opportunity_insert_failure_rolls_back_all_associated_events(tmp_path):
    path = tmp_path / "synthetic.sqlite3"
    with database(path, now=START) as s:
        _, cmd = register(s)
        board = OwnerChanges()
        d = form(next_item(s, cmd))
        ticket = preview(board, s, d)
        original = list(s.conn.execute("select * from entries order by id"))
        s.conn.execute(
            """create temp trigger block_plan before insert on entries
            when new.kind='opportunity_plan' begin select raise(abort, 'opportunity blocked'); end"""
        )
        before = s.conn.total_changes
        with pytest.raises((sqlite3.IntegrityError, ValueError)):
            confirm(board, s, d, ticket)
        assert s.conn.in_transaction and s.conn.total_changes > before
        assert list(s.conn.execute("select * from entries order by id")) == original
    with database(path, now=START) as s:
        assert list(s.conn.execute("select * from entries order by id")) == original
        assert s.conn.execute("pragma user_version").fetchone() == (1,)
        assert start(s, cmd)["key"] == "a0"


@pytest.mark.parametrize("locked", [False, True])
def test_only_personal_http_can_open_the_current_material_and_confirm_one_project(tmp_path, locked):
    with database(tmp_path / "personal.sqlite3") as s:
        _, cmd = register(s)
        d = form(next_item(s, cmd))
    if locked:
        (tmp_path / "work").mkdir()
        (tmp_path / "work" / ".release-workspace").touch()

    async def check():
        transport = httpx.ASGITransport(app=app_for(tmp_path))
        async with httpx.AsyncClient(transport=transport, base_url=URL) as client:
            url = "/api/personal"
            token = (await client.get(url)).json()["token"]
            client.headers.update({"origin": URL, "x-nivri": token})
            request = dict(op="owner_preview", change=d)
            for route, body in (("/api/demo", cmd), ("/api/demo", request), (url, d)):
                denied = await client.post(route, json=body)
                assert denied.status_code == 422 and "独立案例" not in denied.text
            target = await client.post(url, json=cmd)
            ticket = await client.post(url, json=request)
            if locked:
                assert target.status_code == ticket.status_code == 422
                assert "独立案例" not in target.text + ticket.text
                return
            normal = await client.post(url, json=dict(cmd, op=OPEN))
            assert normal.status_code == 200 and "独立案例" not in normal.text
            assert target.status_code == 200 and set(target.json()) == {"result"}
            assert target.json()["result"]["material"] == "独立案例0" and "独立案例1" not in target.text
            assert ticket.status_code == 200 and set(ticket.json()) == {"result"}
            follow = dict(op="owner_confirm", change=d, permit=ticket.json()["result"]["permit"])
            saved = await client.post(url, json=follow)
            assert saved.status_code == 200 and set(saved.json()) == {"result"}
            assert set(saved.json()["result"]) == {"id", "key", "opportunity"}
            assert "独立案例" not in ticket.text + saved.text

    asyncio.run(check())
