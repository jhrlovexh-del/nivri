from types import SimpleNamespace

import pytest

from nivri import field_feedback, records, transfer
from nivri import field_study as study
from nivri import table_watch as watch
from nivri import workshop as w


def data(start=0):
    return (
        "reading,display\n"
        + "".join(f"{i},{'R' + str(i) if i % 7 else ''}\n" for i in range(start, start + 96))
    ).encode()


def test_boundary_and_collision(tmp_path):
    source = tmp_path / "shared"
    source.mkdir()
    path = source / "readings.csv"
    path.write_bytes(data())
    folder, seal = watch.freeze(source, tmp_path / "output")
    assert watch.freeze(source, tmp_path / "output") is None
    original, notes = watch.verify(folder, seal, judge=True)
    public, _ = watch.verify(folder, seal, judge=False)
    header, visible = records.read_table(public)
    assert 12 < len(visible) < 96
    assert not records.split(visible)[1]
    assert path.read_bytes() == original
    assert records.training(original) == public
    ranking = records.shortlist(header, visible)
    assert ranking == records.shortlist(*records.read_table(original))
    assert ranking[0]["signals"][0]["field"] == "reading"
    with pytest.raises(ValueError, match="projection"):
        records.examine(header, visible, "reading", ["reading"])
    with pytest.raises(ValueError, match="conflict"):
        records.examine(
            header, visible + [["1", "a"], ["1", "b"], ["1", "c"], ["1", "d"]], "display", ["reading"]
        )
    (folder / "original.csv").write_bytes(data(3))
    with pytest.raises(ValueError, match="holdout"):
        watch.verify(folder, seal, judge=True)


def test_existing_value_is_neither_an_open_gap_nor_an_independent_case():
    rows = [["key", ""]]
    while records.split(rows)[1]:
        rows[0][0] += "x"
    label = "value"
    while not records.split([[rows[0][0], label]])[1]:
        label += "y"
    rows.append([rows[0][0], label])
    _, missing, blind = records.examine(["source", "target"], rows, "target", ["source"])
    assert not missing and not blind()


@pytest.mark.parametrize("raises", [False, True])
def test_independent_gate_and_transfer_rejection(tmp_path, monkeypatch, raises):
    model = SimpleNamespace(model="stub")
    prompts = []

    def structured(model, task, data, fields):
        prompts.append(data)
        if "target" in fields:
            return dict(
                target="display",
                inputs=["reading"],
                value="audit",
                query="reading",
                decision="investigate",
            )
        return dict(
            hypothesis="source",
            alternative="constant",
            index=0,
            prediction="never",
            rival="R" + data["trials"][0],
        )

    monkeypatch.setattr(study.investigate, "structured", structured)

    def generate(spec, model, attempts, **kw):
        revision = "seed" in kw and kw["seed"] is not None
        if revision:
            assert kw["seed"]["case"] == spec["examples"][-1]
        else:
            assert kw["hypothesis"] == "constant"
        return dict(
            selected=0,
            history=[dict(source="revision" if revision else "candidate")],
            goal=spec["goal"],
            examples=spec["examples"],
            conjectures=[],
            image=w.IMAGE,
            model=model.model,
        )

    monkeypatch.setattr(w, "develop", generate)
    state = {"wrong": False}

    def execute(source, x, *, batch=False):
        if batch:
            if raises and state["wrong"] and source == "candidate":
                return dict(
                    actual=[dict(error="IndexError") if i in hidden else execute(source, i) for i in x]
                )
            return dict(actual=[execute(source, i) for i in x])
        if raises and state["wrong"] and source == "candidate" and x in hidden:
            return dict(error='File "candidate.py", line 2, in solve\nIndexError: out of bounds\n')
        return dict(
            actual="bad" if state["wrong"] and source == "candidate" and x in hidden else "R" + x
        )

    monkeypatch.setattr(w, "execute", execute)
    root = tmp_path / "project"
    root.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    library = work / "tools.sqlite"
    for start in [0, 1000]:
        raw = data(start)
        header, rows = records.read_table(raw)
        observed, pending, held = records.examine(header, rows, "display", ["reading"])
        hidden = {x for x, y in held()}
        training = records.training(raw)
        table = root / f"{start}.csv"
        table.write_bytes(raw)
        report = study.study(
            training,
            "Use the reading column as source.",
            model,
            library,
            lineage=w.digest(str(table.resolve())),
        )
        assert report["experiment"]["supported"] == "alternative"
        assert not set(prompts[-1]["trials"]).intersection(hidden)
        assert report["sources"][0]["line"] == 1
        assert report["transfer"]["mode"] == ("new" if not start else "reuse")
        with pytest.raises(ValueError, match="changed"):
            study.judge(raw, "changed", report, library)
        state["wrong"] = bool(start)
        result = study.judge(raw, "Use the reading column as source.", report, library)
        if start:
            assert not result["passed"] and "skipped_on" in result["transfer"]
            assert "suggestions" not in result
            assert "counterexample" in result
            if raises:
                assert result["failure"]["error"] == "IndexError"
            corrected = study.repair_candidate(
                training, "Use the reading column as source.", model, report, result
            )
            verdict = study.judge(raw, "Use the reading column as source.", corrected, library)
            assert verdict["passed"] and verdict["regression_cases"] == result["cases"]
            assert verdict["suite"] != result["suite"] and verdict["cases"] >= 8
        else:
            assert result["passed"] and result["cases"] >= 8
            for proposal in result["suggestions"]:
                original = rows[proposal["record"] - 1]
                assert (
                    proposal["unverified"]
                    and original[1] == ""
                    and proposal["value"] == "R" + original[0]
                )
            first = result["suggestions"][0]["record"] - 1
            changed = rows[first][0]
            rows[first][1] = "contradiction"

            def publish(rows):
                table.write_text("reading,display\n" + "".join(",".join(r) + "\n" for r in rows))

            publish(rows + [rows[first]])
            assert field_feedback.reconcile(root, work) == []
            publish(rows[::-1])
            feedback = field_feedback.reconcile(root, work)
            assert len(feedback) == 1 and feedback[0]["prior_conflict"]
            assert not feedback[0]["agreement"]
            assert field_feedback.reconcile(root, work) == []
            meta, tool, seed = transfer.choose(
                library, [[changed, "R" + changed]], "probe", report["transfer"]["api"]
            )
            assert not tool and not seed and not meta["compared"]


def test_observation_never_launches_for_unchanged_or_stopped(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    work = tmp_path / "work"
    (root / "input.csv").write_bytes(data())
    watch.freeze(root, work)

    def fail():
        raise AssertionError("unexpected container preflight")

    monkeypatch.setattr(watch.intake, "check_runtime", fail)
    monkeypatch.setattr(w.LocalModel, "configured", lambda: True)
    assert list(watch.observe(root, work)) == [dict(state="no new opportunity")]
    (work / "STOP").touch()
    (root / "input.csv").write_bytes(data(100))
    assert not list(watch.observe(root, work))


def test_observation_delivers_only_after_assessment(tmp_path, monkeypatch):
    source = tmp_path / "public"
    source.mkdir()
    table = source / "table.csv"
    table.write_bytes(data())
    model = w.LocalModel("test", 10001)
    monkeypatch.setattr(w.LocalModel, "configured", lambda: model)
    monkeypatch.setattr(watch.intake, "check_runtime", lambda: dict(ready=True))
    phases = []

    def invoke(folder, seal, digest, previous):
        assert not (folder / "verified.json").exists()
        result = watch.phase(folder, seal, digest, previous)
        phases.append(result["state"])
        return result

    monkeypatch.setattr(watch, "invoke", invoke)

    def ask(model, instructions, payload, *, schema=None, limit=None):
        if schema and "target" in schema["properties"]:
            return w.pack(
                dict(
                    target="display",
                    inputs=["reading"],
                    value="check",
                    query="reading",
                    decision="investigate",
                )
            )
        if schema:
            return w.pack(
                dict(
                    hypothesis="format",
                    alternative="constant",
                    index=0,
                    prediction="R" + payload["trials"][0],
                    rival="other",
                )
            )
        if "edge case" in instructions:
            return w.pack([["200", "R200"]])
        return "fixture"

    def execute(source, x, *, batch=False):
        assert source == "fixture"
        if batch:
            return dict(actual=[execute(source, v) for v in x])
        return dict(actual="R" + x)

    monkeypatch.setattr(w, "ask", ask)
    monkeypatch.setattr(w, "execute", execute)
    work = tmp_path / "out"
    [result] = watch.observe(source, work)
    assert phases == ["candidate", "verified"]
    folder = work / result["folder"]
    tool = w.load(folder / "verified.json")
    assert tool["conjectures"] == [["200", "R200"]]
    assert tool == w.load(folder / "study.json")["tool"]
    assert w.load(folder / "judgment.json")["passed"]
    assert table.read_bytes() == data()
    assert not field_feedback.audit(source, work)
    table.write_bytes(data() + b"500,R500\n")
    [checked] = field_feedback.audit(source, work)
    assert checked["state"] == "consistent" and checked["cases"] == 1
    assert not field_feedback.audit(source, work)
    table.write_bytes(data() + b"500,R500\n501,other\n")
    [changed] = field_feedback.audit(source, work)
    assert changed["state"] == "suspended" and changed["cases"] == 1
    assert not field_feedback.audit(source, work)
    meta = w.load(folder / "study.json")["transfer"]
    with transfer.lib.library(work / "tools.sqlite") as db:
        assert field_feedback.disallowed(db, meta, checked["tool"])
        assert not field_feedback.disallowed(db, dict(api="other-project"), checked["tool"])
        assert not transfer.fresh(db, [["500", "R500"], ["501", "other"]])
