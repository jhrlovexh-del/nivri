"""Owner approval must cover actual uses, including reviews that used no memory directly."""

import pytest
from test_channels import TARGET, event, run
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import answer, fixture, wait
from test_profiles import binding, profile
from test_project_knowledge import claim, recall, stop
from test_revision import revise

from nivri.connect import agent
from nivri.engine import LocalModel, Runtime, runs
from nivri.handoff import live
from nivri.owner import OwnerChanges
from nivri.service import execute
from nivri.store import database, encode, export_file, restore_file


def preview(s, change):
    gate = OwnerChanges()
    snap = gate.action(s, "personal", dict(op="owner_preview", change=change))
    return snap["view"], lambda: gate.action(
        s, "personal", dict(op="owner_confirm", change=change, permit=snap["permit"])
    )


def ask(db, d):
    rt = Runtime(LocalModel("fixture", 8111), infer=answer)
    permit = rt.action(db, "personal", d)["permit"]
    rt.action(db, "personal", dict(d, op="model_run", permit=permit))
    row = wait(db)
    assert row["status"] == "succeeded"
    return row["id"]


def use(fact):
    return dict(
        op="reuse",
        key="usable",
        role=1,
        entry=fact,
        version="source-9",
        target="unshared target",
        proof="unshared proof",
        project="demo",
    )


@pytest.mark.parametrize("step", ["assign", "collect", "review", "reuse"])
def test_new_use_requires_another_look(tmp_path, step):
    db, d = fixture(tmp_path)
    with database(db) as s:
        fact = execute(s, claim(d))["id"]
        change = dict(draft(d), memory_ids=[fact])
        if step in ("collect", "review"):
            job = confirm(s, change)["id"]
            if step == "review":
                complete(s, job)
        _, withdraw = preview(s, stop(d))
        if step == "assign":
            confirm(s, change)
        elif step == "collect":
            agent(s, 1, dict(op="handoff_claim", job=job))
        elif step == "review":
            confirm(s, dict(op="handoff_review", job=job, reviewer=2))
        else:
            execute(s, use(fact))
        with pytest.raises(ValueError, match="重新核对"):
            withdraw()
        assert not list(s.get("withdrawal"))
        assert recall(s, project="demo")["usable"]
        confirm(s, stop(d))


def test_unrelated_changes_do_not_interrupt_confirmation(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        execute(s, claim(d))
        _, withdraw = preview(s, stop(d))
        job = confirm(s, draft(d))["id"]
        withdraw()
        assert live(s, job)["status"] == "ready"


def test_withdrawal_covers_completed_review_after_reopen(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        fact = execute(s, claim(d))["id"]
        use_id = execute(s, use(fact))["id"]
        job = confirm(s, dict(draft(d), memory_ids=[fact]))["id"]
        complete(s, job, text="unshared response")
        review = confirm(s, dict(op="handoff_review", job=job, reviewer=2))["id"]
        complete(s, review, 2, "pass", counterexample="check units")
        gate = OwnerChanges()
        gate.action(s, "personal", dict(op="handoff_accept", job=review))
        again = dict(op="handoff_reuse", job=review)
        assert gate.action(s, "personal", again)["text"] == "unshared response"
    with database(db) as s:
        view, withdraw = preview(s, stop(d))
        assert "unshared" not in encode(view) and "Verify each sample" not in encode(view)
        uses = view["uses"]
        assert [(x["kind"], x["id"]) for x in uses] == [
            ("reuse", use_id),
            ("job", job),
            ("review", review),
        ]
        assert uses[2]["parent"] == job and uses[2]["state"] == "accepted"
        withdraw()
        export_file(s, tmp_path / "copy")
    with database() as s:
        restore_file(s, tmp_path / "copy")
        assert not recall(s, project="demo")["usable"]
        assert live(s, review)["status"] == "stale"
        with pytest.raises(ValueError):
            OwnerChanges().action(s, "personal", again)
        with pytest.raises(ValueError):
            execute(s, use(fact))


@pytest.mark.parametrize("route", ["evidence", "claim", "both"])
def test_answer_and_claim_paths_are_combined(tmp_path, route):
    db, d = fixture(tmp_path)
    with database(db) as s:
        fact = execute(s, claim(d))["id"]
    request = dict(d, role=1)
    if route != "evidence":
        request["memory_ids"] = [fact]
    if route == "claim":
        request["evidence"] = []
    rid = ask(db, request)
    with database(db) as s:
        view, withdraw = preview(s, stop(d))
        assert "unverified" not in encode(view)
        assert len(view["uses"]) == 1
        item = view["uses"][0]
        assert (item["kind"], item["id"], item["state"]) == ("run", rid, "succeeded")
        assert item["claims"] == ([] if route == "evidence" else [fact])
        withdraw()
    with database(db) as s:
        assert runs(s)[0]["outdated"]
    with pytest.raises(ValueError):
        Runtime(LocalModel("fixture", 8111), infer=answer).action(db, "personal", request)


def test_corrected_source_can_end_an_old_revisit_path(tmp_path):
    db, d = fixture(tmp_path)
    rid = ask(db, d)
    current = revise(db, d)["id"]
    with database(db) as s:
        assert runs(s)[0]["current_evidence"] == [current]
        view, withdraw = preview(s, stop(dict(d, evidence=[current])))
        assert view["uses"][0]["id"] == rid and view["uses"][0]["historical"]
        withdraw()
        assert runs(s)[0]["missing_evidence"]


def test_manual_draft_progress_is_not_hidden_by_unchanged_job_status(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        member = confirm(s, profile())
        confirm(s, binding(s, member, "muse", recipient=TARGET["muse"]))
        fact = execute(s, claim(d, role=member["role"]))["id"]
        job = confirm(s, dict(draft(d), role=member["role"], memory_ids=[fact]))["id"]
        packet = run(s, dict(op="channel_draft", job=job))
        view, withdraw = preview(s, stop(d))
        assert view["uses"][0]["phase"] == "draft"
        assert packet["recipient"] not in encode(view) and packet["reference"] not in encode(view)
        # Build the synthetic URI, never call a handler or contact a platform.
        run(s, dict(op="channel_open", job=job, reference=packet["reference"], checked=True))
        assert live(s, job)["status"] == "ready"
        with pytest.raises(ValueError, match="重新核对"):
            withdraw()
        run(s, event(packet, "ack"))
        view, withdraw = preview(s, stop(d))
        assert view["uses"][0]["opened"]
        run(s, event(packet, "running"))
        assert live(s, job)["status"] == "claimed"
        with pytest.raises(ValueError, match="重新核对"):
            withdraw()
        confirm(s, stop(d))
        assert live(s, job)["status"] == "stale"
        with pytest.raises(ValueError):
            run(s, event(packet, "done", text="late answer"))


def test_no_other_project_or_free_text_dependencies(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        p = execute(
            s, dict(op="project", role=1, key="other", title="separate", goal="private", version="v1")
        )
        r = execute(
            s,
            dict(
                op="note",
                role=1,
                key="other",
                expected=p["id"],
                kind="evidence",
                message="sample 45 of 50",
            ),
        )
        fact = execute(s, claim(d, project="other", evidence_ids=[r["id"]]))["id"]
        confirm(s, dict(draft(d), key="other", expected=p["id"], memory_ids=[fact]))
        execute(s, dict(use(fact), project="other"))
        execute(s, claim(d))
    ask(db, dict(d, key="other", expected=p["id"], evidence=[r["id"]]))
    with database(db) as s:
        view, withdraw = preview(s, stop(d))
        assert view["uses"] == []
        withdraw()
        assert not runs(s)[0]["outdated"]
        assert recall(s, project="other")["usable"]


def test_archiving_a_claim_preserves_its_usage_path_at_withdrawal(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        source = execute(
            s,
            dict(
                op="note",
                kind="evidence",
                key=d["key"],
                expected=d["expected"],
                role=1,
                message="PEP 558 – Defined semantics for locals()",
            ),
        )
        d = dict(d, evidence=[source["id"]])
        fact = execute(s, claim(d, fact="private design", source="PEP 558"))["id"]
        use_id = execute(s, use(fact))["id"]
        job = confirm(s, dict(draft(d), memory_ids=[fact]))["id"]
        _, confirm_old = preview(s, stop(d))
        execute(s, dict(op="retire", role=1, key="usable", replaces=fact, why="PEP 667 is final"))
        with pytest.raises(ValueError):
            confirm_old()
        with pytest.raises(ValueError):
            execute(s, use(fact))
        export_file(s, tmp_path / "history")
    with database() as s:
        restore_file(s, tmp_path / "history")
        view, withdraw = preview(s, dict(stop(d), why="Withdrawn in favour of PEP 667"))
        assert not view["affected"]
        assert [(u["kind"], u["id"]) for u in view["uses"]] == [("reuse", use_id), ("job", job)]
        for u in view["uses"]:
            assert u["archived_claims"] == [fact]
        assert "private design" not in encode(view) and "unshared" not in encode(view)
        withdraw()
        assert not recall(s, project="demo")["usable"]
        assert live(s, job)["status"] == "stale"


def test_replacement_distinguishes_current_and_archived_uses(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        first = execute(s, claim(d))["id"]
        execute(s, use(first))
        second = execute(s, claim(d, replaces=first, why="new scope check", fact="rechecked result"))[
            "id"
        ]
        execute(s, use(second))
        view, _ = preview(s, stop(d))
        assert view["affected"] == [dict(role=1, id=second)]
        old, current = view["uses"]
        assert old["claims"] == old["archived_claims"] == [first]
        assert current["claims"] == [second] and "archived_claims" not in current
