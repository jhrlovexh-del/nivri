"""One dated project artifact can have several independent uses, never extra copies."""

from datetime import UTC, datetime, timedelta

import pytest
from test_document_trace import modify
from test_opportunity_review import advance, evaluate, open_case

from nivri.connect import agent
from nivri.service import execute
from nivri.store import database, digest, encode
from nivri.team import setup

START = datetime(2026, 2, 22, 16, tzinfo=UTC)
END = START + timedelta(days=116)


def term(s, key="S1", start=START, end=END, goals=None):
    setup(s, ["A", "B", "C", "D", "E"])
    if goals is None:
        goals = [dict(project="sim", use=k, target="采用通信仿真报告") for k in ("course", "research")]
    return execute(
        s, dict(op="term_plan", key=key, start=start.isoformat(), end=end.isoformat(), goals=goals)
    )


def deliver(s, key="sim", url="https://example.org/one", version="v1"):
    if s.last("project", key):
        advance(s, key, 4, version=version)
    else:
        open_case(s, key)
        for i in (2, 3, 4):
            advance(s, key, i, version=version)
    advance(s, key, 5, artifact=url, version=version)
    evaluate(s, key, None)
    return advance(s, key, 6, version=version)["id"]


def route(s, key="sim", hours=2, **work):
    p = s.last("project", key)
    old = s.last("route_review", key)
    term_work = dict(
        source="无线仿真",
        location="归档A",
        sha256=digest("报告正文"),
        minutes=hours * 60,
        log="工时1",
        prior=0,
        change="",
        adopted={"course": "C1#7", "research": "R1#8"},
    )
    return dict(
        op="route_review",
        key=key,
        role=5,
        expected=p["id"],
        previous=old["id"] if old else 0,
        course="used",
        course_basis="课程实验第2节",
        research="used",
        research_basis="研究图3",
        engineering="possible",
        engineering_basis="测试尚缺",
        competition="unsuitable",
        competition_basis="已经截止",
        displaced="压缩选修课预习",
        next_check="下学期复查",
        term_work=dict(term_work, **work),
    )


def report(s, plan):
    return execute(s, dict(op="term_review", key=plan["key"], expected=plan["id"]))


def test_one_signed_artifact_two_accepted_uses_one_time_record():
    with database(now=START - timedelta(days=1)) as s:
        plan = term(s)
        s.now = START
        deliver(s)
        event = execute(s, route(s))
        s.now = END
        before = s.conn.total_changes
        r = report(s, plan)
        assert r["new_artifacts"] == 1 and r["adopted_uses"] == 2 and r["revisions"] == 0
        assert r["completion"] == [2, 2] and r["human_minutes"] == 120
        assert r["items"][0]["record"] == event["id"]
        assert r["items"][0]["displaced"] == "压缩选修课预习"
        assert r["items"][0]["adopted"] == ["course", "research"]
        assert r["goals"][0]["suggestion"] == "keep"
        assert not r["field_evidence"] and not r["applied"] and s.conn.total_changes == before
        assert "https://" not in encode(r) and "C1#7" not in encode(r)


def test_url_alias_and_identical_copy_do_not_raise_output_or_hours():
    with database(now=START - timedelta(days=2)) as s:
        plan = term(s)
        s.now = START
        for key in ("sim", "mirror"):
            deliver(s, key, url=f"https://example.org/{key}")
            execute(s, route(s, key))
        s.now = END
        r = report(s, plan)
        assert r["new_artifacts"] == 1 and r["adopted_uses"] == 2
        assert r["completion"] == [2, 2] and r["human_minutes"] == 120
        assert [row["kind"] for row in r["items"]] == ["new", "alias"]


def test_a_new_term_counts_only_the_revision_and_independently_adopted_use():
    with database(now=START - timedelta(days=1)) as s:
        first = term(s)
        next_end = END + timedelta(days=125)
        second = term(s, "S2", END, next_end)
        s.now = START + timedelta(hours=1)
        deliver(s)
        parent = execute(s, route(s))
        s.now = END
        old = report(s, first)
        deliver(s, version="v2", url="https://example.org/two")
        updated = route(
            s,
            hours=1,
            location="归档B",
            sha256=digest("报告新正文"),
            prior=parent["id"],
            change="追加衰落测试",
            log="工时2",
            adopted=dict(research="R2#3"),
        )
        execute(s, updated)
        assert report(s, second)["completion"] is None
        s.now = next_end
        assert report(s, first) == old
        r = report(s, second)
        assert r["new_artifacts"] == 0 and r["revisions"] == 1 and r["adopted_uses"] == 1
        assert r["human_minutes"] == 60 and r["completion"] == [1, 2]
        assert r["items"][0]["prior"] == parent["id"] and r["items"][0]["change"] == "追加衰落测试"


def test_unadopted_goals_reasons_actual_bounds_and_missing_minutes():
    with database(now=START - timedelta(days=7)) as s:
        goals = [dict(project="sim", use=k, target=k) for k in ("course", "engineering", "competition")]
        plan = term(s, goals=goals)
        s.now = START
        deliver(s)
        execute(s, route(s, adopted={}, minutes=None, log=None))
        s.now = END
        r = report(s, plan)
        assert r["completion"] == [0, 3] and r["human_minutes"] is None and r["adopted_uses"] == 0
        assert [g["suggestion"] for g in r["goals"]] == ["pending", "reduce", "stop"]
        assert r["goals"][1]["reason"] == "测试尚缺"
        assert r["goals"][2]["reason"] == "已经截止"
        with pytest.raises(ValueError):
            term(s, "late", START, END)


def test_legacy_routes_can_be_listed_without_inventing_a_goal_or_an_adoption():
    with database(now=START) as s:
        setup(s, ["A", "B", "C", "D", "E"])
        deliver(s)
        data = route(s)
        data.pop("term_work")
        old = execute(s, data)
        s.now = END + timedelta(days=30)
        q = dict(
            op="term_review", key="history", start="2026-02-23T00:00:00+08:00", end=END.isoformat()
        )
        r = execute(s, q)
        assert r["completion"] is None and r["items"][0]["record"] == old["id"]
        assert not r["new_artifacts"] and not r["adopted_uses"] and r["human_minutes"] is None
        assert r["unverified"] == [old["id"]]
        with pytest.raises(ValueError):
            agent(s, 5, q)
        for invalid in (dict(end=q["start"]), dict(start="2026-01-01"), dict(end=None)):
            with pytest.raises(ValueError):
                execute(s, dict(q, **invalid))


def test_withdrawal_only_changes_the_open_semester():
    with database(now=START - timedelta(days=1)) as s:
        plan = term(s)
        s.now = START
        deliver(s)
        execute(s, route(s))
        advance(s, "sim", 4)
        s.now = END
        r = report(s, plan)
        assert r["items"][0]["kind"] == "withdrawn"
        assert not r["new_artifacts"] and not r["adopted_uses"] and r["human_minutes"] == 120
        assert r["completion"] == [0, 2]


def test_a_carryover_can_add_a_use_but_cannot_recharge_old_time_or_a_prior_use():
    with database(now=START - timedelta(days=1)) as s:
        plan = term(s)
        deliver(s)
        execute(s, route(s, adopted=dict(course="C1#7")))
        s.now = START
        execute(s, route(s))
        s.now = END
        r = report(s, plan)
        assert r["items"][0]["kind"] == "carryover" and r["human_minutes"] == 0
        assert r["new_artifacts"] == 0 and r["completion"] == [1, 2] and r["adopted_uses"] == 1


def test_reject_changed_body_same_version_reused_receipts_and_invented_parent():
    with database(now=START - timedelta(days=1)) as s:
        term(s)
        s.now = START
        deliver(s)
        event = execute(s, route(s))
        for changes in (
            dict(minutes=True),
            dict(adopted=dict(course="研究图3", research="新凭证")),
            dict(adopted=dict(course="R1#8")),
            dict(adopted=dict(course="C11#5", research="C11#5")),
            dict(adopted=dict(course="凭证1", research="凭证１")),
            dict(sha256=digest("另一个版本")),
            dict(location="https://example.org/file"),
            dict(adopted=dict(competition="奖项")),
            dict(minutes=240),
            dict(prior=True),
        ):
            with pytest.raises(ValueError):
                execute(s, route(s, **changes))
        deliver(s, version="v2")
        for prior in (0, event["id"] + 1):
            with pytest.raises(ValueError):
                execute(
                    s,
                    route(
                        s,
                        sha256=digest("v2"),
                        log="工时2",
                        prior=prior,
                        change="更新" if prior else "",
                        adopted={},
                    ),
                )


def test_time_and_goal_guards():
    with database(now=START - timedelta(days=10)) as s:
        term(s)
        for bad in (
            dict(key="again"),
            dict(key="other", start=END - timedelta(days=3), end=END + timedelta(days=120)),
            dict(key="S1", start=END, end=END + timedelta(days=30)),
        ):
            with pytest.raises(ValueError):
                term(s, **bad)
        with pytest.raises(ValueError):
            execute(s, dict(op="term_review", key="S1", expected=True))
        with pytest.raises(ValueError):
            term(
                s,
                key="other",
                start=END,
                end=END + timedelta(days=90),
                goals=[dict(project="a", use="course", target="目标")] * 2,
            )


@pytest.mark.parametrize("field", ["project", "route", "review"])
def test_edited_material_does_not_count_as_signed_or_adopted(tmp_path, field):
    path = tmp_path / "term.sqlite"
    with database(path, now=START - timedelta(days=1)) as s:
        plan = term(s)
        s.now = START
        delivery = deliver(s)
        event = execute(s, route(s))
        number = dict(project=delivery, route=event["id"], review=s.last("review", "sim")["id"])[field]
    modify(path, number, lambda row: row.update(proof="事后修改"))
    with database(path, now=END) as s:
        result = report(s, plan)
        assert not result["adopted_uses"] and result["unverified"] == [event["id"]]


def test_time_and_evidence_pointers_are_per_project_and_missing_work_is_unknown():
    with database(now=START - timedelta(days=1)) as s:
        plan = term(
            s, goals=[dict(project=k, use="course", target="提交作业") for k in ("sim", "notdone")]
        )
        s.now = START
        deliver(s)
        event = execute(s, route(s))
        s.now = END
        r = report(s, plan)
        assert r["known_minutes"] == 120 and r["human_minutes"] is None
        assert r["items"][0]["minutes"] == 120
        assert r["items"][0]["evidence"]["course"] == dict(
            record=event["id"], basis="course_basis", receipt="term_work.adopted.course"
        )
        assert r["goals"][1]["suggestion"] == "pending"


def test_unverified_previous_version_cannot_support_a_revision(tmp_path):
    path = tmp_path / "term.sqlite"
    with database(path, now=START - timedelta(days=1)) as s:
        plan = term(s)
        deliver(s)
        prior = execute(s, route(s))
        s.now = START
        deliver(s, version="v2")
        current = execute(
            s,
            route(
                s,
                location="归档2",
                sha256=digest("二版"),
                prior=prior["id"],
                change="补实验",
                log="记录2",
                adopted=dict(course="C2#7"),
            ),
        )
    modify(path, prior["id"], lambda row: row.update(displaced="改动"))
    with database(path, now=END) as s:
        r = report(s, plan)
        assert r["revisions"] == r["adopted_uses"] == 0 and current["id"] in r["unverified"]


def test_an_hours_locator_is_not_a_receipt_of_adoption():
    with database(now=START - timedelta(days=1)) as s:
        term(s)
        s.now = START
        deliver(s)
        with pytest.raises(ValueError):
            execute(s, route(s, adopted={"research": "工时1"}))


@pytest.mark.parametrize("value", ["未采用", "未采纳", "课题尚未接收", "not adopted", "暂无采纳凭据"])
def test_a_negative_response_is_not_an_adoption(value):
    with database(now=START - timedelta(days=1)) as s:
        term(s)
        s.now = START
        deliver(s)
        with pytest.raises(ValueError):
            execute(s, route(s, adopted={"course": value}))


def test_origin_position_hours_and_acceptance_are_not_interchangeable_across_projects():
    with database(now=START - timedelta(days=1)) as s:
        term(s)
        s.now = START
        deliver(s)
        with pytest.raises(ValueError):
            execute(s, route(s, log="归档A"))
        execute(s, route(s))
        deliver(s, "other")
        other = dict(source="第二份", location="归档B", log="工时2", sha256=digest("另一份报告"))
        for used in ("归档A", "无线仿真", "课程实验第2节", "工时1"):
            with pytest.raises(ValueError):
                execute(s, route(s, "other", **other, adopted={"course": used}))


def test_a_withdrawn_parent_cannot_lend_a_revision_to_another_project():
    with database(now=START - timedelta(days=1)) as s:
        term(s)
        deliver(s)
        parent = execute(s, route(s))
        advance(s, "sim", 4)
        s.now = START
        deliver(s, "other", version="v2")
        with pytest.raises(ValueError):
            execute(
                s,
                route(
                    s,
                    "other",
                    location="归档2",
                    log="工时2",
                    sha256=digest("二版"),
                    prior=parent["id"],
                    change="补实验",
                    adopted=dict(course="C2#7"),
                ),
            )


def test_two_installments_retain_both_receipts_until_retracted():
    with database(now=START - timedelta(days=1)) as s:
        plan = term(s)
        s.now = START
        deliver(s)
        first = execute(s, route(s, adopted={"course": "C1#12"}))
        second = execute(s, route(s, adopted={"research": "R1#2"}))
        r = report(s, plan)
        assert r["adopted_uses"] == 2 and r["human_minutes"] == 120
        assert r["items"][0]["evidence"]["course"]["record"] == first["id"]
        assert r["items"][0]["evidence"]["research"]["record"] == second["id"]
        execute(s, dict(route(s, adopted={}), course="possible", course_basis="撤回采用"))
        assert report(s, plan)["items"][0]["adopted"] == ["research"]
        execute(s, route(s, adopted={}))
        assert report(s, plan)["items"][0]["adopted"] == ["research"]


@pytest.mark.parametrize(
    "value", ["未能采用", "未予采纳", "待审核", "测试尚缺", "已经截止", "自由描述"]
)
def test_only_a_register_position_can_serve_as_an_adoption_receipt(value):
    with database(now=START - timedelta(days=1)) as s:
        term(s)
        s.now = START
        deliver(s)
        with pytest.raises(ValueError):
            execute(s, route(s, adopted={"course": value}))


@pytest.mark.parametrize("use", ["engineering", "competition"])
def test_receipt_position_must_not_duplicate_even_an_unused_basis(use):
    with database(now=START - timedelta(days=1)) as s:
        term(s)
        s.now = START
        deliver(s)
        with pytest.raises(ValueError):
            execute(s, dict(route(s, adopted={"course": "C1#21"}), **{use + "_basis": "Ｃ１＃２１"}))


def test_register_positions_may_not_borrow_a_different_projects_locations():
    with database(now=START - timedelta(days=1)) as s:
        term(s)
        s.now = START
        deliver(s)
        execute(s, dict(route(s, location="A1#1", source="A1#2", log="A1#3"), engineering_basis="A1#4"))
        deliver(s, "other")
        for i in range(1, 5):
            with pytest.raises(ValueError):
                execute(
                    s,
                    route(
                        s,
                        "other",
                        location="B1#1",
                        source="B1#2",
                        log="B1#3",
                        sha256=digest("第二份"),
                        adopted={"course": f"A1#{i}"},
                    ),
                )
        execute(
            s,
            route(
                s,
                "other",
                location="B1#1",
                source="B1#2",
                log="B1#3",
                sha256=digest("第二份"),
                adopted={"course": "A1#5"},
            ),
        )
