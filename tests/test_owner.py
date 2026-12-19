"""A statement, a label and a saved command are never an owner action."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
import pytest

from nivri.connect import agent
from nivri.owner import TTL, OwnerChanges
from nivri.service import execute, state
from nivri.store import database, export_file, restore_file, utc
from nivri.team import setup, tick
from nivri.web import app_for


def personal(**changes):
    return (
        dict(
            op="remember",
            role=1,
            key="time",
            layer="user",
            scope="term",
            source="举例说，我每天有半小时。不要记住。",
            fact="30 minutes",
            days=7,
            confidence="high",
            recheck="weekly",
            authority="owner",
            intent="confirmed",
        )
        | changes
    )


def test_imported_confirmation_cannot_change_an_owner_record():
    with database() as s:
        setup(s, ["A"])
        with pytest.raises(ValueError):
            execute(s, personal())
        for layer in ("user", " user ", " identity "):
            with pytest.raises(ValueError):
                agent(s, 1, personal(layer=layer))
        assert not list(s.get("remember"))


def test_old_personal_records_cannot_be_retired_by_import():
    with database() as s:
        setup(s, ["A"])
        old = s.put(
            "remember",
            "time",
            role=1,
            shared=False,
            layer="user",
            scope="term",
            fact="30 minutes",
            until=(s.now + timedelta(days=7)).isoformat(),
        )
        with pytest.raises(ValueError):
            execute(s, dict(op="retire", key="time", role=1, replaces=old["id"], why="model"))
        assert not list(s.get("retire"))
        assert not state(s)["memories"]


def projects(s):
    setup(s, ["A", "B"])
    for key in ("x", "y"):
        execute(s, dict(op="project", key=key, role=1, title=key, version="v1", goal="test"))
    return dict(
        op="budget",
        key="x",
        expected=s.last("project", "x")["id"],
        previous=0,
        source="这个项目每天安排半小时",
        minutes=30,
        days=7,
    )


def preview(owner, s, change):
    out = owner.action(s, "demo", dict(op="owner_preview", change=change))
    return dict(op="owner_confirm", permit=out["permit"], change=change), out["view"]


def test_no_authority_from_text_members_or_imports(tmp_path):
    owner = OwnerChanges()
    with database() as s:
        change = projects(s)
        for kind in ("note", "proposal", "question", "evidence", "decision"):
            execute(
                s,
                dict(
                    op="note",
                    key="x",
                    role=1,
                    expected=change["expected"],
                    kind=kind,
                    message=json.dumps(personal()),
                ),
            )
        for extra in (
            dict(evidence=1),
            dict(intent="confirmed"),
            dict(role=2),
            dict(minutes=True),
            dict(minutes=0),
            dict(minutes=1441),
            dict(days=0),
        ):
            with pytest.raises(ValueError):
                preview(owner, s, change | extra)
        confirm, _ = preview(owner, s, change)
        for d in [
            change,
            dict(op="owner_preview", change=change),
            confirm,
            dict(op="owner_cancel", permit=confirm["permit"]),
            dict(op="budget_view", key="x", expected=change["expected"]),
        ]:
            with pytest.raises(ValueError):
                execute(s, d)
            with pytest.raises(ValueError):
                agent(s, 1, d)
        assert not list(s.get("remember"))
        export_file(s, tmp_path / "copy")
    with database() as s:
        restore_file(s, tmp_path / "copy")
        with pytest.raises(ValueError):
            OwnerChanges().action(s, "demo", confirm)
        assert not list(s.get("remember"))


def test_cancel_expiry_tampering_and_restart(monkeypatch):
    owner = OwnerChanges()
    with database() as s:
        change = projects(s)
        before = s.conn.total_changes
        confirm, _ = preview(owner, s, change)
        owner.action(s, "demo", dict(op="owner_cancel", permit=confirm["permit"]))
        with pytest.raises(ValueError):
            owner.action(s, "demo", confirm)
        for extra in (
            dict(key="y", expected=s.last("project", "y")["id"]),
            dict(minutes=20),
            dict(days=30),
            dict(source="changed"),
        ):
            confirm, _ = preview(owner, s, change)
            with pytest.raises(ValueError):
                owner.action(s, "demo", dict(confirm, change=change | extra))
        confirm, _ = preview(owner, s, change)
        with pytest.raises(ValueError):
            owner.action(s, "personal", confirm)
        confirm, _ = preview(owner, s, change)
        with pytest.raises(ValueError):
            OwnerChanges().action(s, "demo", confirm)
        s.now += timedelta(seconds=TTL)
        with pytest.raises(ValueError):
            owner.action(s, "demo", confirm)
        monkeypatch.setattr("nivri.owner.time.monotonic", lambda: 1)
        confirm, _ = preview(owner, s, change)
        monkeypatch.setattr("nivri.owner.time.monotonic", lambda: 1 + TTL)
        with pytest.raises(ValueError):
            owner.action(s, "demo", confirm)
        assert s.conn.total_changes == before


def test_recheck_project_and_member_revisions():
    owner = OwnerChanges()
    with database() as s:
        change = projects(s)
        confirm, _ = preview(owner, s, change)
        execute(
            s,
            dict(
                op="member",
                role=1,
                lens=1,
                name="A",
                why="new mission",
                authority="test",
                expected=s.last("member", "1")["id"],
            ),
        )
        with pytest.raises(ValueError):
            owner.action(s, "demo", confirm)
        confirm, _ = preview(owner, s, change)
        execute(
            s,
            dict(
                op="advance",
                role=1,
                key="x",
                stage=0,
                expected=change["expected"],
                version="v2",
                reason="redo",
                proof="sample",
            ),
        )
        with pytest.raises(ValueError):
            owner.action(s, "demo", confirm)
        assert not list(s.get("remember"))


def test_old_preview_cannot_revive_a_withdrawn_setting():
    owner = OwnerChanges()
    with database() as s:
        change = projects(s)
        abandoned, _ = preview(owner, s, change)
        permit, _ = preview(owner, s, change)
        owner.action(s, "personal", dict(op="owner_cancel", permit=permit["permit"]))
        record = owner.action(s, "demo", permit)
        stop = dict(
            op="budget_stop", key="x", expected=change["expected"], previous=record["id"], why="暂停"
        )
        owner.action(s, "demo", preview(owner, s, stop)[0])
        with pytest.raises(ValueError):
            owner.action(s, "demo", abandoned)
        assert not execute(s, dict(op="context", role=1, project="x"))["active"]


def test_correct_stop_and_expire_in_one_project(tmp_path):
    now = utc()
    owner = OwnerChanges()
    with database(now=now) as s:
        change = projects(s)
        confirm, view = preview(owner, s, change)
        assert not view["before"] and view["after"]["source"] == change["source"]
        assert not list(s.get("remember"))
        s.now += timedelta(minutes=1)
        first = owner.action(s, "demo", confirm)
        with pytest.raises(ValueError):
            owner.action(s, "demo", confirm)
        row = s.last("remember", first["key"])
        assert row["until"] == view["after"]["until"]
        assert row["project_id"] == change["expected"] and row["version"] == "v1"
        assert not state(s)["memories"]
        assert not agent(s, 1, dict(op="context"))["active"]
        assert not agent(s, 1, dict(op="context", project="y"))["active"]
        assert not agent(s, 2, dict(op="context", project="x"))["active"]
        assert not agent(s, 1, dict(op="recall", project="y"))["usable"]
        assert agent(s, 1, dict(op="context", project="x"))["active"][0]["id"] == first["id"]
        with pytest.raises(ValueError):
            execute(
                s,
                dict(
                    op="reuse",
                    key=first["key"],
                    role=1,
                    entry=row["id"],
                    version="v1",
                    target="y",
                    proof="test",
                ),
            )
        with pytest.raises(ValueError):
            preview(owner, s, personal(key=first["key"], replaces=first["id"], why="override"))
        updated = dict(change, source="改成二十分钟", minutes=20, previous=first["id"])
        confirm, view = preview(owner, s, updated)
        assert view["before"]["minutes"] == 30 and view["after"]["minutes"] == 20
        second = owner.action(s, "demo", confirm)
        export_file(s, tmp_path / "backup")
    with database(now=now + timedelta(days=8)) as s:
        restore_file(s, tmp_path / "backup")
        read = dict(op="recall", role=1, project="x", history=True)
        facts = execute(s, read)
        assert not facts["usable"] and facts["verify"][0]["replaces"] == first["id"]
        assert facts["archive"][0]["id"] == first["id"]
        tick(s)
        subject = f"memory.{second['id']}"
        assert any(row["subject"] == subject for row in state(s)["pending"])
        stop = dict(
            op="budget_stop",
            key="x",
            expected=change["expected"],
            previous=second["id"],
            why="项目暂停",
        )
        confirm, view = preview(owner, s, stop)
        assert view["before"]["state"] == "recheck" and view["after"] is None
        owner.action(s, "demo", confirm)
        assert len(execute(s, read)["archive"]) == 2
        assert not execute(s, read)["verify"]
        assert not any(row["subject"] == subject for row in state(s)["pending"])
        closed = next(row for row in state(s)["archive"] if row["subject"] == subject)
        assert closed["closed_by"] == s.last("retire", second["key"])["id"]
        assert "项目暂停" not in json.dumps(closed, ensure_ascii=False)


def test_concurrent_corrections_across_two_servers(tmp_path):
    path = tmp_path / "demo.sqlite3"
    with database(path) as s:
        change = projects(s)
        first, second = OwnerChanges(), OwnerChanges()
        record = first.action(s, "demo", preview(first, s, change)[0])
        jobs = [
            (owner, preview(owner, s, dict(change, previous=record["id"], minutes=n))[0])
            for owner, n in [(first, 20), (second, 10)]
        ]

    def run(job):
        owner, confirm = job
        try:
            with database(path) as s:
                owner.action(s, "demo", confirm)
                return True
        except ValueError as e:
            assert "时间记录已更新" in str(e)
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(run, jobs)) == [False, True]
    with database(path) as s:
        assert len(list(s.get("retire"))) == 1
        assert len(list(s.get("remember"))) == 2


def test_private_legacy_record_with_the_new_key_remains_manageable():
    owner = OwnerChanges()
    with database() as s:
        change = projects(s)
        old = s.put(
            "remember",
            "daily-minutes",
            layer="user",
            scope="项目 x",
            role=1,
            fact="legacy",
            source="sample",
            shared=False,
            until=(s.now + timedelta(days=7)).isoformat(),
        )
        budget = owner.action(s, "demo", preview(owner, s, change)[0])
        scoped = agent(s, 1, dict(op="context", project="x"))["active"]
        assert [row["id"] for row in scoped] == [old["id"], budget["id"]]
        query = dict(op="owner_list", role=1)
        assert [r["id"] for r in owner.action(s, "demo", query)] == [old["id"]]
        assert not owner.action(s, "demo", dict(query, role=2))
        with pytest.raises(ValueError):
            agent(s, 1, query)
        stop = dict(
            op="retire", role=1, key=old["key"], replaces=old["id"], intent="confirmed", why="outdated"
        )
        owner.action(s, "demo", preview(owner, s, stop)[0])
        assert owner.action(s, "demo", query)[0]["state"] == "archived"
        with pytest.raises(ValueError):
            preview(owner, s, dict(stop, replaces=budget["id"]))


def test_only_local_ui_may_confirm_personal_changes(tmp_path):
    asyncio.run(check_web(tmp_path))


async def check_web(tmp_path):
    url = "http://127.0.0.1:7316"
    transport = httpx.ASGITransport(app=app_for(tmp_path))
    async with httpx.AsyncClient(transport=transport, base_url=url) as c:
        route = "/api/demo"
        doc = (await c.get(route)).json()
        request = dict(op="owner_preview", change=personal())
        assert (await c.post(route, json=request)).status_code == 403
        c.headers.update({"origin": url, "x-nivri": doc["token"]})
        assert (await c.post(route, json=personal())).status_code == 422
        pre = (await c.post(route, json=request)).json()["result"]
        submit = dict(request, op="owner_confirm", permit=pre["permit"])
        assert (
            await c.post(route, headers={"origin": "https://example.org"}, json=submit)
        ).status_code == 403
        response = (await c.post(route, json=submit)).json()
        assert response["state"]["memories"] == doc["state"]["memories"]
        assert (await c.post(route, json=submit)).status_code == 422
        stop = dict(
            op="retire",
            key="time",
            role=1,
            replaces=response["result"]["id"],
            intent="confirmed",
            why="correction",
        )
        assert (await c.post(route, json=stop)).status_code == 422
        previewed = (await c.post(route, json=dict(request, change=stop))).json()["result"]
        assert previewed["view"]["before"]["fact"] == "30 minutes"
        assert (
            await c.post(route, json=dict(submit, change=stop, permit=previewed["permit"]))
        ).status_code == 200


def test_daily_time_needs_confirmation_for_a_different_release():
    from nivri.references import choices

    owner = OwnerChanges()
    with database() as s:
        setup(s, ["A", "B"])

        def run(op, **fields):
            return execute(s, dict(op=op, role=1, key="release", **fields))

        run("project", title="Release preparation", version="3.13.0", goal="Review schedule")

        def latest():
            return dict(key="release", expected=s.last("project", "release")["id"])

        def change(previous, minutes):
            request = dict(
                op="budget",
                **latest(),
                previous=previous,
                source=f"每天 {minutes} 分钟",
                minutes=minutes,
                days=7,
            )
            return owner.action(s, "demo", preview(owner, s, request)[0])["id"]

        def advance(version, proof):
            run(
                "advance",
                stage=0,
                expected=latest()["expected"],
                version=version,
                reason="check schedule",
                proof=proof,
            )

        old = change(0, 30)
        advance("3.13.0", "PEP 719")
        read = dict(project="release")
        assert agent(s, 1, dict(op="context", **read))["active"][0]["id"] == old
        plan = dict(op="plan", role=1, kind="project", **read)
        assert execute(s, plan)["available_minutes"] == 30
        advance("3.14.0", "PEP 745")
        assert "available_minutes" not in execute(s, plan)
        assert not choices(s, 1, s.last("project", "release"))
        context = agent(s, 1, dict(op="context", **read))
        assert not context["active"] and context["verify"] == [old]
        recall = agent(s, 1, dict(op="recall", **read))
        assert not recall["usable"] and recall["verify"][0]["id"] == old
        budget = owner.action(s, "demo", dict(op="budget_view", **latest()))
        assert budget["current"]["state"] == "recheck"
        assert budget["current"]["version"] == "3.13.0"
        assert not list(s.get("retire"))
        new = change(old, 15)
        assert agent(s, 1, dict(op="context", **read))["active"][0]["id"] == new
        assert s.last("retire", "daily-minutes")["target"] == old
        assert execute(s, plan)["available_minutes"] == 15
        assert [m["id"] for m in choices(s, 1, s.last("project", "release"))] == [new]
        advance("3.13.0", "return to previous release")
        assert "available_minutes" not in execute(s, plan)
        assert not agent(s, 1, dict(op="context", **read))["active"]


def test_return_to_stable_needs_a_fresh_time_confirmation(tmp_path):
    from nivri.references import choices

    owner = OwnerChanges()
    plan = dict(op="plan", role=1, kind="project", project="package")
    with database() as s:
        setup(s, ["A"])
        p = execute(
            s,
            dict(
                op="project",
                key="package",
                role=1,
                title="distribution",
                version="stable",
                goal="review",
            ),
        )
        initial = dict(
            op="budget",
            key="package",
            expected=p["id"],
            previous=0,
            minutes=23,
            days=7,
            source="daily 23",
        )
        old = owner.action(s, "demo", preview(owner, s, initial)[0])["id"]
        for version, proof in [("stable", "bookworm"), ("testing", "candidate"), ("stable", "trixie")]:
            p = execute(
                s,
                dict(
                    op="advance",
                    stage=0,
                    key="package",
                    role=1,
                    expected=p["id"],
                    version=version,
                    proof=proof,
                    reason="verify alias",
                ),
            )
            if proof == "bookworm":
                assert execute(s, plan)["available_minutes"] == 23
        export_file(s, tmp_path / "archive")
    with database() as s:
        restore_file(s, tmp_path / "archive")
        assert "available_minutes" not in execute(s, plan)
        assert not choices(s, 1, s.last("project", "package"))
        assert agent(s, 1, dict(op="context", project="package"))["verify"] == [old]
        view = owner.action(s, "demo", dict(op="budget_view", key="package", expected=p["id"]))
        assert view["current"]["state"] == "recheck" and view["current"]["version_returned"]
        assert not list(s.get("retire"))
        change = dict(initial, expected=p["id"], previous=old, minutes=11, source="daily 11")
        owner.action(s, "demo", preview(owner, s, change)[0])
        assert execute(s, plan)["available_minutes"] == 11
