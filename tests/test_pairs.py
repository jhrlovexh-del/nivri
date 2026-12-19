"""A previously accepted result can regress. A different task is not a control."""

import pytest
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture

from nivri.owner import OwnerChanges
from nivri.service import state
from nivri.store import database

SPEC = "total:int"


def assign(s, d, msg, answer, hint=None, spec=SPEC, retry=False):
    req = dict(draft(d), message=msg, json_object=True, json_fields=spec)
    if retry:
        req.update(op="handoff", note=s.by_id("handoff", hint)["note"])
        del req["message"], req["role"]
    if hint:
        req["lesson"] = hint
    key = confirm(s, req)["id"]
    complete(s, key, text=answer)
    return key


def review(s, key, passed=True):
    check = confirm(s, dict(op="handoff_review", job=key, reviewer=2))["id"]
    complete(s, check, n=2, result="pass" if passed else "fail", counterexample="recount")
    if passed:
        OwnerChanges().action(s, "personal", dict(op="handoff_accept", job=check))
    return check


def test_exact_repair_needs_owner_and_a_control_cannot_be_counted_twice(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        src = assign(s, d, "case A", '{"total":"3"}')
        hint = state(s)["lessons"][0]
        assert hint["code"] == "fields" and not hint["pairs"]
        with pytest.raises(ValueError):
            confirm(s, dict(draft(d), message="case B", lesson=src, json_object=True))
        b = assign(s, d, "case A", '{"total":3}', src, retry=True)
        pair = state(s)["lessons"][0]["pairs"][0]
        assert pair == dict(control=src, trial=b, before="fail", after="pending")
        review(s, b)
        review(s, assign(s, d, "case A", '{"total":3}', src))
        (hint,) = state(s)["lessons"]
        assert hint["pairs"] == [dict(pair, after="accepted")]
        assert hint["used"] == 2 and hint["repairs"] == 1 and not hint["wins"]


def test_different_scope_and_code_do_not_pair_and_private_data_stay_local(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        src = assign(s, d, "private A", "{total:3}")
        review(s, assign(s, d, "private A", '{"total":1}', src, "total:int?", retry=True))
        review(s, assign(s, d, "Private A", '{"total":2}', src))
        (hint,) = state(s)["lessons"]
        assert not hint["pairs"] and "private" not in str(hint).lower()


def test_fixing_format_but_breaking_content_suspends_the_method(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        src = assign(s, d, "case A", "{total:3}")
        a = assign(s, d, "case B", '{"total":5}')
        review(s, a)
        b = assign(s, d, "case B", '{"total":6}', src)
        rejected = review(s, b, False)
        hint = next(h for h in state(s)["lessons"] if h["source"] == src)
        assert not hint["enabled"] and hint["setbacks"] == [rejected]
        assert hint["pairs"] == [dict(control=a, trial=b, before="accepted", after="fail")]
        assert not hint["wins"] and not hint["recurrences"]
        with pytest.raises(ValueError):
            assign(s, d, "case C", "{}", src)
        OwnerChanges().action(
            s, "personal", dict(op="lesson_switch", source=src, expected=hint["revision"], enabled=True)
        )
        again = next(h for h in state(s)["lessons"] if h["source"] == src)
        assert again["enabled"] and again["pairs"] == hint["pairs"]


def test_pending_or_later_review_is_not_a_control(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        src = assign(s, d, "case A", "{total:3}")
        earlier = assign(s, d, "case B", '{"total":5}')
        # Same wording on a new ticket after the first one is stopped.
        OwnerChanges().action(s, "personal", dict(op="handoff_stop", job=earlier))
        from nivri.team import resolve

        resolve(s, 1, s.by_id("handoff", earlier)["ticket"], "withdrawn")
        review(s, assign(s, d, "case B", '{"total":5}', src))
        assert not state(s)["lessons"][0]["pairs"]
