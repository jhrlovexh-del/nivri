"""A project label can return, its former permissions and source claims cannot."""

import pytest
from test_claim_conflicts import another
from test_model import answer, fixture, wait
from test_project_knowledge import claim, recall, stop
from test_revision import revise

from nivri import provenance
from nivri.engine import LocalModel, Runtime, runs
from nivri.references import choices
from nivri.service import execute, state
from nivri.store import database, export_file, restore_file


def advance(s, d, version):
    p = execute(
        s,
        dict(
            op="advance",
            role=1,
            key=d["key"],
            expected=d["expected"],
            stage=0,
            version=version,
            reason="audit",
            proof="check source",
        ),
    )
    return dict(d, expected=p["id"])


def test_reused_label_does_not_reopen_old_work_or_block_fresh_evidence(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        old = s.by_id("remember", execute(s, claim(d))["id"])
        d = advance(s, d, "v1")
        assert recall(s, project="demo")["usable"][0]["id"] == old["id"]
        d = advance(s, d, "v2")
        assert not recall(s, project="demo")["usable"]
        d = advance(s, d, "v1")
        view = recall(s, project="demo")
        assert not view["usable"] and view["verify"][0]["invalid_sources"] == d["evidence"]
        assert not execute(s, dict(op="context", project="demo", role=1))["active"]
        assert not choices(s, 1, s.last("project", "demo"))
        with pytest.raises(ValueError):
            execute(
                s,
                dict(
                    op="reuse",
                    role=1,
                    project="demo",
                    key=old["key"],
                    entry=old["id"],
                    version=old["version"],
                    target="new task",
                    proof="checked",
                ),
            )
        with pytest.raises(ValueError):
            execute(s, claim(d))
        with pytest.raises(ValueError):
            provenance.preview(s, stop(d))
        replacement = another(s, d)
        with pytest.raises(ValueError):
            execute(s, claim(replacement, evidence_ids=d["evidence"] + replacement["evidence"]))
        new = execute(s, claim(replacement, fact="38 usable"))
        export_file(s, tmp_path / "events")
    with pytest.raises(ValueError):
        revise(db, d)
    with database(tmp_path / "copy") as s:
        restore_file(s, tmp_path / "events")
        view = recall(s, project="demo")
        assert [r["id"] for r in view["usable"]] == [new["id"]]
        assert "conflict_with" not in view["verify"][0]
        assert s.by_id("remember", old["id"])["fact"] == old["fact"]
        assert s.by_id("note", d["evidence"][0])["message"] == "sample 45 of 50"


def test_pre_fix_stale_binding_cannot_create_a_false_conflict(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        old = s.by_id("remember", execute(s, claim(d))["id"])
        rival = execute(s, claim(another(s, d), fact="40 usable"))
        d = advance(s, advance(s, d, "v2"), "v1")
        fresh = execute(s, claim(another(s, d), fact="38 usable"))
        # Older exports can also contain a late binding to a prior release's evidence.
        legacy = {k: v for k, v in old.items() if k not in {"id", "key", "at"}}
        late = s.put("remember", old["key"], **legacy)
        export_file(s, tmp_path / "legacy")
    with database() as s:
        restore_file(s, tmp_path / "legacy")
        view = recall(s, project="demo")
        assert [r["id"] for r in view["usable"]] == [fresh["id"]]
        conflicts = {r["id"]: r.get("conflict_with") for r in view["verify"]}
        assert conflicts == {old["id"]: rival["id"], rival["id"]: old["id"], late["id"]: None}


def test_direct_model_source_and_claim_are_stale_after_label_returns(tmp_path):
    db, d = fixture(tmp_path)
    excerpt = "45 samples [777]"
    d["evidence"] = [revise(db, d, message=excerpt)["id"]]

    def quote(body, control):
        return dict(answer(body, control), text=f"> {excerpt}")

    rt = Runtime(LocalModel("unit", 8001), infer=quote)
    permit = rt.action(db, "personal", d)["permit"]
    rt.action(db, "personal", dict(d, op="model_run", permit=permit))
    original = wait(db)
    with database(db) as s:
        old = execute(s, claim(d))
        d = advance(s, advance(s, d, "v2"), "v1")
        row = runs(s)[0]
        assert row["outdated"] and row["missing_evidence"] and not row["current_evidence"]
        assert row["text"] == original["text"] and row["evidence"] == d["evidence"]
        assert row["quoted_labels"] == original["quoted_labels"] == ["[777]"]
        assert not row["unmatched"]
        source = next(x for x in state(s)["notes"] if x["id"] == d["evidence"][0])
        assert source["release_ended"] and "release_ended" not in s.by_id("note", source["id"])
        fresh = another(s, d)
    for request in (
        d,
        dict(fresh, role=1, memory_ids=[old["id"]]),
        dict(fresh, revisit=original["id"]),
    ):
        with pytest.raises(ValueError):
            rt.action(db, "personal", request)
    assert rt.action(db, "personal", fresh)["messages"]
