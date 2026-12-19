"""An owner-entered exercise or project link never establishes a learning gain by itself."""

from datetime import timedelta

import pytest

from nivri.connect import agent
from nivri.demo import seed
from nivri.service import execute, state
from nivri.store import database, encode
from nivri.team import setup


def task(s, **kw):
    return execute(
        s,
        dict(
            op="practice",
            role=1,
            key="boundary",
            project="a",
            level=2,
            actor="human",
            help="none",
            exercise="explain input A",
            proof="paper A",
            method="derive",
            bottleneck="missing condition",
        )
        | kw,
    )


def projects(s):
    setup(s, ["A", "B"])
    for name in ("a", "b"):
        execute(s, dict(op="project", key=name, role=1, version="v1", title=name, goal="early goal"))


def test_history_is_owner_only_and_has_no_fabricated_growth(tmp_path):
    db = tmp_path / "owner.sqlite3"
    with database(db) as s:
        projects(s)
        assert not state(s)["learning_review"]
        first = task(s)["id"]
        now = s.now
        assert "paper A" not in encode(agent(s, 1, dict(op="context", project="b")))
        assert "paper A" not in encode(agent(s, 1, dict(op="context")))
        assert "paper A" not in encode(agent(s, 1, dict(op="history", key="boundary")))
        assert state(s)["learning_review"][0]["retention"] == "unknown"
        execute(s, dict(op="goal", goal="later", authority="demo"))
    with database(db, now=now + timedelta(days=7, minutes=1)) as s:
        second = task(s, retest_of=first, exercise="derive input B", proof="paper B")["id"]
        (row,) = state(s)["learning_review"]
        assert row["first"] == first and row["retest"] == second and row["days"] == 7
        assert row["retention"] == "reported" and row["then"] == "early goal"
        assert not row["verified_gain"]
        assert not row["due"]
        with pytest.raises(ValueError):
            task(s, retest_of=first, exercise="other", proof="paper C")
        s.now += timedelta(days=8)
        assert state(s)["learning_review"][0]["due"]
        s.now += timedelta(days=181)
        assert not state(s)["learning_review"]
        assert len(state(s)["practice"]) == 2


@pytest.mark.parametrize(
    "days,bad",
    [
        (6, {}),
        (7, dict(exercise="EXPLAIN input A!")),
        (8, dict(proof="paper A.")),
        (7, dict(project="b")),
        (7, dict(role=2)),
        (8, dict(level=3)),
        (7, dict(help="hint", level=3)),
        (7, dict(retest_of=True)),
    ],
)
def test_do_not_upgrade_assistance_replay_or_wrong_scope(days, bad):
    with database() as s:
        projects(s)
        first = task(s)["id"]
        s.now += timedelta(days=days)
        with pytest.raises(ValueError):
            task(s, **(dict(retest_of=first, proof="paper B", exercise="unseen") | bad))
        assert len(list(s.get("practice"))) == 1


def test_route_requires_artifact_and_bases_at_each_use():
    with database() as s:
        seed(s)
        before = state(s).get("learning_review", [])
        p = s.last("project", "field")
        assert p["artifact"] and not state(s)["route_reviews"]
        data = dict(
            op="route_review",
            key=p["key"],
            role=5,
            expected=p["id"],
            previous=0,
            course="used",
            course_basis="lab report A",
            research="possible",
            research_basis="needs control group",
            engineering="used",
            engineering_basis="replay log",
            competition="unsuitable",
            competition_basis="rules exclude",
            displaced="optional reading",
            next_check="review capacity",
        )
        for bad in (
            dict(role=3),
            dict(expected=1),
            dict(project="wrong"),
            dict(research="auto"),
            dict(course_basis=""),
            dict(competition_basis=" "),
        ):
            with pytest.raises(ValueError):
                execute(s, data | bad)
        with pytest.raises(ValueError):
            agent(s, 5, data)
        receipt = execute(s, data)
        (row,) = state(s)["route_reviews"]
        assert row["used"] == ["course", "engineering"] and row["artifact"] == p["artifact"]
        assert not row["due"] and not row["historical"]
        assert state(s)["learning_review"] == before
        with pytest.raises(ValueError):
            execute(s, data)
        s.now += timedelta(days=180)
        assert state(s)["route_reviews"][0]["due"]
        execute(s, dict(data, previous=receipt["id"], research="used", research_basis="replication"))
        views = state(s)["route_reviews"]
        assert views[0]["historical"] and not views[1]["due"]
        assert len(state(s)["members"]) == 6


def test_explanation_does_not_retest_debugging_and_project_revision_is_separate():
    with database() as s:
        projects(s)
        first = task(s, level=4, counterexample="empty", fix="guard")["id"]
        s.now += timedelta(days=10)
        follow = dict(retest_of=first, exercise="check B", proof="paper B")
        with pytest.raises(ValueError):
            task(s, **follow)
        p = s.last("project", "a")
        execute(
            s,
            dict(
                op="advance",
                role=1,
                expected=p["id"],
                proof="new",
                stage=0,
                reason="reframe",
                key="a",
                version="v2",
            ),
        )
        with pytest.raises(ValueError):
            task(s, **follow, level=4, counterexample="missing", fix="retry")


@pytest.mark.parametrize("other", ["log-21", "ｌｏｇ-２１", " log-21 "])
def test_same_artifact_can_have_many_uses_but_each_use_needs_evidence(other):
    with database() as s:
        seed(s)
        p = s.last("project", "field")
        data = dict(
            op="route_review",
            key=p["key"],
            role=5,
            expected=p["id"],
            previous=0,
            course="used",
            course_basis="log-21",
            research="possible",
            research_basis="pending",
            engineering="used",
            engineering_basis=other,
            competition="unsuitable",
            competition_basis="pending",
            displaced="reading",
            next_check="next term",
        )
        with pytest.raises(ValueError):
            execute(s, data)
        assert not state(s)["route_reviews"]
        item = execute(s, dict(data, engineering_basis="log-22"))
        execute(s, dict(data, engineering_basis="log-22", previous=item["id"]))
        assert len(state(s)["route_reviews"]) == 2
        before = s.last("route_review", p["key"])
        payload = {k: v for k, v in before.items() if k not in {"key", "id", "at"}}
        s.put("route_review", p["key"], **dict(payload, engineering_basis=other))
        row = state(s)["route_reviews"][-1]
        assert row["shared_bases"] == ["course", "engineering"]
        assert not row["used"] and row["engineering_basis"] == other


def test_old_suffix_lesson_stays_in_history_without_cross_scope_reminders():
    from nivri.team import tick

    with database() as s:
        projects(s)

        def switch(version):
            execute(
                s,
                dict(
                    op="advance",
                    key="a",
                    role=1,
                    expected=s.last("project", "a")["id"],
                    version=version,
                    stage=0,
                    proof="pathlib",
                    reason="runtime change",
                ),
            )

        def context(**scope):
            return agent(s, 1, dict(op="context", **scope))

        switch("3.13")
        key = "suffix-note-private"
        first = task(
            s,
            key=key,
            exercise="PurePosixPath('note.').suffix",
            proof="3.13 run",
            method="empty suffix",
        )
        s.now += timedelta(days=8)
        tick(s)
        assert key in context(project="a")["profile"]

        def reminders(view):
            return [r["revision"] for r in view["inbox"] if r["subject"] == "practice." + key]

        assert reminders(context(project="a")) == [str(first["id"])]
        assert key not in encode(context(project="b"))
        assert key not in encode(context())
        switch("3.14")
        assert key not in encode(context(project="a"))
        assert state(s)["learning_review"][0]["version"] == "3.13"
        assert first["id"] == state(s)["learning_review"][0]["first"]
        second = task(s, key=key, proof="3.14 run", method="single dot")
        assert context(project="a")["profile"][key]["id"] == second["id"]
        assert "3.13 run" not in encode(context(project="a"))
        assert not reminders(context(project="a"))
        assert any(r["subject"] == "practice." + key for r in state(s)["pending"])
        s.now += timedelta(days=8)
        tick(s)
        assert reminders(context(project="a")) == [str(second["id"])]


def test_practice_prefix_alone_does_not_hide_unrelated_notices():
    from nivri.team import tick

    with database() as s:
        projects(s)
        general = task(s, project=None, key="general")
        task(s)
        execute(
            s,
            dict(
                op="signal",
                role=1,
                key="practice.boundary",
                revision="announcement",
                message="group notice",
            ),
        )
        s.now += timedelta(days=8)
        tick(s)
        inbox = agent(s, 1, dict(op="context"))["inbox"]
        assert any(row["message"] == "group notice" for row in inbox)
        assert any(
            row["subject"] == "practice.general" and row["revision"] == str(general["id"])
            for row in inbox
        )
        assert [row["revision"] for row in inbox if row["subject"] == "practice.boundary"] == [
            "announcement"
        ]


def test_project_practice_without_version_remains_owner_history_only():
    from nivri.team import tick

    with database() as s:
        projects(s)
        old = s.put(
            "practice",
            "old-note",
            role=1,
            project="a",
            level=1,
            again=s.now.isoformat(),
            exercise="old example",
            proof="legacy file",
            help="hint",
            bottleneck="input",
            method="inspect",
        )
        tick(s)
        assert "old-note" not in encode(agent(s, 1, dict(op="context", project="a")))
        assert state(s)["practice"][0]["id"] == old["id"]


def test_due_practices_do_not_mask_another_project_with_the_same_name():
    from nivri.team import tick

    with database() as s:
        projects(s)
        title = "round"
        py = task(
            s, key=title, project="a", exercise="round(2.5)", proof="Python", method="ties to even"
        )
        js = task(
            s,
            key=title,
            project="b",
            exercise="Math.round(2.5)",
            proof="ECMAScript",
            method="ties toward positive infinity",
            days=14,
        )

        def reminders(rows):
            return [r["revision"] for r in rows if r["subject"] == "practice." + title]

        def inbox(project):
            return reminders(agent(s, 1, dict(op="context", project=project))["inbox"])

        s.now += timedelta(days=8)
        tick(s)
        assert inbox("a") == [str(py["id"])]
        assert not inbox("b")
        s.now += timedelta(days=7)
        tick(s)
        tick(s)
        assert inbox("b") == [str(js["id"])]
        assert inbox("a") == [str(py["id"])]
        assert sorted(reminders(state(s)["pending"])) == sorted([str(py["id"]), str(js["id"])])


def test_each_scope_keeps_only_the_latest_due_record_before_first_tick():
    from nivri.team import tick

    with database() as s:
        projects(s)
        task(s, project="a")
        task(s, project="b")
        general = task(s, project=None)
        s.now += timedelta(days=8)
        newer = task(s, project="a", proof="later")
        execute(
            s,
            dict(
                op="advance",
                key="b",
                role=1,
                stage=0,
                version="v2",
                expected=s.last("project", "b")["id"],
                reason="changed",
                proof="check",
            ),
        )

        def notices():
            tick(s)
            return [r["revision"] for r in state(s)["pending"] if r["subject"] == "practice.boundary"]

        assert notices() == [str(general["id"])]
        s.now += timedelta(days=8)
        assert sorted(notices()) == sorted([str(general["id"]), str(newer["id"])])
        assert len(state(s)["practice"]) == 4


def test_tick_reads_practices_once_for_the_team():
    from nivri.team import tick

    with database() as s:
        seed(s)
        queries = []
        s.conn.set_trace_callback(queries.append)
        tick(s)
        s.conn.set_trace_callback(None)
        assert sum("where kind='practice'" in q for q in queries) == 1


@pytest.mark.parametrize("project_first", [True, False])
def test_week_year_practice_keeps_explicit_scope_in_either_order(project_first):
    from nivri.team import tick

    with database() as s:
        projects(s)
        scopes = ["a", None] if project_first else [None, "a"]
        for scope in scopes:
            task(
                s,
                key="year",
                project=scope,
                exercise="2024-12-30",
                proof="2025" if scope else "2024",
                method="ISO week year" if scope else "calendar year",
            )
        s.now += timedelta(days=8)
        tick(s)
        for project in ("a", "b", None):
            query = dict(op="context", role=1, project=project)
            for view in (agent(s, 1, query), execute(s, query)):
                row = view["profile"]["year"]
                assert row["proof"] == ("2025" if project == "a" else "2024")
                assert [
                    item["revision"] for item in view["inbox"] if item["subject"] == "practice.year"
                ] == [str(row["id"])]
        assert len(state(s)["practice"]) == 2
        general = task(s, key="year", project=None, proof="general revision")
        specific = task(s, key="year", project="a", proof="weekly revision")
        assert agent(s, 1, dict(op="context"))["profile"]["year"]["id"] == general["id"]
        assert agent(s, 1, dict(op="context", project="a"))["profile"]["year"]["id"] == specific["id"]


def test_member_profile_and_reminders_share_one_read():
    with database() as s:
        projects(s)
        task(s)
        queries = []
        s.conn.set_trace_callback(queries.append)
        agent(s, 1, dict(op="context", project="a"))
        s.conn.set_trace_callback(None)
        assert sum("where kind='practice'" in q for q in queries) == 1


def test_three_distinct_offset_exercises_only_latest_accepts_a_retest():
    from datetime import datetime, timezone

    # Real local calendar transitions, simulated practice dates and owner entries.
    with database(now=datetime(2024, 3, 31, 18, tzinfo=timezone.utc)) as s:
        projects(s)
        first = task(s, exercise="London 2024-03-31 skipped hour", proof="worksheet London")["id"]
        s.now += timedelta(days=7)
        second = task(
            s,
            retest_of=first,
            exercise="Lord Howe 2024-04-07 repeated half hour",
            proof="worksheet Lord Howe",
        )["id"]
        s.now += timedelta(days=7)
        third = task(
            s,
            retest_of=second,
            exercise="Casablanca 2024-04-14 offset and DST flag",
            proof="worksheet Casablanca",
        )["id"]
        rows = state(s)["learning_review"]
        assert [(r["first"], r["retest"]) for r in rows] == [(first, second), (second, third)]
        assert not any(r["due"] for r in rows)
        assert rows[0]["continued"] and not rows[1]["continued"]
        s.now += timedelta(days=7)
        rows = state(s)["learning_review"]
        assert [r["next_id"] for r in rows if r["due"]] == [third]
        assert not any(r["verified_gain"] for r in rows)
        assert len(list(s.get("practice"))) == 3
        s.now += timedelta(days=160)
        rows = state(s)["learning_review"]
        assert [(r["first"], r["next_id"], r["due"]) for r in rows] == [(second, third, True)]
        s.now += timedelta(days=7)
        rows = state(s)["learning_review"]
        assert [(r["first"], r["next_id"], r["due"]) for r in rows] == [(third, third, True)]
        assert rows[0]["retention"] == "unknown"


@pytest.mark.parametrize("delay", [180, 181, 365])
def test_due_after_review_window_reopens_only_the_tail(tmp_path, delay):
    db = tmp_path / "delayed.sqlite3"
    with database(db) as s:
        projects(s)
        initial = task(s, days=delay)["id"]
        started = s.now
        s.now += timedelta(days=delay, seconds=-1)
        assert not state(s).get("older_retests", [])
        with pytest.raises(ValueError, match="复测日"):
            task(s, exercise="change material", proof="new paper", retest_of=initial)
    with database(db, now=started + timedelta(days=delay, seconds=1)) as s:
        before = s.conn.total_changes
        snapshot = state(s)
        assert not snapshot["learning_review"]
        assert snapshot.get("older_retests", []) == [initial]
        assert s.conn.total_changes == before
        assert "older_retests" not in agent(s, 1, dict(op="context", project="a"))
        follow = task(s, exercise="change material", proof="new paper", retest_of=initial)["id"]
        assert not state(s).get("older_retests", [])
        (row,) = state(s)["learning_review"]
        assert row["first"] == follow and not row["verified_gain"]
        assert row["retention"] == "unknown"
        assert s.by_id("practice", follow)["retest_of"] == initial
        with pytest.raises(ValueError, match="已有复测"):
            task(s, exercise="different", proof="third", retest_of=initial)


def test_older_due_respects_help_project_and_newer_practice():
    with database() as s:
        projects(s)
        task(s, days=365)
        task(s, key="helped", level=3, help="hint", days=365)
        task(s, project="b", days=365)
        untied = task(s, project=None, days=365)["id"]
        s.now += timedelta(days=364)
        task(s, days=7)
        p = s.last("project", "b")
        execute(
            s,
            dict(
                op="advance",
                key="b",
                role=1,
                expected=p["id"],
                stage=0,
                version="v2",
                reason="scope change",
                proof="new",
            ),
        )
        s.now += timedelta(days=1)
        assert state(s).get("older_retests", []) == [untied]


def test_review_uses_goals_at_practice_time_without_rereading_every_history():
    with database() as s:
        setup(s, ["A"], "first goal")
        task(s, key="previous", project=None, days=365)
        s.now += timedelta(days=365)
        for i in range(10):
            if i == 4:
                execute(s, dict(op="goal", goal="second goal", authority="demo"))
            task(s, key=f"entry-{i}", project=None)
        queries = []
        s.conn.set_trace_callback(queries.append)
        snapshot = state(s)
        assert [r["then"] for r in snapshot["learning_review"]] == ["first goal"] * 4 + [
            "second goal"
        ] * 6
        assert len(snapshot["older_retests"]) == 1
        assert sum("where kind='practice'" in q for q in queries) == 1
        assert sum("where kind='goal'" in q for q in queries) <= 2


def test_century_retest_closes_just_its_reminder_without_exporting_proof():
    from nivri.team import tick

    with database() as s:
        projects(s)
        first = task(s, exercise="Day after 2000-02-28", proof="2000-02-29")["id"]
        other = task(s, project="b", exercise="Different calendar", proof="separate")["id"]
        s.now += timedelta(days=8)
        tick(s)

        def refs(rows):
            return [r["revision"] for r in rows if r["subject"] == "practice.boundary"]

        assert refs(state(s)["pending"]) == [str(first), str(other)]
        task(s, exercise="ordinary practice", proof="ordinary")
        assert refs(state(s)["pending"]) == [str(first), str(other)]
        second = task(s, exercise="Day after 2100-02-28", proof="2100-03-01", retest_of=first)["id"]
        before = s.conn.total_changes
        view = state(s)
        assert refs(view["pending"]) == [str(other)]
        (archived,) = [x for x in view["archive"] if x["subject"] == "practice.boundary"]
        assert archived["closed_by"] == second
        assert "2100-03-01" not in encode(archived)
        assert archived["reason"] == "已登记复测"
        assert s.conn.total_changes == before
        assert not view["learning_review"][0]["verified_gain"]
        s.now += timedelta(days=7)
        tick(s)
        tick(s)
        assert refs(state(s)["pending"]) == [str(other), str(second)]
        assert refs(agent(s, 1, dict(op="context", project="b"))["inbox"]) == [str(other)]


@pytest.mark.parametrize("notice_first", [True, False])
def test_quoted_practice_notice_is_never_its_own_receipt(notice_first):
    from nivri.team import tick

    with database() as s:
        projects(s)
        first = task(s)["id"]
        s.now += timedelta(days=7)
        if not notice_first:
            tick(s)
        local = execute(
            s,
            dict(
                op="signal",
                role=1,
                key="practice.boundary",
                revision=str(first),
                message="本人练习待复测，换一个输入验证",
            ),
        )
        tick(s)

        def reminders():
            return [x for x in state(s)["pending"] if x["subject"] == "practice.boundary"]

        assert len(reminders()) == 2
        task(s, exercise="new input", proof="new answer", retest_of=first)
        assert [x["id"] for x in reminders()] == [local["id"]]


def test_legacy_reminder_requires_inspection_before_it_can_close():
    from nivri.team import notify, tick

    with database() as s:
        projects(s)
        first = task(s)["id"]
        s.now += timedelta(days=7)
        msg = "本人练习待复测，换一个输入验证"
        old = notify(s, 1, "practice.boundary", str(first), msg)
        s.put(
            "inspection",
            "team",
            signals=[old["id"]],
            created=1,
            missed_days=0,
            silent=False,
            previous=None,
        )
        tick(s)
        rows = [r for r in state(s)["pending"] if r["subject"] == "practice.boundary"]
        assert [r["id"] for r in rows] == [old["id"]]
        assert rows[0]["origin"] == "practice"
        child = task(s, exercise="new task", proof="new evidence", retest_of=first)
        result = state(s)
        assert not [r for r in result["pending"] if r["subject"] == "practice.boundary"]
        assert any(r["id"] == old["id"] and r["closed_by"] == child["id"] for r in result["archive"])
        assert s.by_id("signal", old["id"])["origin"] == "notice"


def test_repeated_old_reminders_share_one_inspection_history():
    from nivri.team import notify, tick

    with database() as s:
        projects(s)
        items = [task(s, key="item" + str(i)) for i in range(20)]
        s.now += timedelta(days=7)
        old = [
            notify(s, 1, "practice." + x["key"], str(x["id"]), "本人练习待复测，换一个输入验证")["id"]
            for x in items
        ]
        s.put(
            "inspection",
            "team",
            signals=old,
            created=len(old),
            missed_days=0,
            silent=False,
            previous=None,
        )
        tick(s)
        calls = []
        s.conn.set_trace_callback(calls.append)
        assert tick(s)["created"] == 0
        assert sum("kind='inspection'" in q for q in calls) <= 2


@pytest.mark.parametrize("field", ["exercise", "proof"])
@pytest.mark.parametrize("reverse", [True, False])
def test_discretionary_hyphen_is_not_a_new_attempt_or_proof(field, reverse):
    from nivri.response_evidence import locate

    with database() as s:
        projects(s)
        a = "An extra\u00adordinarily long English word!"
        b = a.replace("\u00ad", "")
        if reverse:
            a, b = b, a
        first = task(s, **{field: a})["id"]
        s.now += timedelta(days=8)
        kwargs = dict(exercise="different", proof="new sheet", retest_of=first)
        kwargs[field] = b
        with pytest.raises(ValueError, match="新变式"):
            task(s, **kwargs)
        assert s.by_id("practice", first)[field] == a
        assert len(list(s.get("practice"))) == 1
        assert locate(a, b) is None
        assert locate(a, a) == dict(line=1, count=1)
        kwargs[field] = "Compare line breaks with and without U+00AD"
        assert task(s, **kwargs)["id"] > first


@pytest.mark.parametrize("field", ["exercise", "proof"])
def test_an_invisible_break_alone_is_not_a_practice_record(field):
    with database() as s:
        projects(s)
        with pytest.raises(ValueError):
            task(s, **{field: "\u00ad \u00ad"})
        assert not list(s.get("practice"))


def test_legacy_discretionary_hyphen_pair_keeps_both_originals_and_needs_review():
    with database() as s:
        projects(s)
        first = task(s, exercise="extra\u00adordinarily")["id"]
        s.now += timedelta(days=8)
        follow = s.put(
            "practice",
            "boundary",
            role=1,
            level=2,
            project="a",
            project_version="v1",
            exercise="extraordinarily",
            proof="another",
            help="none",
            bottleneck="date",
            method="read",
            retest_of=first,
            again=(s.now + timedelta(days=7)).isoformat(),
        )
        changes = s.conn.total_changes
        (row,) = state(s)["learning_review"]
        assert row["first"] == first and row["retest"] == follow["id"]
        assert row.get("recheck_fields") == ["exercise"]
        assert row["retention"] == "unknown" and not row["verified_gain"]
        assert s.conn.total_changes == changes


def test_candidate_is_compared_once_per_field(monkeypatch):
    from nivri import growth

    with database() as s:
        projects(s)
        first = task(s)["id"]
        for i in range(99):
            task(s, exercise=f"unique {i}", proof=f"paper {i}")
        s.now += timedelta(days=8)
        calls = []
        original = growth.family

        def count(text):
            calls.append(text)
            return original(text)

        monkeypatch.setattr(growth, "family", count)
        task(s, retest_of=first, exercise="new problem", proof="new worksheet")
        assert calls.count("new problem") == calls.count("new worksheet") == 1
        assert len(calls) <= 202


def test_invisible_legacy_proof_is_flagged_even_without_a_duplicate():
    with database() as s:
        projects(s)
        old = s.put(
            "practice",
            "boundary",
            role=1,
            level=2,
            exercise="initial",
            proof="\u00ad",
            help="none",
            bottleneck="sample",
            method="check",
            again=(s.now + timedelta(days=7)).isoformat(),
        )
        rows = state(s)["learning_review"]
        assert rows[0]["recheck_fields"] == ["proof"]
        assert s.by_id("practice", old["id"])["proof"] == "\u00ad"
        s.now += timedelta(days=8)
        assert not state(s)["learning_review"][0]["due"]
        with pytest.raises(ValueError):
            task(s, project=None, retest_of=old["id"], exercise="fresh problem", proof="real worksheet")
        s.now += timedelta(days=180)
        assert old["id"] not in state(s)["older_retests"]
