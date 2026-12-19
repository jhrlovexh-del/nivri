"""Repeated material is still an observation, never another independent test."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256

import pytest
from test_dispatch import draft
from test_handoff import confirm
from test_model import fixture

from nivri.opportunities import scan, tracking
from nivri.replication import materials, sensitivity
from nivri.service import execute, state
from nivri.store import database
from scripts import review_receipts


def make(s, d, text, status="expired", role=1, *, close=True):
    task = confirm(s, dict(draft(d), message=text, role=role))
    row = s.by_id("handoff", task["id"])
    # Explicit closure permits a deliberate new task in the synthetic history.
    if close:
        execute(s, dict(op="resolve", role=role, ticket=row["ticket"], proof="Synthetic closure"))
    return dict(row, status=status)


def test_duplicate_messages_do_not_create_discovery_or_hide_a_miss(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        a = make(s, d, "Same material", close=False)
        make(s, d, "Same material", role=2, close=False)
        s.now += timedelta(hours=1)
        assert state(s)["discovery"]["offer"] is None
        make(s, d, "Other material", close=False)
        s.now += timedelta(hours=1)
        current = state(s)["discovery"]["offer"]
        assert current["observations"] == 3 and current["count"] == len(current["ids"]) == 2
        assert a["id"] not in current["ids"]
        with pytest.raises(ValueError, match="已有线索"):
            execute(s, dict(op="probe_missed", job=a["id"]))
        assert not list(s.get("probe_feedback"))


def test_reused_controls_cannot_explain_failure_or_be_discarded(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        jobs = [make(s, d, x) for x in ["One", "Two"]]
        jobs += [make(s, d, x, "submitted", 2) for x in ["One", "Three", "Three"]]
        item = scan(s, jobs)
        assert item["controls"] == 1 and not item["rule"]
        jobs.append(make(s, d, "Four", "submitted", 2))
        rule = scan(s, jobs)
        assert rule["controls"] == 2 and rule["rule"] == [["role", "1"]]
        jobs.append(make(s, d, "Two", "submitted"))
        assert not scan(s, jobs)["rule"]


def test_replay_is_not_holdout_but_can_stop_a_rule(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        jobs = [make(s, d, x) for x in ["One", "Two"]]
        jobs += [make(s, d, x, "submitted", 2) for x in ["Three", "Four"]]
        hit = scan(s, jobs)
        s.put(
            "probe_feedback",
            hit["source"],
            decision="review",
            project=hit["project"],
            state=hit["state"],
            revision=hit["revision"],
            rule=hit["rule"],
        )
        jobs.extend([make(s, d, "One"), make(s, d, "Three", "pass", 2)])
        before = s.conn.total_changes
        r = tracking(s, jobs)[0]
        assert r["checked"] == 0 and r["observations"] == 2 and r["state"] == "pending"
        assert s.conn.total_changes == before
        jobs += [make(s, d, "New"), make(s, d, "New"), make(s, d, "One", "submitted")]
        r = tracking(s, jobs)[0]
        assert r["checked"] == 1 and r["state"] == "stop" and r["wrong"] == [jobs[-1]["id"]]
        s.put("probe_feedback", hit["source"], decision="decline")
        assert tracking(s, jobs) == []


def test_preserve_operators_identifiers_units_and_unverified_labels(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        texts = ["A!=a", "A==a", "a==a", "m²", "m2", "Ref00001 m2", "Ref00002 m2"]
        jobs = [make(s, d, text) for text in texts]
        assert len(set(materials(s, jobs).values())) == len(texts)
        for row, text in zip(jobs[-2:], texts[-2:], strict=True):
            row.update(wire_sha256=sha256(text.encode()).hexdigest(), wire_ref=text.split()[0])
        assert len(set(materials(s, jobs).values())) == 5
        jobs[-1].update(wire_sha256="0" * 64)
        assert scan(s, jobs) is None


def pair(source, delta, error=False):
    a = dict(scope=("provider", source), elapsed_ms=200, ack_ms=5, flags=[1] * 6, errors=0)
    return a, dict(
        a, elapsed_ms=200 + delta, ack_ms=6, flags=[1] * 5 + [int(not error)], errors=int(error)
    )


def test_whole_source_omission_does_not_turn_repeated_time_into_support():
    pairs = [pair("first", -91, True), pair("first", -100, True), pair("second", 24)]
    t = sensitivity(pairs)
    assert (t["materials"], t["repeats"]) == (2, 1)
    assert t["all_pairs"]["losses"][-1] == 2 and t["affected"][-1] == 1
    assert t["all_pairs"]["elapsed_ms"] == -167 and t["all_pairs"]["after_ack_ms"] == -170
    assert t["time_direction_stable"] is False
    assert [r["elapsed_ms"] for r in t["leave_one_out"]] == [24, -191]
    assert sensitivity(pairs[:2])["time_direction_stable"] is None
    assert "first" not in str(t)


def test_opposite_direction_after_omission_blocks_favorable_total(monkeypatch):
    entries = []
    for i, delta in enumerate((-80, 15)):
        for arm, payload in zip(review_receipts.ARMS, pair(i, delta), strict=True):
            key = str(i) + arm
            entries.append(
                dict(
                    payload,
                    arm=arm,
                    ref=key,
                    session=key,
                    request=key,
                    start=datetime(2026, 1, 1, 0, 0, i, tzinfo=timezone.utc),
                    quality=6,
                )
            )
    monkeypatch.setattr(review_receipts, "_read", lambda row, method: row)
    r = review_receipts.compare(dict(methods=dict(baseline="left", candidate="right"), entries=entries))
    assert r["elapsed_ms"] == [400, 335] and r["decision"] == "retain" and not r["adopted"]


@pytest.mark.parametrize("future", ["submitted", "expired", "cancelled", "stale", "too_late"])
def test_disagreement_uses_a_real_pending_job_and_never_sends_another(tmp_path, future):
    from test_continuity import setting

    from nivri.connect import agent
    from nivri.owner import OwnerChanges

    db, d = fixture(tmp_path)
    memo = setting(db, d)
    with database(db) as s:

        def create(role, name, ids):
            return confirm(s, dict(draft(d), role=role, message=name, memory_ids=ids))["id"]

        def answer(job):
            ticket = agent(s, 1, dict(op="handoff_claim", job=job))
            agent(
                s,
                1,
                dict(
                    op="handoff_reply",
                    job=job,
                    claim=ticket["claim"],
                    result="done",
                    text="Synthetic submission",
                ),
            )

        for n in range(2):
            create(2, f"Past failure {n}", [])
            answer(create(1, f"Past response {n}", [memo]))
        s.now += timedelta(hours=1)
        # The repeated request and a new task with identical predictions cannot resolve the question.
        create(1, "Past failure 0", [])
        create(2, "No disagreement", [])
        assert not state(s)["discovery"]["offer"]["challenge"]
        target = create(1, "Unseen sample", [])
        offer = state(s)["discovery"]["offer"]
        assert offer["rule"] == [] and offer["challenge"]["job"] == target
        assert offer["challenge"]["expected"] == [[["memory", "without"]]]
        assert offer["challenge"]["alternative"] == [[["role", "2"]]]
        command = dict(op="probe_feedback", decision="review", snapshot=offer["snapshot"])
        if future == "too_late":
            answer(target)
            with pytest.raises(ValueError, match="已失效"):
                execute(s, command)
            assert not list(s.get("probe_feedback"))
            return
        before = s.conn.total_changes
        execute(s, command)
        assert state(s)["discovery"]["tracking"][0]["state"] == "pending"
        assert s.conn.total_changes == before + 1
        if future == "submitted":
            answer(target)
        if future == "expired":
            s.now += timedelta(hours=1)
        if future == "cancelled":
            OwnerChanges().action(s, "personal", dict(op="handoff_stop", job=target))
        if future == "stale":
            s.now += timedelta(days=8)
        r = state(s)["discovery"]["tracking"][0]
        assert (
            r["state"]
            == {
                "submitted": "other",
                "expired": "observed",
                "cancelled": "unavailable",
                "stale": "expired",
            }[future]
        )
        assert len(list(s.get("handoff"))) == 7 and not list(s.get("adoption"))
