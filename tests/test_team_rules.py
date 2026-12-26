"""Local envelopes with synthetic participants. Never a field measurement."""

import pytest
from test_coordinator import SPEC, decision, example
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture
from test_owner import preview
from test_pairs import review
from test_profiles import binding, profile

from nivri.connect import agent
from nivri.handoff import live
from nivri.owner import OwnerChanges
from nivri.service import execute, state
from nivri.store import database, encode, export_file, restore_file


def train(s, d):
    return [
        review(s, example(s, d, "source alpha private", (2, 3, 5))),
        review(s, example(s, d, "source beta private", (4, 7, 11))),
        review(s, example(s, d, "source gamma private", (6, 9, 14)), False),
    ]


def plan(d, msg, **kw):
    return dict(draft(d), message=msg, json_object=True, json_fields=SPEC, **kw)


def propose(s, change):
    return preview(OwnerChanges(), s, change)[1]


def verified(s, d):
    basis = train(s, d)
    good = review(s, example(s, d, "lake", (12, 7, 19)))
    bad = review(s, example(s, d, "forest", (7, 8, 16)), False)
    return basis, [good, bad]


def test_freeze_predict_before_review_and_transfer_only_the_check(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        basis = train(s, d)
        change = plan(d, "lake")
        before = s.conn.total_changes
        view = propose(s, change)
        assert s.conn.total_changes == before
        rule = view["job"]["team_rule"]
        assert rule["status"] == "shadow" and rule["basis"] == basis
        assert " = " not in view["message"]
        with pytest.raises(ValueError):
            confirm(s, {**change, "use_team_rule": True})
        job = example(s, d, "lake", (12, 7, 19))
        probe = s.last("rule_probe", str(job))
        assert probe["status"] == "consistent" and probe["program"] == rule["program"]
        good = review(s, job)
        assert job < probe["receipt"] < probe["id"] < good
        assert propose(s, plan(d, "coast"))["job"]["team_rule"]["status"] == "shadow"
        bad = review(s, example(s, d, "forest", (7, 8, 16)), False)

    with database(db) as s:
        newcomer = confirm(s, profile())
        confirm(s, binding(s, newcomer))
        change = plan(d, "coast", role=newcomer["role"])
        view = propose(s, change)
        offer = view["job"]["team_rule"]
        assert offer["status"] == "available" and offer["basis"] == basis
        assert offer["witnesses"] == [good, bad]
        assert " = " not in view["message"] and "private" not in encode(view)
        opted = {**change, "use_team_rule": True}
        previewed = propose(s, opted)
        job = confirm(s, opted)["id"]
        packet = agent(s, newcomer["role"], dict(op="handoff_claim", job=job))
        assert packet["message"] == previewed["message"]
        assert "all = queued + sent" in packet["message"] and "private" not in packet["message"]
        response = dict(
            op="handoff_reply",
            job=job,
            claim=packet["claim"],
            result="done",
            text='{"sent":12,"queued":11,"all":22}',
        )
        agent(s, newcomer["role"], response)
        assert agent(s, newcomer["role"], response)["duplicate"]
        assert len(list(s.get("rule_probe", str(job)))) == 1
        assert execute(s, decision(d, job=job))["action"] == "challenge"
        for n in (1, newcomer["role"]):
            with pytest.raises(ValueError):
                confirm(s, dict(op="handoff_review", job=job, reviewer=n))
        review_change = dict(op="handoff_review", job=job, reviewer=2)
        assert " = " not in propose(s, review_change)["message"]
        contrary = review(s, job)
        assert live(s, contrary)["status"] == "accepted"
        finding = s.last("rule_outcome", str(job))
        assert finding["review"] == contrary and not finding["agrees"] and finding["assisted"]
        fresh = propose(s, plan(d, "mountain"))["job"]["team_rule"]
        assert fresh["status"] == "stopped" and fresh["blocker"] == contrary
        assert " = " not in propose(s, plan(d, "mountain"))["message"]
        with pytest.raises(ValueError):
            confirm(s, plan(d, "mountain", use_team_rule=True))


def test_same_answer_or_reworded_prompt_and_unconfirmed_pass_cannot_promote(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        train(s, d)
        review(s, example(s, d, "lake 1", (12, 7, 19)))
        review(s, example(s, d, " LAKE  2! ", (7, 8, 16)), False)
        review(s, example(s, d, "duplicate", (6, 9, 14)), False)
        review(s, example(s, d, "coast", (4, 7, 11)))
        assert propose(s, plan(d, "forest"))["job"]["team_rule"]["status"] == "shadow"
        bad = review(s, example(s, d, "north", (12, 6, 20)), False)
        fresh = propose(s, plan(d, "forest"))["job"]["team_rule"]
        assert fresh["status"] == "available" and bad in fresh["witnesses"]
        assert propose(s, plan(d, "lake 3"))["job"]["team_rule"]["status"] == "repeat"


def test_invalid_source_prevents_new_use_and_pending_delivery(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        basis, _ = verified(s, d)
        gate = OwnerChanges()
        pending, view = preview(gate, s, plan(d, "pier", use_team_rule=True))
        ready = confirm(s, plan(d, "bay", use_team_rule=True))["id"]
        author = s.by_id("handoff", basis[0])["parent"]
        s.put("handoff_transport", str(author), request="disputed")
        assert propose(s, plan(d, "delta"))["job"]["team_rule"]["status"] == "stale"
        with pytest.raises(ValueError):
            gate.action(s, "demo", pending)
        assert live(s, ready)["status"] == "stale"
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="handoff_claim", job=ready))
        assert not s.last("handoff_claim", str(ready))
        assert view["message"] != propose(s, plan(d, "pier"))["message"]


def test_failure_to_check_is_not_negative_training_data(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        train(s, d)
        for subject, body, expected in [
            ("lake", '{"sent":true}', "format_error"),
            ("bay", encode(dict(sent=1, queued=5, all=2**130)), "unsupported"),
        ]:
            job = confirm(s, plan(d, subject))["id"]
            complete(s, job, text=body)
            assert s.last("rule_probe", str(job))["status"] == expected
        assert not list(s.get("rule_outcome"))
        before = s.conn.total_changes
        state(s)
        assert s.conn.total_changes == before
        assert propose(s, plan(d, "ridge"))["job"]["team_rule"]["status"] == "shadow"


def test_pause_excludes_active_grants_and_resuming_does_not_revive_them(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        verified(s, d)
        owner = OwnerChanges()
        job = confirm(s, plan(d, "bay", use_team_rule=True))["id"]
        other = confirm(s, plan(d, "valley"))["id"]
        pause = dict(op="rule_switch", job=job, paused=True, previous=0)
        with pytest.raises(ValueError):
            execute(s, pause)
        with pytest.raises(ValueError):
            agent(s, 1, pause)
        mark = owner.action(s, "personal", pause)
        assert live(s, job)["status"] == "stale"
        assert propose(s, plan(d, "lakefront"))["job"]["team_rule"]["status"] == "paused"
        complete(s, other, text='{"sent":2,"queued":7,"all":10}')
        assert s.last("rule_probe", str(other))["status"] == "paused"
        assert execute(s, decision(d, job=other))["method"]["status"] == "paused"
        with pytest.raises(ValueError):
            owner.action(s, "personal", pause)
        owner.action(s, "personal", dict(pause, previous=mark["id"], paused=False))
        assert live(s, job)["status"] == "stale"
        assert propose(s, plan(d, "lakefront"))["job"]["team_rule"]["status"] == "available"


def test_late_parallel_failure_can_veto_but_never_supply_a_witness(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        late = example(s, d, "unreviewed", (10, 4, 14))
        verified(s, d)
        ready = confirm(s, plan(d, "new", use_team_rule=True))["id"]
        bad = review(s, late, False)
        assert not s.last("rule_probe", str(late))
        assert live(s, ready)["status"] == "stale"
        assert propose(s, plan(d, "delta"))["job"]["team_rule"] == dict(status="stopped", blocker=bad)


def test_unaccepted_pass_and_unknown_are_not_holdouts(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        train(s, d)
        review(s, example(s, d, "red", (1, 2, 6)), False)
        for label, verdict in [("east", "pass"), ("west", "unknown")]:
            key = example(s, d, label, (9, 10, 19))
            check = confirm(s, dict(op="handoff_review", job=key, reviewer=2))["id"]
            complete(s, check, n=2, result=verdict, counterexample="recount")
            assert not s.last("rule_outcome", str(key))
        assert propose(s, plan(d, "south"))["job"]["team_rule"]["status"] == "shadow"


def test_note_dispatch_and_project_scope_do_not_follow_names(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        verified(s, d)
        note = execute(
            s,
            dict(
                op="note", key="demo", role=1, expected=d["expected"], kind="request", message="island"
            ),
        )
        change = dict(
            op="handoff",
            key="demo",
            expected=d["expected"],
            note=note["id"],
            memory_ids=[],
            json_object=True,
            json_fields=SPEC,
            use_team_rule=True,
        )
        view = propose(s, change)
        ready = confirm(s, change)["id"]
        assert agent(s, 1, dict(op="handoff_claim", job=ready))["message"] == view["message"]
        new = execute(
            s,
            dict(
                op="project",
                role=1,
                key="another",
                title="private title",
                goal="confidential",
                version="v1",
            ),
        )
        other = dict(plan(d, "island"), key="another", expected=new["id"])
        assert "team_rule" not in propose(s, other)["job"]
        with pytest.raises(ValueError):
            confirm(s, dict(other, use_team_rule=True))
        for override in [dict(json_fields="sent:int,queued:int"), dict(transfer_method=True)]:
            assert "team_rule" not in propose(s, dict(plan(d, "mesa"), **override))["job"]
            with pytest.raises(ValueError):
                confirm(s, dict(plan(d, "mesa"), use_team_rule=True, **override))


def test_false_negative_stops_even_after_attempted_borrowing(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        verified(s, d)
        held = confirm(s, plan(d, "bay", use_team_rule=True))["id"]
        trial = example(s, d, "town", (1, 6, 7))
        bad = review(s, trial, False)
        assert live(s, held)["status"] == "stale"
        assert s.last("rule_outcome", str(trial))["review"] == bad
        assert propose(s, plan(d, "north"))["job"]["team_rule"]["status"] == "stopped"


def test_new_relation_can_be_multiplicative_without_any_seeded_method(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        for label, counts, verdict in [
            ("first", (5, 3, 15), True),
            ("next", (4, 7, 28), True),
            ("last", (3, 6, 17), False),
        ]:
            review(s, example(s, d, label, counts), verdict)
        rule = propose(s, plan(d, "new"))["job"]["team_rule"]
        assert rule["status"] == "shadow" and rule["check"] == "all = queued × sent"


def test_rule_survives_stage_and_restore_but_claim_does_not(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, witnesses = verified(s, d)
        step = execute(
            s,
            dict(
                op="advance",
                key="demo",
                role=1,
                version="v1",
                expected=d["expected"],
                proof="original",
                value="less rework",
                alternative="manual",
                displaced="demo",
                why_now="release",
                cost="no fee",
                minutes=10,
                test="evaluate",
                salvage="diagnosis",
                stop="regression",
            ),
        )
        d["expected"] = step["id"]
        req = dict(plan(d, "mountain", use_team_rule=True), json_fields="all:int,sent:int,queued:int")
        stored = confirm(s, req)["id"]
        assert live(s, stored)["team_rule"]["witnesses"] == witnesses
        export_file(s, tmp_path / "export")
    with database(tmp_path / "restored") as s:
        result = restore_file(s, tmp_path / "export")
        assert result["stopped_handoffs"] == 1
        assert not agent(s, 1, dict(op="handoff_list"))
        assert live(s, stored)["status"] == "cancelled"
        assert live(s, witnesses[0])["status"] == "stale"
        with pytest.raises(ValueError):
            OwnerChanges().action(s, "personal", dict(op="handoff_reuse", job=witnesses[0]))
        assert propose(s, plan(d, "delta"))["job"]["team_rule"]["status"] == "available"
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="handoff_claim", job=stored))


def test_replaced_probe_is_not_a_witness(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        _, witnesses = verified(s, d)
        key = str(s.by_id("handoff", witnesses[0])["parent"])
        s.put("rule_probe", key, status="consistent", receipt=1)
        assert propose(s, plan(d, "south"))["job"]["team_rule"]["status"] == "stale"


def test_text_length_only_carries_the_field_names(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        for label, value, size, passed in [
            ("southern", "oak", 3, True),
            ("coastal", "pine", 4, True),
            ("coastline", "birch", 4, False),
            ("west", "oil", 3, True),
            ("east", "spruce", 7, False),
        ]:
            req = dict(plan(d, label), json_fields="tree:text,n:int")
            num = confirm(s, req)["id"]
            complete(s, num, text=encode(dict(tree=value, n=size)))
            review(s, num, passed)
        req = dict(plan(d, "new", use_team_rule=True), json_fields="tree:text,n:int")
        message = propose(s, req)["message"]
        assert "字符数(tree)" in message and not any(
            name in message for name in ("oak", "birch", "spruce")
        )
