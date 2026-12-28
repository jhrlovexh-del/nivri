"""A source correction suspends linked claims, not the underlying history."""

import threading

import pytest
from test_dispatch import draft
from test_handoff import confirm
from test_model import answer, fixture, wait
from test_revision import revise

from nivri.connect import agent
from nivri.engine import LocalModel, Runtime, runs
from nivri.handoff import live
from nivri.owner import OwnerChanges
from nivri.references import choices
from nivri.service import execute, state
from nivri.store import database, encode, export_file, restore_file


def claim(d, **kw):
    return (
        dict(
            op="remember",
            layer="knowledge",
            role=1,
            key="usable",
            intent="confirmed",
            fact="45 samples usable",
            source="Audit 1",
            scope="one experiment",
            version="source-9",
            confidence="medium",
            limitation="synthetic only",
            days=12,
            recheck="after recount",
            project=d["key"],
            project_version="v1",
            evidence_ids=d["evidence"],
        )
        | kw
    )


def stop(d):
    return dict(
        op="withdraw_evidence",
        key=d["key"],
        expected=d["expected"],
        note=d["evidence"][0],
        why="duplicate rows",
    )


def recall(s, **kw):
    return execute(s, dict(op="recall", key="usable", role=1, **kw))


def test_project_source_is_not_global_and_source_version_is_independent(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        saved = execute(s, claim(d))
        assert not recall(s)["usable"] and not recall(s, project="unrelated")["usable"]
        row = recall(s, project="demo")["usable"][0]
        assert (
            row["project_version"] == "v1"
            and row["version"] == "source-9"
            and row["evidence_ids"] == d["evidence"]
        )
        assert not execute(s, dict(op="recall", role=2, key="usable", project="demo"))["usable"]
        assert [r["id"] for r in choices(s, 1, s.last("project", "demo"))] == [saved["id"]]
        reuse = dict(
            op="reuse",
            key="usable",
            role=1,
            entry=saved["id"],
            version="source-9",
            target="task",
            proof="checked",
        )
        with pytest.raises(ValueError):
            execute(s, reuse)
        execute(s, dict(reuse, project="demo"))
        job = confirm(s, dict(draft(d), memory_ids=[saved["id"]]))["id"]
        assert live(s, job)["status"] == "ready"
        assert "45 samples usable" not in encode(state(s)["notes"])
    new = revise(db, d)
    with database(db) as s:
        result = recall(s, project="demo")
        assert not result["usable"] and result["verify"][0]["invalid_sources"] == d["evidence"]
        with pytest.raises(ValueError):
            execute(s, dict(reuse, project="demo"))
        assert live(s, job)["status"] == "stale"
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="handoff_claim", job=job))
        note = next(x for x in state(s)["notes"] if x["id"] == d["evidence"][0])
        assert note["claims"] == [dict(id=saved["id"], role=1, state="recheck")]
        fixed = execute(
            s, claim(d, evidence_ids=[new["id"]], replaces=saved["id"], why="recount", fact="38 usable")
        )
        assert [v["id"] for v in recall(s, project="demo")["usable"]] == [fixed["id"]]
        assert live(s, job)["status"] == "stale"


@pytest.mark.parametrize(
    "bad",
    [
        dict(project="wrong"),
        dict(project_version="new"),
        dict(evidence_ids=[]),
        dict(evidence_ids=[True]),
        dict(evidence_ids=[98765]),
        dict(intent="example"),
        dict(project=""),
        dict(evidence_ids="all"),
    ],
)
def test_invalid_links_never_fall_back_to_global(tmp_path, bad):
    db, d = fixture(tmp_path)
    with database(db) as s:
        with pytest.raises(ValueError):
            execute(s, claim(d, **bad))
        assert not list(s.get("remember"))


def test_withdrawal_checks_preview_dependencies_and_reopen(tmp_path):
    db, d = fixture(tmp_path)
    gate = OwnerChanges()
    change = stop(d)
    rt = Runtime(LocalModel("fixture", 8111), infer=answer)
    before = rt.action(db, "personal", d)
    with database(db) as s:
        with pytest.raises(ValueError):
            execute(s, change)
        with pytest.raises(ValueError):
            agent(s, 1, change)
        view = gate.action(s, "personal", dict(op="owner_preview", change=change))
        saved = execute(s, claim(d))["id"]
        with pytest.raises(ValueError):
            gate.action(s, "personal", dict(op="owner_confirm", change=change, permit=view["permit"]))
        updated = gate.action(s, "personal", dict(op="owner_preview", change=change))
        assert updated["view"]["affected"] == [dict(id=saved, role=1)]
        result = confirm(s, change)
        with pytest.raises(ValueError):
            confirm(s, change)
        export_file(s, tmp_path / "snapshot")
    with database() as s:
        restore_file(s, tmp_path / "snapshot")
        assert not recall(s, project="demo")["usable"]
        old = next(x for x in state(s)["notes"] if x["id"] == change["note"])
        assert old["withdrawn"] == result["id"] and old["message"] == "sample 45 of 50"
        with pytest.raises(ValueError):
            execute(s, claim(d))
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(d, op="model_run", permit=before["permit"]))
    with pytest.raises(ValueError):
        revise(db, d)


@pytest.mark.parametrize("memory", [True, False])
def test_inflight_source_withdrawal(tmp_path, memory):
    db, d = fixture(tmp_path)
    with database(db) as s:
        fact = execute(s, claim(d))["id"]
    ask = dict(d, role=1, evidence=[], memory_ids=[fact]) if memory else d
    entered = threading.Event()
    resume = threading.Event()

    def slow(b, c):
        entered.set()
        resume.wait(6)
        return answer(b, c)

    rt = Runtime(LocalModel("fixture", 8111), infer=slow)
    preview = rt.action(db, "personal", ask)
    if memory:
        assert "45 samples usable" in encode(preview) and "sample 45 of 50" not in encode(preview)
    try:
        rt.action(db, "personal", dict(ask, op="model_run", permit=preview["permit"]))
        assert entered.wait(3)
        with database(db) as s:
            confirm(s, stop(d))
    finally:
        resume.set()
    assert wait(db)["status"] == "stale"
    with database(db) as s:
        row = runs(s)[0]
        assert "text" not in row and row["outdated"]


def test_same_version_other_project_wrong_kind_or_scope_drop(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        peer = execute(
            s, dict(op="project", key="other", role=1, title="other", goal="test", version="v1")
        )
        foreign = execute(
            s, dict(op="note", key="other", role=1, expected=peer["id"], kind="evidence", message="new")
        )["id"]
        note = next(s.get("note", "demo"))["id"]
        for ids in ([foreign], [note], d["evidence"] * 2, [foreign, *d["evidence"]]):
            with pytest.raises(ValueError):
                execute(s, claim(d, evidence_ids=ids))
        row = execute(s, claim(d))
        for remove in ({"evidence_ids"}, {"project"}, {"project", "project_version", "evidence_ids"}):
            with pytest.raises(ValueError):
                execute(
                    s,
                    {
                        k: v
                        for k, v in claim(d, replaces=row["id"], why="changed").items()
                        if k not in remove
                    },
                )
        assert recall(s, project="demo")["usable"][0]["id"] == row["id"]


def test_owner_can_reopen_claim_without_legacy_agent_collecting_it(tmp_path):
    db, d = fixture(tmp_path)
    gate = OwnerChanges()
    with database(db) as s:
        with pytest.raises(ValueError):
            agent(s, 1, claim(d))
        row = execute(s, claim(d))
        view = dict(op="owner_claim", key="demo", expected=d["expected"], role=1, entry=row["id"])
        assert gate.action(s, "personal", view)["fact"] == "45 samples usable"
        for altered in (dict(role=2), dict(key="wrong"), dict(expected=1)):
            with pytest.raises(ValueError):
                gate.action(s, "personal", view | altered)
        for op in ("context", "recall"):
            assert claim(d)["fact"] not in encode(
                agent(s, 1, dict(op=op, project="demo", history=True))
            )
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="retire", key=claim(d)["key"], replaces=row["id"], why="wrong"))
        with pytest.raises(ValueError):
            agent(s, 1, view)


def test_partial_loss_of_a_pair_and_subsequent_withdrawal(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        other = execute(
            s,
            dict(
                op="note",
                key=d["key"],
                role=2,
                expected=d["expected"],
                kind="evidence",
                message="source B",
            ),
        )
        execute(s, claim(d, evidence_ids=d["evidence"] + [other["id"]]))
    rt = Runtime(LocalModel("fixture", 8111), infer=answer)
    view = rt.action(db, "personal", d)
    rt.action(db, "personal", dict(d, op="model_run", permit=view["permit"]))
    assert wait(db)["status"] == "succeeded"
    newer = revise(db, d)
    with database(db) as s:
        confirm(s, stop(dict(d, evidence=[newer["id"]])))
        assert recall(s, project="demo")["verify"][0]["invalid_sources"] == d["evidence"]
        assert runs(s)[0]["missing_evidence"] and not runs(s)[0]["current_evidence"]
        assert not choices(s, 1, s.last("project", "demo"))


def test_member_history_only_shows_reuse_of_unlinked_records(tmp_path):
    from nivri.team import tick

    db, d = fixture(tmp_path)
    question = dict(op="history", key="usable")
    with database(db) as s:
        # Identical member, key and source version. Only the explicit link differs.
        facts = claim(d)
        plain = {
            k: v for k, v in facts.items() if k not in ("project", "project_version", "evidence_ids")
        }
        ordinary = execute(s, plain)
        linked = execute(s, facts)
        use = dict(op="reuse", key="usable", role=1, version=facts["version"])
        execute(s, dict(use, entry=ordinary["id"], target="general", proof="ordinary"))
        execute(
            s,
            dict(use, entry=linked["id"], project=d["key"], target="owner target", proof="owner proof"),
        )
        assert len(execute(s, dict(question, role=1))["reuse"]) == 2
        assert [r["proof"] for r in agent(s, 1, question)["reuse"]] == ["ordinary"]
        assert not agent(s, 2, question)["reuse"]
    new = revise(db, d)
    with database(db) as s:
        tick(s)
        context = dict(op="context", project=d["key"], role=1)
        owner = execute(s, context)
        assert linked["id"] in owner["verify"]
        subject = f"memory.{linked['id']}"
        assert subject in [r["subject"] for r in owner["inbox"]]
        view = agent(s, 1, context)
        assert linked["id"] not in view["verify"]
        assert subject not in [r["subject"] for r in view["inbox"]]
        execute(s, dict(facts, evidence_ids=[new["id"]], replaces=linked["id"], why="updated"))
        assert [r["target"] for r in agent(s, 1, question)["reuse"]] == ["general"]
        assert len(execute(s, dict(question, role=1))["reuse"]) == 2
        export_file(s, tmp_path / "copy")
    with database() as s:
        restore_file(s, tmp_path / "copy")
        assert "owner proof" not in encode(agent(s, 1, question))
        assert len(execute(s, dict(question, role=1))["reuse"]) == 2


def test_history_preserves_normal_shared_use_and_hides_unknown_origin(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        plain = {
            k: v for k, v in claim(d).items() if k not in ("project", "project_version", "evidence_ids")
        }
        row = execute(s, dict(plain, shared=True, authority="public extract"))
        question = dict(op="history", key=row["key"])
        event = agent(
            s,
            2,
            dict(
                op="reuse",
                key=row["key"],
                entry=row["id"],
                version=plain["version"],
                target="notes",
                proof="shared use",
            ),
        )
        execute(s, dict(op="retire", key=row["key"], role=1, replaces=row["id"], why="new source"))
        s.put("reuse", row["key"], role=2, entry=999999, proof="unknown", target="old archive")
        before = s.conn.total_changes
        assert [r["id"] for r in agent(s, 2, question)["reuse"]] == [event["id"]]
        assert len(execute(s, dict(question, role=2))["reuse"]) == 2
        assert s.conn.total_changes == before
