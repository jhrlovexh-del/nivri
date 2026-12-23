"""An inbox notice is not a delivery. All participants and requests here are synthetic."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import pytest
from test_continuity import setting
from test_model import fixture

from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.service import execute, state
from nivri.store import database, encode, export_file, restore_file


def request(db, d, ids=None):
    with database(db) as s:
        note = execute(
            s,
            dict(
                op="note",
                role=1,
                key="demo",
                expected=d["expected"],
                kind="request",
                message="How much time is available?",
            ),
        )
    return dict(op="handoff", key="demo", expected=d["expected"], note=note["id"], memory_ids=ids or [])


def confirm(s, change):
    owner = OwnerChanges()
    preview = owner.action(s, "personal", dict(op="owner_preview", change=change))
    return owner.action(
        s, "personal", dict(op="owner_confirm", change=change, permit=preview["permit"])
    )


def test_omission_changes_next_preview_and_failed_intervention_stays_off(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        for subject, prompted in zip(
            ("甲", "乙", "丙", "丁"), (False, True, False, False), strict=True
        ):
            message = subject + "区测绘。必须包含：地貌、湿度"
            note = execute(
                s,
                dict(
                    op="note",
                    role=1,
                    key="demo",
                    expected=d["expected"],
                    kind="request",
                    message=message,
                ),
            )
            change = dict(
                op="handoff", key="demo", expected=d["expected"], note=note["id"], memory_ids=[]
            )
            job = confirm(s, change)["id"]
            parcel = agent(s, 1, dict(op="handoff_claim", job=job))
            assert ("逐项自查" in parcel["message"]) == prompted
            agent(
                s,
                1,
                dict(
                    op="handoff_reply",
                    job=job,
                    claim=parcel["claim"],
                    result="done",
                    text=message + "。地貌为丘陵。",
                ),
            )
            assert list(s.get("requirement_check"))[-1]["missing"] == ["湿度"]


def test_request_cannot_silently_drop_approval_fields(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s, pytest.raises(ValueError):
        execute(
            s,
            dict(
                op="note",
                key="demo",
                expected=d["expected"],
                role=1,
                kind="request",
                message="time?",
                memory_ids=[123],
            ),
        )


def test_selected_budget_reaches_exactly_one_member_and_receipt_once(tmp_path):
    db, d = fixture(tmp_path)
    old = setting(db, d, 17)
    current = setting(db, d, 43, old)
    change = request(db, d, [current])
    with database(db) as s:
        assert len(state(s)["pending"]) == 1
        job = confirm(s, change)["id"]
    with database(db) as s:
        assert agent(s, 2, {"op": "handoff_list"}) == []
        assert [row["job"] for row in agent(s, 1, {"op": "handoff_list"})] == [job]
        with pytest.raises(ValueError):
            agent(s, 2, dict(op="handoff_claim", job=job))
        parcel = agent(s, 1, dict(op="handoff_claim", job=job))
        assert "43 分钟" in parcel["message"]
        assert all(
            x not in parcel["message"] for x in ("17 分钟", "confidential", "private title", "calendar")
        )
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="handoff_claim", job=job))
        assert parcel["claim"] not in encode(state(s))
    receipt = dict(op="handoff_reply", job=job, claim=parcel["claim"], result="done", text="43 minutes")
    with database(db) as s:
        saved = agent(s, 1, receipt)
    with database(db) as s:
        assert agent(s, 1, receipt) == dict(id=saved["id"], duplicate=True)
        assert len(list(s.get("handoff_reply"))) == 1
        with pytest.raises(ValueError):
            agent(s, 1, dict(receipt, text="different answer"))
        assert state(s)["handoffs"][0]["status"] == "submitted"


@pytest.mark.parametrize("claimed", [False, True])
def test_restore_does_not_reopen_a_grant_revoked_after_backup(tmp_path, claimed):
    db, d = fixture(tmp_path)
    change = request(db, d)
    with database(db) as s:
        job = confirm(s, change)["id"]
        replay = dict(op="handoff_claim", job=job)
        if claimed:
            mail = agent(s, 1, replay)
            replay = dict(op="handoff_reply", job=job, claim=mail["claim"], text="late", result="done")
        export_file(s, tmp_path / "before-stop")
        OwnerChanges().action(s, "personal", dict(op="handoff_stop", job=job))
    with database(tmp_path / "restored") as s:
        restore_file(s, tmp_path / "before-stop")
        with pytest.raises(ValueError):
            agent(s, 1, replay)
        assert state(s)["handoffs"][-1]["status"] == "cancelled"
        new = confirm(s, change)["id"]
        assert new != job
        assert agent(s, 1, dict(op="handoff_list"))[0]["job"] == new


def complete(s, job, n=1, result="done", text="explicit response", **extra):
    parcel = agent(s, n, dict(op="handoff_claim", job=job))
    cmd = dict(
        op="handoff_reply",
        job=job,
        claim=parcel["claim"],
        result=result,
        text=text,
        **extra,
    )
    return agent(s, n, cmd), cmd


def test_review_and_reuse_after_restart_require_current_authority(tmp_path):
    db, d = fixture(tmp_path)
    budget = setting(db, d)
    change = request(db, d, [budget])
    owner = OwnerChanges()
    with database(db) as s:
        job = confirm(s, change)["id"]
        saved, original = complete(s, job, text="explicit response: plan 17 minutes")
        with pytest.raises(ValueError):
            owner.action(s, "personal", dict(op="handoff_accept", job=job))
        review = dict(op="handoff_review", job=job, reviewer=2)
        with pytest.raises(ValueError):
            confirm(s, dict(review, reviewer=1))
        pre = owner.action(s, "personal", dict(op="owner_preview", change=review))
        assert "43 分钟" not in pre["view"]["message"]
        assert "explicit response" in pre["view"]["message"]
        r = owner.action(s, "personal", dict(op="owner_confirm", change=review, permit=pre["permit"]))[
            "id"
        ]
        assert agent(s, 1, original) == dict(id=saved["id"], duplicate=True)
        assert agent(s, 2, {"op": "handoff_list"})[0]["review"] is True
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="handoff_claim", job=r))
        approval = dict(op="handoff_accept", job=r)
        reuse = dict(op="handoff_reuse", job=r)
        with pytest.raises(ValueError):
            owner.action(s, "personal", approval)
        complete(s, r, 2, "pass", counterexample="check units")
        with pytest.raises(ValueError):
            owner.action(s, "personal", approval)
        r = confirm(s, dict(review, job=r, budget_id=budget))["id"]
        complete(s, r, 2, "pass", counterexample="check units", planned_minutes=17)
        approval = dict(op="handoff_accept", job=r)
        reuse = dict(op="handoff_reuse", job=r)
        with pytest.raises(ValueError):
            owner.action(s, "personal", reuse)
        for forbidden in [approval, reuse, review, change]:
            with pytest.raises(ValueError):
                agent(s, 2, forbidden)
            with pytest.raises(ValueError):
                execute(s, forbidden)
        assert len(state(s)["pending"]) == 1
        owner.action(s, "personal", approval)
        assert not state(s)["pending"] and state(s)["projects"][0]["stage"] == 0
        assert state(s)["reviews"] == []
        with pytest.raises(ValueError):
            owner.action(s, "personal", approval)
        export_file(s, tmp_path / "copy")
    with database(tmp_path / "restored") as s:
        restore_file(s, tmp_path / "copy")
        assert OwnerChanges().action(s, "personal", reuse) == {
            "text": "explicit response: plan 17 minutes"
        }
    setting(db, d, 19, budget)
    with database(db) as s:
        assert state(s)["handoffs"][-1]["status"] == "stale"
        with pytest.raises(ValueError):
            OwnerChanges().action(s, "personal", reuse)


def test_no_implicit_reference_or_recovery_from_abandoned_previews(tmp_path):
    db, d = fixture(tmp_path)
    budget = setting(db, d)
    change = request(db, d)
    owner = OwnerChanges()
    with database(db) as s:
        p = execute(s, dict(op="project", role=1, key="next", title="other", version="v1", goal="new"))
        other = execute(
            s, dict(op="note", role=1, key="next", kind="request", message="same?", expected=p["id"])
        )
        bad = dict(change, memory_ids=[budget], key="next", expected=p["id"])
        for data in (
            bad,
            dict(bad, note=other["id"]),
            dict(change, role=2),
            dict(change, memory_ids=[budget, budget]),
        ):
            with pytest.raises(ValueError):
                confirm(s, data)
        for reason in ("cancel", "restart", "timeout", "switch", "tamper"):
            pre = owner.action(s, "personal", dict(op="owner_preview", change=change))
            cmd = dict(op="owner_confirm", change=change, permit=pre["permit"])
            if reason == "cancel":
                owner.action(s, "personal", dict(op="owner_cancel", permit=pre["permit"]))
            if reason == "tamper":
                cmd["change"] = dict(change, memory_ids=[budget])
            if reason == "timeout":
                s.now += timedelta(minutes=6)
            with pytest.raises(ValueError):
                (OwnerChanges() if reason == "restart" else owner).action(
                    s, "demo" if reason == "switch" else "personal", cmd
                )
        assert not state(s)["handoffs"]
        job = confirm(s, change)["id"]
        with pytest.raises(ValueError):
            confirm(s, change)
        mail = agent(s, 1, dict(op="handoff_claim", job=job))
        assert mail["message"] == "How much time is available?"


@pytest.mark.parametrize("phase", ["before", "after", "review"])
def test_replacement_blocks_claim_reply_and_review(tmp_path, phase):
    db, d = fixture(tmp_path)
    old = setting(db, d, 17)
    change = request(db, d, [old])
    with database(db) as s:
        job = confirm(s, change)["id"]
        if phase == "review":
            complete(s, job)
            job = confirm(s, dict(op="handoff_review", job=job, reviewer=2))["id"]
        role = 2 if phase == "review" else 1
        cmd = dict(op="handoff_claim", job=job)
        if phase != "before":
            parcel = agent(s, role, cmd)
            cmd = dict(
                op="handoff_reply", job=job, claim=parcel["claim"], result="done", text="obsolete"
            )
            if phase == "review":
                cmd.update(result="pass", counterexample="check")
    current = setting(db, d, 43, old)
    with database(db) as s:
        with pytest.raises(ValueError):
            agent(s, role, cmd)
        assert not s.last("handoff_reply", str(job))
        assert state(s)["handoffs"][-1]["status"] == "stale"
        assert not agent(s, role, dict(op="handoff_list"))
        retry = confirm(s, dict(change, memory_ids=[current]))["id"]
        assert "43 分钟" in agent(s, 1, dict(op="handoff_claim", job=retry))["message"]


@pytest.mark.parametrize("reason", ["cancelled", "expired", "failed", "closed", "fail", "unknown"])
def test_invalidation_and_explicit_retry(tmp_path, reason):
    db, d = fixture(tmp_path)
    change = request(db, d)
    with database(db) as s:
        job = confirm(s, change)["id"]
        parcel = agent(s, 1, dict(op="handoff_claim", job=job))
        reply = dict(op="handoff_reply", job=job, claim=parcel["claim"], result="done", text="result")
        if reason == "cancelled":
            OwnerChanges().action(s, "personal", dict(op="handoff_stop", job=job))
        elif reason == "expired":
            s.now += timedelta(minutes=30)
        elif reason == "closed":
            execute(s, dict(op="resolve", role=1, ticket=state(s)["pending"][0]["id"], proof="stopped"))
        elif reason == "failed":
            agent(s, 1, dict(reply, result="failed"))
        else:
            agent(s, 1, reply)
            job = confirm(s, dict(op="handoff_review", job=job, reviewer=2))["id"]
            complete(s, job, 2, reason, counterexample="missing data")
            with pytest.raises(ValueError):
                OwnerChanges().action(s, "personal", dict(op="handoff_accept", job=job))
        assert state(s)["handoffs"][-1]["status"] == reason
        with pytest.raises(ValueError):
            agent(s, 1, dict(reply, text="late"))
        assert not agent(s, 1, dict(op="handoff_list"))
        if reason == "closed":
            with pytest.raises(ValueError):
                confirm(s, change)
        else:
            retry = confirm(s, change)["id"]
            assert retry > job
            with pytest.raises(ValueError):
                agent(s, 1, dict(reply, job=retry))


def test_parallel_claims_and_duplicate_delivery(tmp_path):
    db, d = fixture(tmp_path)
    change = request(db, d)
    with database(db) as s:
        job = confirm(s, change)["id"]

    def send(cmd):
        with database(db) as s:
            try:
                return agent(s, 1, cmd)
            except ValueError:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        claimed = list(filter(None, pool.map(send, [dict(op="handoff_claim", job=job)] * 2)))
        assert len(claimed) == 1
        cmd = dict(op="handoff_reply", job=job, claim=claimed[0]["claim"], result="done", text="one")
        assert send(dict(cmd, claim="bad claim")) is None
        assert send(dict(cmd, job=True)) is None
        replies = list(pool.map(send, [cmd] * 2))
        assert replies[0]["id"] == replies[1]["id"]
        assert sum(bool(r.get("duplicate")) for r in replies) == 1


@pytest.mark.parametrize("switch", ["project", "member"])
def test_project_and_member_revision_block_old_envelope(tmp_path, switch):
    db, d = fixture(tmp_path)
    change = request(db, d)
    with database(db) as s:
        job = confirm(s, change)["id"]
        if switch == "member":
            execute(
                s,
                dict(
                    op="member",
                    role=1,
                    expected=s.last("member", "1")["id"],
                    name="New",
                    lens=1,
                    authority="owner",
                    why="rotation",
                ),
            )
        else:
            execute(
                s,
                dict(
                    op="advance",
                    role=1,
                    key="demo",
                    expected=d["expected"],
                    stage=0,
                    reason="new",
                    proof="reopen",
                    version="v2",
                ),
            )
        assert state(s)["handoffs"][-1]["status"] == "stale"
        assert not agent(s, 1, dict(op="handoff_list"))
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="handoff_claim", job=job))


@pytest.mark.parametrize("compatibility", [False, True])
def test_stage_of_unchanged_export_may_cross_a_deadline(tmp_path, monkeypatch, compatibility):
    from nivri import staging, store

    db, d = fixture(tmp_path)
    proposal = request(db, d)
    source = tmp_path / "source.jsonl"
    with database(db) as s:
        job = confirm(s, proposal)["id"]
        deadline = datetime.fromisoformat(s.by_id("handoff", job)["deadline"])
        export_file(s, source)
    start = deadline - timedelta(seconds=1)
    if compatibility:

        def unavailable(*_args):
            raise OSError("no links")

        monkeypatch.setattr(staging.Path, "hardlink_to", unavailable)
    times = iter([start, deadline])
    monkeypatch.setattr(store, "utc", lambda: next(times, deadline))
    target = tmp_path / "staged"
    receipt = staging.stage(source, target)
    assert receipt["stopped_handoffs"] == 1
    assert (target / "rollback.jsonl").read_bytes() == source.read_bytes()


def test_expired_grant_stays_inactive_on_reopening_and_second_restore(tmp_path):
    db, d = fixture(tmp_path)
    proposal = request(db, d)
    with database(db) as s:
        job = confirm(s, proposal)["id"]
        deadline = datetime.fromisoformat(s.by_id("handoff", job)["deadline"])
        export_file(s, tmp_path / "before")
    copy = tmp_path / "reopen"
    with database(copy, now=deadline) as s:
        result = restore_file(s, tmp_path / "before")
        assert "stopped_handoffs" not in result
        assert state(s)["handoffs"][-1]["status"] == "expired"
        export_file(s, tmp_path / "after")
    earlier = deadline - timedelta(seconds=1)
    with database(copy, now=earlier) as s:
        assert state(s)["handoffs"][-1]["status"] == "cancelled"
        assert not agent(s, 1, dict(op="handoff_list"))
    with database(now=earlier) as s:
        result = restore_file(s, tmp_path / "after")
        assert "stopped_handoffs" not in result
        assert len(list(s.get("handoff_stop", str(job)))) == 1
        assert not agent(s, 1, dict(op="handoff_list"))


def test_restored_expired_reference_cannot_reactivate_when_clock_moves_back(tmp_path):
    db, d = fixture(tmp_path)
    record = setting(db, d)
    proposal = request(db, d, [record])
    with database(db) as s:
        job = confirm(s, proposal)["id"]
        issued = s.now
        until = datetime.fromisoformat(s.by_id("remember", record)["until"])
        export_file(s, tmp_path / "snapshot")
    with database(now=until) as s:
        restore_file(s, tmp_path / "snapshot")
        assert state(s)["handoffs"][-1]["status"] == "stale"
        s.now = issued
        assert not agent(s, 1, dict(op="handoff_list"))
        assert not list(s.get("handoff_claim", str(job)))
