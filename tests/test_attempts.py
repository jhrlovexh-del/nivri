"""Every authorized handoff has a denominator. A failed runner is not a failed idea."""

import pytest
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture
from test_pairs import assign, review

from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.service import state
from nivri.store import database


def hinted(s, d, source, message="case B"):
    return confirm(
        s, dict(draft(d), json_object=True, json_fields="total:int", message=message, lesson=source)
    )["id"]


def score(s):
    return next(r for r in state(s)["lessons"] if r["code"] == "fields")


def test_failed_execution_remains_one_attempt_after_reopen_and_duplicate(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        src = assign(s, d, "case A", '{"total":"3"}')
        old = score(s)
        key = hinted(s, d, src)
        claim = agent(s, 1, dict(op="handoff_claim", job=key))
        cmd = dict(
            op="handoff_reply", job=key, claim=claim["claim"], result="failed", text="synthetic outage"
        )
        receipt = agent(s, 1, cmd)
        assert agent(s, 1, cmd)["duplicate"]
    with database(db) as s:
        item = score(s)
        assert item["used"] == 1
        counts = item["counts"]
        assert counts["issued"] == counts["started"] == counts["execution_failed"] == 1
        assert not any(counts[k] for k in ("assessed", "method_errors", "reviewed", "accepted"))
        assert item["enabled"] and not item["recurrences"] and not item["setbacks"]
        assert not item["wins"] and not item["pairs"] and item["revision"] != old["revision"]
        assert item["attempts"][0]["job"] == key and item["attempts"][0]["receipt"] == receipt["id"]
        assert "synthetic outage" not in str(item) and claim["claim"] not in str(item)
        with pytest.raises(ValueError):
            OwnerChanges().action(
                s,
                "personal",
                dict(op="lesson_switch", source=src, expected=old["revision"], enabled=False),
            )
        retry = confirm(
            s,
            dict(
                op="handoff",
                key=d["key"],
                expected=d["expected"],
                note=s.by_id("handoff", key)["note"],
                memory_ids=[],
                json_object=True,
                json_fields="total:int",
                lesson=src,
            ),
        )["id"]
        complete(s, retry, text='{"total":2}')
        review(s, retry)
        stats = score(s)["counts"]
        assert stats["issued"] == stats["started"] == 2 and stats["execution_failed"] == 1
        assert stats["accepted"] == stats["reviewed"] == stats["assessed"] == 1


@pytest.mark.parametrize("take", [False, True])
def test_cancelled_is_unscored_and_claims_are_distinguished(tmp_path, take):
    db, d = fixture(tmp_path)
    with database(db) as s:
        source = assign(s, d, "case A", '{"total":"3"}')
        job = hinted(s, d, source)
        if take:
            agent(s, 1, dict(op="handoff_claim", job=job))
        OwnerChanges().action(s, "personal", dict(op="handoff_stop", job=job))
        stats = score(s)
        assert stats["used"] == 0 and stats["counts"]["issued"] == 1
        assert stats["counts"]["started"] == int(take)
        assert stats["attempts"][0]["status"] == "cancelled"
        assert not stats["counts"]["assessed"] and not stats["counts"]["execution_failed"]


def test_pending_review_and_unknown_do_not_establish_an_outcome(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        src = assign(s, d, "case A", '{"total":"3"}')
        job = assign(s, d, "case B", '{"total":3}', src)
        assert not score(s)["counts"]["assessed"]
        rev = confirm(s, dict(op="handoff_review", job=job, reviewer=2))["id"]
        complete(s, rev, n=2, result="unknown", counterexample="unclear")
        hint = score(s)
        assert hint["counts"]["reviewed"] == 1 and not hint["counts"]["assessed"]
        assert hint["enabled"] and not hint["counts"]["method_errors"]


@pytest.mark.parametrize("near", ["case A.", "case A。", "ＣＡＳＥ　Ａ！", "Case a?"])
def test_punctuation_cannot_supply_transfer_or_a_control(tmp_path, near):
    db, d = fixture(tmp_path)
    with database(db) as s:
        src = assign(s, d, "case A", '{"total":"3"}')
        job = assign(s, d, near, '{"total":3}', src)
        review(s, job)
        hint = score(s)
        assert not hint["wins"] and not hint["pairs"] and hint["repairs"] == 1
        assert hint["attempts"][0]["family"] == "near"
        assert not hint["transfer"]
