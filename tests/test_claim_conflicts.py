"""A once-blocked project reference must not revive a previous authorization."""

from datetime import timedelta

import pytest
from test_dispatch import draft
from test_handoff import confirm
from test_model import fixture
from test_project_knowledge import claim, recall, stop

from nivri.connect import agent
from nivri.handoff import live
from nivri.service import execute
from nivri.store import database, export_file, restore_file


def another(s, d):
    note = execute(
        s,
        dict(
            op="note",
            key=d["key"],
            role=1,
            expected=d["expected"],
            kind="evidence",
            message="second count",
        ),
    )
    return dict(d, evidence=[note["id"]])


@pytest.mark.parametrize("removal", ["withdraw", "retire", "correct", "expire"])
@pytest.mark.parametrize("first", [True, False])
def test_losing_a_conflicting_source_does_not_reopen_work(tmp_path, removal, first):
    db, d = fixture(tmp_path)
    with database(db) as s:
        rival = another(s, d)

        def one():
            return execute(s, claim(d))["id"]

        def two():
            return execute(s, claim(rival, fact="32 usable", days=1))["id"]

        if first:
            fact = one()
            job = confirm(s, dict(draft(d), memory_ids=[fact]))["id"]
            assert live(s, job)["status"] == "ready"
            other = two()
        else:
            other = two()
            fact = one()
        assert {x["state"] for x in recall(s, project="demo")["verify"]} == {"conflict"}
        if first:
            assert live(s, job)["status"] == "stale"
        if removal == "withdraw":
            confirm(s, stop(rival))
        elif removal == "retire":
            execute(s, dict(op="retire", key="usable", role=1, replaces=other, why="retracted"))
        elif removal == "correct":
            execute(
                s,
                dict(
                    op="revise_evidence",
                    key=d["key"],
                    role=1,
                    expected=d["expected"],
                    replaces=rival["evidence"][0],
                    message="35 usable",
                    source="third count",
                    why="recount",
                ),
            )
        else:
            s.now += timedelta(days=2)
        now = s.now
        export_file(s, tmp_path / "before")
    for source in (db, tmp_path / "copy"):
        with database(source) as s:
            s.now = now
            if source != db:
                restore_file(s, tmp_path / "before")
            r = recall(s, project="demo")
            assert not r["usable"]
            survivor = next(row for row in r["verify"] if row["id"] == fact)
            assert survivor["state"] == "recheck" and survivor["conflict_with"] == other
            if first:
                assert live(s, job)["status"] == "stale"
                assert agent(s, 1, dict(op="handoff_list")) == []
                with pytest.raises(ValueError):
                    agent(s, 1, dict(op="handoff_claim", job=job))
            fresh = execute(s, claim(d, replaces=fact, why="independent recount"))["id"]
            assert [x["id"] for x in recall(s, project="demo")["usable"]] == [fresh]
            if first:
                assert live(s, job)["status"] == "stale"
            new = confirm(s, dict(draft(d), message="New review", memory_ids=[fresh]))["id"]
            assert live(s, new)["status"] == "ready"


@pytest.mark.parametrize(
    "before", ["retire", "withdraw", "expire", "replace", "same", "other_scope", "other_role"]
)
def test_no_hold_without_overlap_or_disagreement(tmp_path, before):
    db, d = fixture(tmp_path)
    with database(db) as s:
        rival = another(s, d)
        old = execute(
            s, claim(rival, fact="45 samples usable" if before == "same" else "32 usable", days=1)
        )["id"]
        later = claim(d)
        if before == "retire":
            execute(s, dict(op="retire", key="usable", role=1, replaces=old, why="stopped"))
        elif before == "withdraw":
            confirm(s, stop(rival))
        elif before == "expire":
            s.now += timedelta(days=1)
        elif before == "replace":
            later.update(replaces=old, why="correction")
        elif before == "other_scope":
            later.update(scope="other")
        elif before == "other_role":
            later.update(role=2)
        fact = execute(s, later)["id"]
        r = execute(s, dict(op="recall", role=later["role"], key="usable", project="demo"))
        assert fact in [x["id"] for x in r["usable"]]
