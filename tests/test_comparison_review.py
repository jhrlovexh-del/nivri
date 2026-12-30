"""The registered reviewer and the actual review round must agree before delivery."""

import asyncio

import httpx
import pytest
from test_document_trace import modify
from test_handoff import complete, confirm
from test_net_benefit import review as compare
from test_opportunity_review import advance, evaluate, open_case
from test_outcome_project import next_item, register, start
from test_outcome_review import run
from test_outcome_shelf import URL, app_for

from nivri.service import execute, state
from nivri.store import database
from nivri.team import member, setup


def prepare(s, *, mismatch=False):
    # A's normal preference is C. The batch deliberately names B instead.
    plan, cmd = register(s, reviewer=2)
    if mismatch:
        execute(s, open_case(s, "a0", goal="独立案例0", method="团队"))
    else:
        start(s, cmd)
    for stage in (2, 3, 4):
        advance(s, "a0", stage)
    return plan, cmd


def panel(s):
    (p,) = state(s)["projects"]
    return p["comparison_review"]


def requests(s):
    return [r["role"] for r in s.get("signal") if r.get("origin") == "review_request"]


def replace(s, role):
    m = member(s, role)
    execute(
        s,
        dict(
            op="member", role=role, expected=m["id"], name=f"换任{role}", authority="本人", why="合成"
        ),
    )


def participate(s):
    project = s.last("project", "a0")
    target = dict(key="a0", expected=project["id"])
    note = execute(s, dict(op="note", role=2, kind="request", message="请推导", **target))
    job = confirm(s, dict(op="handoff", note=note["id"], memory_ids=[], **target))
    complete(s, job["id"], n=2)


def opinion(probe, previous=0, result="pass", **grade):
    return dict(
        op="review",
        key="a0",
        expected=probe["id"],
        expected_review=previous,
        version="v1",
        role=2,
        claim="逐项核对",
        counterexample="交换顺序",
        proof="回件01",
        result=result,
        **grade,
    )


def deliver(probe, previous):
    return dict(
        op="advance",
        key="a0",
        role=1,
        expected=probe["id"],
        version="v1",
        stage=6,
        proof="签收依据",
        expected_review=previous,
    )


def post(home, *commands, status=200, space="personal"):
    def snapshot():
        with database(home / f"{space}.sqlite3") as s:
            return list(s.conn.execute("select * from entries order by id"))

    async def check():
        url = f"/api/{space}"
        transport = httpx.ASGITransport(app=app_for(home))
        async with httpx.AsyncClient(transport=transport, base_url=URL) as client:
            auth = (await client.get(url)).json()["token"]
            client.headers.update({"origin": URL, "x-nivri": auth})
            if status == 422:
                before = snapshot()
            for d in commands:
                response = await client.post(url, json=d)
                assert response.status_code == status, (d, response.json().get("error"))
            if status == 422:
                assert snapshot() == before
            else:
                return response.json()["result"]

    return asyncio.run(check())


def test_registered_reviewer_gets_the_only_request_and_caps_still_apply():
    with database() as s:
        plan, _ = prepare(s)
        assert panel(s)["blocked"]
        probe = advance(s, "a0", 5)
        assert probe["route"]["candidates"] == [2] and requests(s) == [2]
        owner, seat = plan["seats"]
        assert panel(s) == dict(
            role=2,
            seat=seat,
            name="B",
            owner_seat=owner,
            owner_name="A",
            floor=90,
            previous=0,
            blocked="",
        )
        cmd = dict(op="next_step", key="a0", expected=probe["id"])
        step = execute(s, cmd)
        assert not step["launch"] and [m["role"] for m in step["reviewers"]] == [2]
        for cap in (
            dict(max_reviewers=0),
            dict(max_minutes=1, review_minutes=2),
            dict(max_cost_milli=0, review_cost_milli=1),
        ):
            limited = execute(s, dict(cmd, **cap))
            assert limited["action"] == "blocked" and not limited.get("reviewers")
        assert not list(s.get("handoff"))


@pytest.mark.parametrize("conflict", ["executed", "method", 1, 2])
def test_no_fallback_to_another_member_when_review_is_blocked(tmp_path, conflict):
    with database(tmp_path / "personal.sqlite3") as s:
        prepare(s, mismatch=conflict == "method")
        if conflict == "executed":
            participate(s)
        elif conflict != "method":
            replace(s, conflict)
        probe = advance(s, "a0", 5)
        assert not probe["route"]["candidates"] and not requests(s)
        assert panel(s)["blocked"]
        advice = execute(s, dict(op="next_step", key="a0", expected=probe["id"]))
        assert not advice.get("reviewers") and not advice["launch"]
    post(
        tmp_path, opinion(probe, ungraded=True), dict(opinion(probe, ungraded=True), role=3), status=422
    )


def test_http_requires_the_named_reviewer_exact_round_and_one_explicit_grading_choice(tmp_path):
    with database(tmp_path / "personal.sqlite3") as s:
        prepare(s)
        probe = advance(s, "a0", 5)
    d = opinion(probe, ungraded=True)
    grade = dict(quality=90, severe=0)
    bad = [
        dict(d, role=3),
        dict(d, role=1),
        dict(d, owner=2),
        dict(d, version="v2"),
        dict(d, expected_review=False),
        dict(d, ungraded=1),
        dict(d, ungraded=False),
        {k: v for k, v in d.items() if k != "expected_review"},
        opinion(probe),
        dict(d, assessment=grade),
        opinion(probe, result="unknown", assessment=grade),
    ]
    for change in (
        dict(quality=True),
        dict(quality=-1),
        dict(quality=101),
        dict(quality=90.0),
        dict(severe=False),
        dict(severe=-1),
        dict(severe=10**9 + 1),
        dict(extra=0),
    ):
        bad.append(opinion(probe, assessment=dict(grade, **change)))
    post(tmp_path, *bad, status=422)


def test_unknown_and_zero_are_distinct_and_rework_keeps_failed_evidence(tmp_path):
    path = tmp_path / "personal.sqlite3"
    with database(path) as s:
        plan, cmd = prepare(s)
        probe = advance(s, "a0", 5)
    first = post(tmp_path, opinion(probe, result="unknown", ungraded=True))["id"]
    with database(path) as s:
        assert panel(s)["previous"] == first and "assessment" not in s.by_id("review", first)
        with pytest.raises(ValueError):
            next_item(s, cmd)
    zero = dict(quality=0, severe=0)
    failed = post(tmp_path, opinion(probe, first, "fail", assessment=zero))["id"]
    post(tmp_path, deliver(probe, failed), status=422)
    with database(path) as s:
        assert s.by_id("review", failed)["assessment"] == zero
        assert next_item(s, cmd)["key"] == "b0"
        advance(s, "a0", 4)
        again = advance(s, "a0", 5)
        assert panel(s)["previous"] == 0
    post(tmp_path, opinion(probe, failed, ungraded=True), status=422)
    passed = post(tmp_path, opinion(again, assessment=dict(quality=100, severe=0)))["id"]
    post(tmp_path, deliver(again, passed))
    with database(path) as s:
        assert [r["id"] for r in s.get("review", "a0")] == [first, failed, passed]
        report = compare(s, plan)
        row = report["pairs"][0]["baseline"]
        assert row["failed_reviews"] == row["ungraded_reviews"] == 1
        assert row["quality"] == 100 and report["net_savings"] is None


def test_old_windows_cannot_overwrite_or_sign_an_unseen_pass_and_history_keeps_original_seats(tmp_path):
    path = tmp_path / "personal.sqlite3"
    with database(path) as s:
        plan, _ = prepare(s)
        probe = advance(s, "a0", 5)
    first = post(tmp_path, opinion(probe, ungraded=True))["id"]
    later = opinion(probe, first, assessment=dict(quality=98, severe=0))
    post(tmp_path, dict(later, expected_review=0), status=422)
    last = post(tmp_path, later)["id"]
    signed = deliver(probe, last)
    post(
        tmp_path,
        deliver(probe, first),
        {k: v for k, v in signed.items() if k != "expected_review"},
        status=422,
    )
    post(tmp_path, signed)
    with database(path) as s:
        assert s.last("project", "a0")["review_id"] == last
        assert "assessment" not in s.by_id("review", first)
        replace(s, 1)
        replace(s, 2)
        p = panel(s)
        assert (p["owner_name"], p["name"]) == ("A", "B") and p["blocked"]
        assert [p["owner_seat"], p["seat"]] == plan["seats"]
        assert compare(s, plan)["pairs"][0]["baseline"]["quality"] == 98
    post(tmp_path, opinion(probe, last, ungraded=True), status=422)


@pytest.mark.parametrize("late", ["execution", "replacement", "wrong_cli_review"])
def test_delivery_rechecks_work_and_identity_even_after_a_pass(tmp_path, late):
    path = tmp_path / "personal.sqlite3"
    with database(path) as s:
        plan, _ = prepare(s)
        probe = advance(s, "a0", 5)
        role = 3 if late == "wrong_cli_review" else 2
        passed = evaluate(s, "a0", dict(quality=91, severe=0), role=role)["id"]
        if late == "execution":
            participate(s)
        elif late == "replacement":
            replace(s, 2)
    post(tmp_path, deliver(probe, passed), status=422)
    if late == "wrong_cli_review":
        with database(path) as s:
            advance(s, "a0", 6)
            assert compare(s, plan)["pairs"][0]["baseline"]["status"] == "mismatch"


def test_old_cli_ungraded_delivery_does_not_gain_a_score_or_a_new_reviewer():
    with database() as s:
        plan, _ = register(s, reviewer=2)
        run(s, "a0", reviewer=2, assessed=False)
        replace(s, 2)
        assert panel(s)["name"] == "B" and panel(s)["blocked"]
        row = compare(s, plan)["pairs"][0]["baseline"]
        assert row["status"] == "ungraded" and row["quality"] is None and row["severe"] is None


def read_only_case(tmp_path, space):
    if space == "release":
        (tmp_path / "work").mkdir()
        (tmp_path / "work" / ".release-workspace").touch()
        space = "personal"
    with database(tmp_path / f"{space}.sqlite3") as s:
        prepare(s)
        probe = advance(s, "a0", 5)
        passed = evaluate(s, "a0", None, role=2)["id"]
    return space, probe, passed


@pytest.mark.parametrize("space", ["demo", "release"])
def test_read_only_surfaces_reject_review_and_delivery_even_with_matching_records(tmp_path, space):
    space, probe, passed = read_only_case(tmp_path, space)
    post(
        tmp_path, opinion(probe, passed, ungraded=True), deliver(probe, passed), status=422, space=space
    )


@pytest.mark.parametrize("space", ["demo", "release"])
def test_nonpersonal_views_do_not_expose_frozen_review_fields_even_in_state_result(tmp_path, space):
    space, _, _ = read_only_case(tmp_path, space)

    async def check():
        transport = httpx.ASGITransport(app=app_for(tmp_path))
        async with httpx.AsyncClient(transport=transport, base_url=URL) as client:
            url = f"/api/{space}"
            initial = await client.get(url)
            assert initial.status_code == 200
            client.headers.update({"origin": URL, "x-nivri": initial.json()["token"]})
            repeated = await client.post(url, json=dict(op="state"))
            assert repeated.status_code == 200
            for data in (initial.json()["state"], repeated.json()["state"], repeated.json()["result"]):
                (project,) = data["projects"]
                assert project["key"] == "a0"
                if "comparison_review" in project:
                    panel = project["comparison_review"]
                    assert set(panel) == {"blocked"} and panel["blocked"].strip()

    asyncio.run(check())


def legacy_commands(s, key):
    execute(s, dict(op="project", key=key, role=1, goal="普通", title="复核", version="v1"))
    for stage in range(1, 6):
        probe = advance(s, key, stage)
    d = dict(opinion(probe), key=key, role=3)
    final = dict(deliver(probe, 0), key=key)
    del d["expected_review"], final["expected_review"]
    return probe, d, final


def test_ordinary_project_keeps_normal_routing_and_legacy_http_fields(tmp_path):
    with database(tmp_path / "personal.sqlite3") as s:
        setup(s, ["A", "B", "C", "D"])
        probe, d, final = legacy_commands(s, "a0")
        assert probe["route"]["candidates"] == requests(s) == [3]
        assert "comparison_review" not in state(s)["projects"][0]
    post(tmp_path, d, final)


@pytest.mark.parametrize("cases", [None, []])
def test_lost_case_list_does_not_downgrade_to_legacy_review_or_block_unrelated_work(tmp_path, cases):
    path = tmp_path / "personal.sqlite3"
    with database(path) as s:
        plan, _ = prepare(s)
        probe = advance(s, "a0", 5)
        evaluate(s, "a0", dict(quality=95, severe=0), role=2)
        _, ordinary, delivery = legacy_commands(s, "plain")
    modify(path, plan["id"], lambda row: row["controls"].update(cases=cases))
    old = dict(ordinary, key="a0", expected=probe["id"])
    old_delivery = dict(delivery, key="a0", expected=probe["id"])
    post(tmp_path, old, old_delivery, status=422)
    post(tmp_path, ordinary, delivery)
    with database(path) as s:
        assert s.last("project", "a0")["stage"] == 5
        assert s.last("project", "plain")["stage"] == 6


@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize("damage", ["basis", "missing", "material"])
def test_corrupt_batch_cannot_claim_an_unrelated_opportunity(tmp_path, before, damage):
    path = tmp_path / "personal.sqlite3"
    key = "separate"
    with database(path) as s:
        setup(s, ["A", "B", "C", "D"])
        if not before:
            plan, _ = register(s, reviewer=2)
        # Deliberately indistinguishable terms. Only the original list or the
        # project's first event, never the time of its opportunity, can exclude it.
        request = open_case(s, key, method="常规", goal="独立案例0")
        if before:
            plan, _ = register(s, reviewer=2)
        entry = execute(s, request)
        for stage in range(2, 6):
            probe = advance(s, key, stage)
        d = dict(opinion(probe), key=key, role=3)
        final = dict(deliver(probe, 0), key=key)
        del d["expected_review"], final["expected_review"]
    if before:
        # This record could predate the updated client.
        modify(path, entry["id"], lambda row: row.pop("standalone", None))

    def corrupt(row):
        if damage == "basis":
            row["basis"] = "broken"
        elif damage == "material":
            row["controls"]["cases"][0]["material"] = "已改"
        else:
            row["controls"]["cases"] = []

    modify(path, plan["id"], corrupt)
    post(tmp_path, d, final)
    with database(path) as s:
        assert "comparison_review" not in state(s)["projects"][0]
        assert s.last("project", key)["stage"] == 6


def test_copied_exclusion_cannot_turn_a_lost_case_into_a_standalone_opportunity(tmp_path):
    path = tmp_path / "personal.sqlite3"
    with database(path) as s:
        plan, _ = prepare(s)
        probe = advance(s, "a0", 5)
        original = s.last("opportunity_plan", "a0")
        execute(s, open_case(s, "other", method="常规", goal="独立案例0"))
        exclusion = s.last("opportunity_plan", "other")["standalone"]
    modify(path, original["id"], lambda row: row.update(standalone=exclusion))
    modify(path, plan["id"], lambda row: row["controls"].update(cases=[]))
    d = dict(opinion(probe), role=3)
    del d["expected_review"]
    post(tmp_path, d, status=422)


@pytest.mark.parametrize("damage", [dict(owner=4), dict(proof="")])
def test_delivery_must_recheck_the_underlying_pass_not_just_its_id(tmp_path, damage):
    path = tmp_path / "personal.sqlite3"
    with database(path) as s:
        prepare(s)
        probe = advance(s, "a0", 5)
        passed = evaluate(s, "a0", dict(quality=95, severe=0), role=2)["id"]
    modify(path, passed, lambda row: row.update(damage))
    post(tmp_path, deliver(probe, passed), status=422)


def test_disabled_binding_blocks_dispatch_but_preserves_manual_review_evidence(tmp_path):
    path = tmp_path / "personal.sqlite3"
    with database(path) as s:
        prepare(s)
        confirm(s, dict(op="binding", role=2, expected=member(s, 2)["id"], mode="off"))
        probe = advance(s, "a0", 5)
        assert not probe["route"]["candidates"] and not requests(s)
        advice = execute(s, dict(op="next_step", key="a0", expected=probe["id"]))
        assert advice["action"] == "blocked" and not advice.get("reviewers") and not advice["launch"]
        assert not panel(s)["blocked"]
    grade = dict(quality=95, severe=0)
    saved = post(tmp_path, opinion(probe, assessment=grade))
    with database(path) as s:
        row = s.by_id("review", saved["id"])
        assert row["role"] == 2 and row["assessment"] == grade
        assert s.last("binding", "2")["mode"] == "off" and not requests(s)
        assert not any(list(s.get(kind)) for kind in ("handoff", "work_order", "app_open", "run"))
