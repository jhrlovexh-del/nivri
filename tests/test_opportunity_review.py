"""Opportunity cost is measured up to a verified sign-off, never to the first reply."""

from datetime import UTC, datetime, timedelta

import pytest
from test_document_trace import modify
from test_handoff import complete, confirm
from test_project_study import add, batch

from nivri.connect import agent
from nivri.service import execute
from nivri.store import database, encode
from nivri.team import setup

START = datetime(2026, 1, 1, tzinfo=UTC)


def advance(s, key, stage, **extra):
    p = s.last("project", key)
    return execute(
        s,
        dict(
            dict(
                op="advance",
                key=key,
                role=p["owner"],
                expected=p["id"],
                version="v1",
                stage=stage,
                proof="原件位置",
                reason="退回",
                value="核算",
                alternative="手算",
                displaced="补实验报告",
                cost="两次请求",
                minutes=60,
                stop="超时",
                test="原题复算",
                why_now="交付",
                salvage="用例",
                selfcheck="相加",
                failure_case="反例",
                assumption="独立",
                unknowns="遗漏",
                artifact="文件",
            ),
            **extra,
        ),
    )


def open_case(s, key="demo", *, goal="核算", displaced="补实验报告", **changes):
    execute(s, dict(op="project", role=1, key=key, title="评估", goal=goal, version="v1"))
    proposal = advance(s, key, 1, displaced=displaced)
    choices = [
        dict(method=m, quality=q, minutes=t, cents=c, feasible=f)
        for m, q, t, c, f in (
            ("手算", 91, 30, 100, True),
            ("复制", 50, 1, 0, True),
            ("另购", 95, 20, 150, True),
            ("缺许可", 93, 5, 0, False),
            ("来不及", 99, 80, 0, True),
        )
    ]
    return dict(
        dict(
            op="opportunity_plan",
            key=key,
            expected=proposal["id"],
            method="团队",
            floor=90,
            currency="CNY",
            choices=choices,
        ),
        **changes,
    )


def evaluate(s, key, grade, result="pass", role=3):
    p = s.last("project", key)
    cmd = dict(
        op="review",
        key=key,
        role=role,
        expected=p["id"],
        version=p["version"],
        result=result,
        claim="数据",
        counterexample="换序",
        proof="复核原件",
    )
    if grade is not None:
        cmd["assessment"] = grade
    return execute(s, cmd)


def sign(s, key, *, seconds=1380, quality=93, severe=0, reviewer=3, assessed=True):
    start = s.now
    for i in (2, 3, 4, 5):
        advance(s, key, i)
    s.now = start + timedelta(seconds=seconds)
    grade = dict(quality=quality, severe=severe) if assessed else None
    evaluate(s, key, grade, role=reviewer)
    return advance(s, key, 6)["id"]


def ledger(delivery, payment=None):
    return dict(
        delivery=delivery,
        source="记录表第8行",
        member=[[1, 0, 600], [2, 300, 900]],
        human=[[200, 260], [1250, 1370]],
        wait=[[1, 180], [30, 210]],
        rework=[[900, 1380]],
        maintenance=[],
        payment=payment,
    )


def query(s, key="demo", **extra):
    return execute(
        s, dict(op="opportunity_review", key=key, expected=s.last("project", key)["id"], **extra)
    )


def test_two_concurrent_requests_and_rework_to_first_delivery():
    with database(now=START) as s:
        setup(s, ["A", "B", "C"])
        plan = execute(s, open_case(s))
        delivered = sign(s, "demo")
        before = s.conn.total_changes
        result = query(s, ledger=ledger(delivered))
        assert result["plan"] == plan["id"] and result["delivery"] == delivered
        assert result["cheapest"]["method"] == "手算" and result["displaced"] == "补实验报告"
        assert result["first_qualified_seconds"] == result["elapsed_seconds"] == 23 * 60
        assert result["qualified"] and result["assessment"] == dict(quality=93, severe=0)
        totals = result["costs"]
        assert (totals["covered_seconds"], totals["member_seconds"]) == (15 * 60, 20 * 60)
        assert (totals["human_seconds"], totals["wait_seconds"]) == (180, 209)
        assert (totals["rework_seconds"], totals["maintenance_seconds"]) == (480, 0)
        assert totals["paid_cents"] is None and result["net_savings"] is None
        assert not result["field_evidence"] and s.conn.total_changes == before
        assert "记录表" not in encode(result) and "复核原件" not in encode(result)


def test_only_a_predeclared_feasible_lowest_cost_option_is_valid():
    with database(now=START) as s:
        setup(s, ["A", "B", "C"])
        plan = open_case(s)

        def edit(**extra):
            rows = plan["choices"]
            return dict(plan, choices=[*rows[:2], dict(rows[2], **extra), *rows[3:]])

        before = s.conn.total_changes
        for bad in [
            edit(cents=99),
            edit(cents=100, minutes=25),
            edit(method="手 算"),
            edit(method="团 队"),
            edit(feasible=1),
            edit(cents=False),
            dict(plan, floor=95),
            dict(plan, expected=True),
            dict(plan, choices=[]),
            dict(plan, currency="usd"),
        ]:
            with pytest.raises(ValueError):
                execute(s, bad)
        with pytest.raises(ValueError):
            agent(s, 1, plan)
        assert s.conn.total_changes == before
        execute(s, plan)
        with pytest.raises(ValueError):
            execute(s, plan)
        assert query(s)["status"] == "pending"
        advance(s, "demo", 2)
        with pytest.raises(ValueError):
            execute(s, dict(plan, expected=s.last("project", "demo")["id"]))


def test_legacy_or_already_started_project_cannot_gain_a_retrospective_plan():
    with database(now=START) as s:
        setup(s, ["A", "B", "C"])
        plan = open_case(s)
        s.put("mission", "demo", project_id=plan["expected"])
        with pytest.raises(ValueError):
            execute(s, plan)
        sign(s, "demo", assessed=False)
        r = query(s)
        assert r["status"] == "unplanned" and r["net_savings"] is None
        assert r["costs"]["human_seconds"] is None
        with pytest.raises(ValueError):
            agent(
                s,
                2,
                dict(op="opportunity_review", key="demo", expected=s.last("project", "demo")["id"]),
            )


@pytest.mark.parametrize(
    "changes,expected", [({"assessed": False}, None), ({"quality": 89}, False), ({"severe": 1}, False)]
)
def test_acceptance_does_not_imply_quality_or_savings(changes, expected):
    with database(now=START) as s:
        setup(s, ["A", "B", "C"])
        execute(s, open_case(s))
        delivery = sign(s, "demo", **changes)
        data = ledger(delivery, dict(currency="CNY", cents=0, bill="已核对零账单"))
        data["human"] = None
        s.now += timedelta(seconds=200)
        data["maintenance"] = [[1380, 1460]]
        result = query(s, ledger=data)
        assert result["elapsed_seconds"] == 1380 and result["first_qualified_seconds"] is None
        assert result["qualified"] is expected and result["net_savings"] is None
        assert result["costs"]["paid_cents"] == 0 and result["costs"]["human_seconds"] is None
        assert result["costs"]["maintenance_seconds"] == 80


def test_declined_review_is_part_of_wall_time_and_reopen_invalidates_first_sign_off():
    with database(now=START) as s:
        setup(s, ["A", "B", "C"])
        execute(s, open_case(s))
        for i in (2, 3, 4, 5):
            advance(s, "demo", i)
        s.now += timedelta(minutes=15)
        for role, grade in ((1, dict(quality=98, severe=0)), (3, dict(quality=99, severe=False))):
            with pytest.raises(ValueError):
                evaluate(s, "demo", grade, role=role)
        evaluate(s, "demo", dict(quality=60, severe=1), result="fail")
        advance(s, "demo", 4)
        advance(s, "demo", 5)
        s.now += timedelta(minutes=8)
        evaluate(s, "demo", dict(quality=91, severe=0))
        first = advance(s, "demo", 6)["id"]
        assert query(s)["first_qualified_seconds"] == 1380
        advance(s, "demo", 4)
        assert query(s)["status"] == "withdrawn"
        with pytest.raises(ValueError):
            query(s, ledger=ledger(first))


def test_declaring_the_reviewer_as_a_primary_worker_is_a_conflict():
    with database(now=START) as s:
        setup(s, ["A", "B", "C"])
        execute(s, open_case(s))
        delivery = sign(s, "demo")
        data = dict(ledger(delivery), member=[[3, 0, 600]])
        with pytest.raises(ValueError):
            query(s, ledger=data)


@pytest.mark.parametrize("activity", ["practice", "study", "run", "work_order"])
def test_late_registration_after_native_project_work_is_refused(activity):
    with database(now=START) as s:
        setup(s, ["A", "B", "C"])
        plan = open_case(s)
        if activity == "practice":
            execute(
                s,
                dict(
                    op="practice",
                    role=1,
                    key="复算",
                    project="demo",
                    level=2,
                    actor="human",
                    exercise="推导",
                    proof="底稿",
                    help="none",
                    method="求和",
                    bottleneck="极限",
                ),
            )
        elif activity == "study":
            add(s, batch(12))
            assert s.last("study", "demo")
        else:
            s.put(activity, "request", project="demo", project_id=plan["expected"], role=3)
        with pytest.raises(ValueError):
            execute(s, plan)


def test_native_worker_cannot_self_assess_even_without_a_cost_ledger():
    with database(now=START) as s:
        setup(s, ["A", "B", "C"])
        execute(s, open_case(s))
        for stage in (2, 3, 4):
            project = advance(s, "demo", stage)
        note = execute(
            s,
            dict(
                op="note", role=3, key="demo", expected=project["id"], kind="request", message="请推导"
            ),
        )
        job = confirm(
            s, dict(op="handoff", key="demo", expected=project["id"], note=note["id"], memory_ids=[])
        )
        complete(s, job["id"], n=3)
        advance(s, "demo", 5)
        with pytest.raises(ValueError):
            evaluate(s, "demo", dict(quality=99, severe=0), role=3)
        evaluate(s, "demo", dict(quality=93, severe=0), role=2)
        advance(s, "demo", 6)
        assert query(s)["qualified"]


@pytest.mark.parametrize("bill", ["无账单", "暂无凭据", "unknown", "N/A"])
def test_missing_bill_cannot_claim_zero_spent(bill):
    with database(now=START) as s:
        setup(s, ["A", "B", "C"])
        execute(s, open_case(s))
        delivery = sign(s, "demo")
        with pytest.raises(ValueError):
            query(s, ledger=ledger(delivery, dict(currency="CNY", cents=0, bill=bill)))


def test_unbound_payment_or_wrong_clock_is_rejected():
    with database(now=START) as s:
        setup(s, ["A", "B", "C"])
        execute(s, open_case(s))
        first = sign(s, "demo")
        valid = ledger(first)
        for changes in [
            dict(delivery=first + 1),
            dict(source=" "),
            dict(member=[[True, 0, 20]]),
            dict(member=[[1, 0, 400], [1, 300, 800]]),
            dict(member=[[4, 0, 200]]),
            dict(rework=[[600, 599]]),
            dict(maintenance=[[1380, 1400]]),
            dict(human=[[-1, 12]]),
            dict(wait=[[1, 1381]]),
            dict(payment=dict(currency="USD", cents=1, bill="账单")),
            dict(payment=dict(currency="CNY", cents=False, bill="账单")),
            dict(payment=dict(cents=0)),
        ]:
            with pytest.raises(ValueError):
                query(s, ledger=dict(valid, **changes))


@pytest.mark.parametrize(
    "kind,field,value",
    [
        ("proposal", "displaced", "改了计划"),
        ("delivery", "previous", 1),
        ("delivery", "artifact", "第二份文件"),
        ("delivery", "proof", ""),
        ("delivery", "selfcheck", "事后补写"),
        ("review", "role", 1),
        ("review", "round", 2),
        ("review", "result", "fail"),
        ("review", "assessment", {"quality": 100, "severe": 0}),
        ("plan", "floor", 89),
    ],
)
def test_edited_or_unrelated_source_cannot_prove_first_delivery(tmp_path, kind, field, value):
    db = tmp_path / "fixture.db"
    with database(db, now=START) as s:
        setup(s, ["A", "B", "C"])
        execute(s, open_case(s))
        sign(s, "demo")
        event = query(s)[kind]
    modify(db, event, lambda r: r.update({field: value}))
    with database(db, now=START + timedelta(minutes=30)) as s:
        with pytest.raises(ValueError):
            query(s)
