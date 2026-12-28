"""Synthetic regressions. Public field outcomes are recorded separately."""

import json
import threading

import pytest

from nivri import field_checks, field_intake, field_synthesis, field_team, maintenance_study, workshop
from nivri.store import database, digest


def test_reject_rollback_or_tree_changes():
    before = dict(files=2, tree="a", source="raw", installed=True, failures=1)
    fixed = dict(before, source="changed", failures=0)
    accept = maintenance_study.acceptable
    assert accept(before, fixed, before)
    assert not accept(before, dict(fixed, tree="other"), before)
    assert not accept(before, dict(fixed, files=1), before)
    assert not accept(before, fixed, fixed)
    assert not accept(before, before, before)
    assert not accept(before, dict(fixed, installed=False), before)


def test_public_sourcing_excludes_history_and_tests():
    rows = list(
        field_intake.candidates(
            "### Text Processing\n[a1](https://github.com/o/a1)\n[b2](https://github.com/o/b2)\n### Other\n[c3](https://github.com/o/c3)",
            {"names": ["o/a1"]},
        )
    )
    assert [x["project"] for x in rows] == ["b2"]
    assert field_checks.implementation("lib/cli.py")
    for path in ["lib/tests/run.py", "test_code.py", "lib/body_test.py"]:
        assert not field_checks.implementation(path)


def test_member_line_and_composed_search(monkeypatch):
    # Exercise the trusted search program on literal test strings, never on an upstream module.
    def fixture(program, data):
        assert program == field_synthesis.SEARCH
        scope = {}
        exec(program, scope)
        return dict(actual=scope["solve"](data))

    monkeypatch.setattr(workshop, "execute", fixture)
    code = r"value = 'a\q'"
    answer = r"value = 'a\\q'"
    response = dict(seat="editor", reply=dict(text="```python\n" + answer + "\n```", finish="stop"))
    fixed, plan = field_synthesis.synthesize(code, [response], {})
    assert fixed == answer and plan["steps"][0]["seat"] == "editor"
    wrong = dict(seat="challenger", reply=dict(text="value = 123", finish="stop"))
    _, plan = field_synthesis.synthesize(code, [wrong], {})
    assert not plan["steps"][0]["seat"]
    # A literal containing both a meaningful escape and multiple warnings.
    text = "x = '''start\n" + r"\n \q \q" + "\nend'''\n"
    fixed, plan = field_synthesis.synthesize(text, [], {})
    assert plan["steps"][0]["method"] == "compose"
    assert fixed.count("\n") == text.count("\n")


def test_scoped_roster_and_separate_submissions(tmp_path, monkeypatch):
    db = tmp_path / "lab.sqlite3"
    keys = []
    with database(db) as s:
        for i in range(2):
            target = dict(model="unit" + str(i), port=19000 + i, tokens=64, timeout=5)
            keys.append(digest(target))
            s.put("local_target", keys[-1], target=target)
    with pytest.raises(ValueError):
        field_team.select(db, [keys[0]] * 2)
    assignments = field_team.assign(field_team.select(db, keys), {})
    barrier = threading.Barrier(2)

    def infer(body, control):
        assert "previous answer" not in json.dumps(body)
        barrier.wait(3)
        return dict(finish="stop", text="previous answer")

    monkeypatch.setattr(field_team.provider, "infer", infer)
    results = field_team.dispatch(db, assignments, {"source_line": "input"}, tmp_path, True)
    assert workshop.load(tmp_path / "reveal.json") == [workshop.digest(r) for r in results]
    with database(db) as s:
        row = s.last("local_target", keys[0])
        s.put("local_target", keys[0], target=row["target"], paused=True)
    with pytest.raises(ValueError):
        field_team.select(db, keys)


def test_modified_lesson_is_not_an_accepted_outcome(tmp_path):
    folder = tmp_path / "scheduled"
    folder.mkdir()
    (folder / "result.json").write_text('{"accepted":false}')
    for name in ["input", "decision"]:
        (tmp_path / (name + ".json")).write_text("{}")
    with pytest.raises(ValueError):
        maintenance_study.verify_lesson(tmp_path)


def test_identical_releases_and_counterexamples_bound_the_recommendation():
    from nivri.maintenance_review import recommend

    row = dict(identical=True, fastest="tools", used_lesson=True)
    cohort = [dict(row, project=str(i), archive=str(i)) for i in range(3)]
    assert recommend(cohort)["tools_first"]
    assert not recommend(cohort + [dict(row, identical=False)])["tools_first"]
    assert not recommend([cohort[0]] * 3)["tools_first"]
    assert not recommend([row, row, dict(row, identical=False)])["tools_first"]
    assert not recommend([row, row, dict(row, fastest="scheduled")])["tools_first"]
    assert not recommend(cohort[:2] + [dict(cohort[2], fastest="scheduled")])["tools_first"]


def test_defer_calls_until_search_exhausts_its_share(tmp_path, monkeypatch):
    from nivri import isolated_release

    root = tmp_path
    folder = root / "transfer"
    folder.mkdir()
    job = dict(path="example.py", issue={"source_line": "x"})
    calls = []

    def synthesize(text, replies, learned, limit):
        calls.append((len(replies), limit))
        if not replies:
            return text, dict(trials=96, blocked="budget")
        return "better", dict(trials=1, steps=[dict(seat=None, method="duplicate")])

    monkeypatch.setattr(field_synthesis, "synthesize", synthesize)
    monkeypatch.setattr(isolated_release, "archive", lambda raw: {"example.py": b"source"})
    monkeypatch.setattr(isolated_release, "build", lambda *_: ("unit.whl", b"new"))
    monkeypatch.setattr(field_team, "dispatch", lambda *_: [dict(reply={"error": "bad"})])
    monkeypatch.setattr(
        field_checks,
        "inspect",
        lambda raw, _: dict(
            files=1, tree="same", source=raw.hex(), installed=True, failures=int(raw != b"new")
        ),
    )
    result = maintenance_study.experiment(
        None,
        [],
        root,
        folder,
        b"old",
        dict(filename="old.whl", version="1.0"),
        [job],
        "transfer",
        {},
        True,
    )
    assert calls == [(0, 96), (1, 32)]
    assert result["trials"] == 97
    assert result["responses"] == 0 and not result["contributions"]


def test_request_hash_conflict_blocks_attribution(tmp_path):
    from nivri.maintenance_review import ledger

    folder = tmp_path / "ordinary"
    folder.mkdir()
    assignment = dict(seat="editor", key="a")
    field_intake.save(folder / "assignments.json", [assignment])
    field_intake.save(
        folder / "editor-request.json",
        dict(assignment=assignment, request={"x": "changed"}, request_hash=digest({"x": "old"})),
    )
    field_intake.save(
        folder / "editor-reply.json", dict(seat="editor", key="a", request_hash=digest({"x": "old"}))
    )
    with pytest.raises(ValueError, match="request mismatch"):
        ledger(folder, {})
