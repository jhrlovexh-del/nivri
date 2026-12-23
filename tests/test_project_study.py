"""Project evidence, automatic local checks and owner-controlled reuse. Synthetic data only."""

import json
import random
import subprocess
import sys

import pytest
from test_model import fixture

from nivri.service import execute, state
from nivri.store import database


def batch(seed, *, offset=9, count=24, error=None):
    rng = random.Random(seed)
    rows = ["input,noise,total"]
    for i in range(count):
        x, y = rng.randrange(500), rng.randrange(500)
        rows.append(f"{x},{y},{x * 2 + y + offset + (i == error)}")
    return "\n".join(rows)


def add(s, data, key="demo", kind="evidence"):
    return execute(
        s,
        dict(
            op="note", key=key, role=1, kind=kind, message=data, expected=s.last("project", key)["id"]
        ),
    )["id"]


def command(s, row, op):
    return execute(
        s,
        dict(
            op="study_" + op,
            key=row["key"],
            study=row["id"],
            revision=row["revision"],
            expected=s.last("project", row["key"])["id"],
        ),
    )


def test_project_evidence_yields_working_tool_and_independent_challenge(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        note = add(s, batch(41))
        (study,) = state(s)["studies"]
        assert study["note"] == note and study["status"] == "candidate"
        assert study["checked"] == 6 and study["baseline"] > 0
        suggestion = execute(s, dict(op="next_step", key="demo", expected=d["expected"]))
        assert suggestion["study"] == study["id"] and not suggestion["launch"]
        assert all(x["role"] != 1 for x in suggestion["reviewers"])
        program = command(s, study, "tool")["source"]
        assert "input,noise" not in program and batch(41).splitlines()[1] not in program
        tool = tmp_path / "check.py"
        tool.write_text(program, encoding="utf8")
        data = tmp_path / "trial.csv"
        for text, code in [
            (batch(5), 0),
            (batch(6, error=13), 1),
            (batch(7).replace("noise", "other"), 2),
        ]:
            data.write_text(text, encoding="utf8")
            result = subprocess.run(
                [sys.executable, "-I", str(tool), str(data)], capture_output=True, text=True, timeout=5
            )
            assert result.returncode == code
            if code == 1:
                assert json.loads(result.stdout)[0]["row"] == 15


def new_project(s, key, mode="collab"):
    execute(s, dict(op="project", role=1, key=key, title=key, goal="inspect", mode=mode, version="v1"))


def latest(s, key="demo"):
    return next(row for row in state(s)["studies"] if row["key"] == key)


def test_refutation_adapts_from_prefix_but_never_tunes_on_holdout(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        add(s, batch(42))
        before = latest(s)
        add(s, batch(43, offset=27))
        revised = latest(s)
        assert revised["status"] == "revised" and revised["previous"]["row"] == 2
        assert revised["checked"] == 6 and revised["parent"] == before["id"]
        assert revised["explanation"] != before["explanation"]
        assert revised["prior_misses"] == revised["checked"] == 6 and revised["misses"] == 0
        add(s, batch(44, offset=27, count=9))
        reused = latest(s)
        assert reused["status"] == "reused" and reused["explanation"] == revised["explanation"]
        add(s, batch(45, offset=27, error=22))
        failed = latest(s)
        assert failed["status"] == "refuted" and failed["first"]["row"] == 24
        assert failed["explanation"] == revised["explanation"]
        for x in [before, reused, failed]:
            with pytest.raises(ValueError):
                command(s, x, "tool")
        assert not list(s.get("practice")) and not list(s.get("handoff"))


def test_scope_overlap_controls_and_revocation(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        add(s, batch(50))
        source = latest(s)
        add(s, batch(50).replace(",", "\t"))
        assert latest(s)["id"] == source["id"]
        new_project(s, "second")
        add(s, batch(60, count=7), "second")
        assert len(state(s)["studies"]) == 1
        command(s, source, "share")
        add(s, batch(50, count=6), "second")
        assert len(state(s)["studies"]) == 1
        add(s, batch(61, count=7), "second")
        other = latest(s, "second")
        assert other["status"] == "reused" and other["origin"] == "demo"
        with pytest.raises(ValueError):
            command(s, other, "share")
        add(s, batch(66, count=8), "second")
        with pytest.raises(ValueError):
            command(s, latest(s, "second"), "share")
        with pytest.raises(ValueError):
            command(s, source, "stop")
        command(s, latest(s), "unshare")
        assert len(state(s)["studies"]) == 1
        with pytest.raises(ValueError):
            command(s, other, "tool")
        command(s, latest(s), "share")
        assert len(state(s)["studies"]) == 1
        command(s, latest(s), "stop")
        assert not latest(s)["usable"]
        add(s, batch(62))
        assert latest(s)["id"] == source["id"]
        command(s, latest(s), "resume")
        assert latest(s)["usable"] and not latest(s)["shared"]


def test_only_live_numeric_evidence_and_owner_initiated_delivery(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        for kind in ("note", "proposal", "question"):
            add(s, batch(71), kind=kind)
        for data in (
            batch(72, count=4),
            batch(73).replace("input", "0"),
            batch(74) + "\nnan,2,3",
            batch(75) + "\n1,2,3\n1,2,3",
        ):
            add(s, data)
        assert not state(s)["studies"]
        new_project(s, "practice", "core")
        add(s, batch(76), "practice")
        held = latest(s, "practice")
        assert held["status"] == "practice" and "explanation" not in held
        with pytest.raises(ValueError):
            command(s, held, "tool")
        command(s, held, "run")
        assert latest(s, "practice")["status"] == "candidate"
        add(s, batch(77, count=9), "practice")
        command(s, latest(s, "practice"), "run")
        assert latest(s, "practice")["status"] == "reused"
        assert not list(s.get("practice"))


def test_replacements_and_withdrawal_invalidate_dependent_results(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        original = add(s, batch(77))
        add(s, batch(78, count=8))
        old = latest(s)
        updated = execute(
            s,
            dict(
                op="revise_evidence",
                role=1,
                key="demo",
                expected=d["expected"],
                replaces=original,
                why="new instrument",
                source="new",
                message=batch(79),
            ),
        )
        assert latest(s)["note"] == updated["id"]
        with pytest.raises(ValueError):
            command(s, old, "tool")
        s.put(
            "withdrawal", "demo", note=updated["id"], why="unreliable source", project_id=d["expected"]
        )
        assert not state(s)["studies"]


def test_untrusted_saved_expression_is_never_emitted():
    from nivri.study_formula import program

    with pytest.raises(ValueError):
        program(dict(column=1, offset=0.0, terms=[["r[0] or run()", 2.0]]), ["a", "b"])


def test_permutation_preserves_lineage_and_paired_holdout(tmp_path):
    def reorder(data):
        return "\n".join(
            ",".join((c, b, a)) for a, b, c in (line.split(",") for line in data.splitlines())
        )

    db, _ = fixture(tmp_path)
    with database(db) as s:
        data = batch(9281)
        add(s, data)
        command(s, latest(s), "share")
        new_project(s, "other")
        add(s, reorder(batch(9282, count=8)), "other")
        x = latest(s, "other")
        assert x["status"] == "reused" and x["permutation"] == [2, 1, 0]
        assert x["explanation"].startswith("total")
        add(s, reorder(data), "other")
        assert latest(s, "other")["id"] == x["id"]
        add(s, reorder(batch(9283)), "other")
        pair = latest(s, "other")["shadow"]
        assert pair["size"] == 6 and pair["prior"] == pair["fresh"] == 0
        command(s, latest(s), "unshare")
        assert len(state(s)["studies"]) == 1
