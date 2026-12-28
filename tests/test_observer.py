from types import SimpleNamespace

import pytest

from nivri import observer as obs
from nivri import workshop as w


def data(offset):
    return "key,label\n" + "".join(
        f"entry-{n:05d},label-entry-{n:05d}\n" for n in range(offset, offset + 60)
    )


def setup_fixture(tmp_path, monkeypatch):
    source = tmp_path / "raw.csv"
    source.write_text(data(0))
    doc = tmp_path / "notes"
    doc.write_text("test only")
    monkeypatch.setattr(obs.LocalModel, "configured", lambda: SimpleNamespace(model="fixture"))
    monkeypatch.setattr(obs.field, "experiment", lambda *args: ("test", []))
    monkeypatch.setattr(
        w,
        "develop",
        lambda *args, **kwargs: dict(
            selected=0, history=[dict(source="stub")], conjectures=[], image=w.IMAGE
        ),
    )

    def execute(code, x, *, batch=False):
        if batch:
            return dict(actual=[execute(code, v) for v in x])
        return dict(actual="label-" + x)

    monkeypatch.setattr(w, "execute", execute)
    return tmp_path / "lab", source, doc


def test_reuse_requires_new_unseen_inputs_and_disable_propagates(tmp_path, monkeypatch):
    lab, source, doc = setup_fixture(tmp_path, monkeypatch)
    first = obs.observe(lab, "one", source, doc)
    assert first["state"] == "accepted" and not first["reused"]
    assert obs.manage(lab, "status", None)[0]["last_phase"]["step"] == "judge"
    assert obs.observe(lab, "one", source, doc)["state"] == "unchanged"
    with monkeypatch.context() as m:
        m.setattr(obs.LocalModel, "configured", lambda: pytest.fail("called model before reuse"))
        duplicate = obs.observe(lab, "two", source, doc)
        assert duplicate["state"] == "unverified" and duplicate["receipt"]["rows"] == 0
        assert not (lab / "2" / "checker.json").exists()
        source.write_text(data(100))
        second = obs.observe(lab, "two", source, doc)
        assert second["state"] == "accepted" and second["reused"]
    assert obs.manage(lab, "disable", 1)["disabled"] == [1, 3]
    source.write_text(data(200))
    assert obs.observe(lab, "three", source, doc)["state"] == "disabled"


def test_stop_monitor_at_explicit_budget(tmp_path, monkeypatch):
    lab, source, doc = setup_fixture(tmp_path, monkeypatch)
    events = []

    def tick(_):
        events.append(1)
        if len(events) == 2:
            source.write_text(data(100))

    monkeypatch.setattr(obs.time, "sleep", tick)
    results = list(obs.watch(lab, "one", source, doc, 10, 1, 2))
    assert [r["run"] for r in results] == [1, 2]
    assert len(events) == 2


def test_interrupted_does_not_silently_retry(tmp_path, monkeypatch):
    lab, source, doc = setup_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(obs.LocalModel, "configured", lambda: None)
    with pytest.raises(ValueError, match="no verified"):
        obs.observe(lab, "one", source, doc)
    assert obs.observe(lab, "one", source, doc)["previous"] == "interrupted"


def test_refutation_is_scoped_to_same_evidence_and_expires(tmp_path, monkeypatch):
    lab, source, doc = setup_fixture(tmp_path, monkeypatch)
    calls = []

    def experiment(*args):
        calls.append(True)
        return "", [dict(predicted="bad", observed="actual")] * 2

    monkeypatch.setattr(obs.field, "experiment", experiment)
    monkeypatch.setattr(w, "develop", lambda *args, **kwargs: pytest.fail("unsupported proposal"))
    for i in range(11):
        assert obs.observe(lab, str(i), source, doc)["state"] == "no_candidate"
    assert len(calls) == 1
    obs.observe(lab, "expired", source, doc)
    assert len(calls) == 2
    source.write_text(data(100))
    obs.observe(lab, "new", source, doc)
    assert len(calls) == 3


@pytest.mark.parametrize("project,baseline_correct", [("one", False), ("two", False), ("one", True)])
def test_partial_transfer_judges_both_versions_without_releasing_holdout(
    tmp_path, monkeypatch, project, baseline_correct
):
    import json

    develop = w.develop
    lab, source, doc = setup_fixture(tmp_path, monkeypatch)
    first = obs.observe(lab, "one", source, doc)
    assert first["state"] == "accepted"
    original = (lab / "1" / "checker.json").read_bytes()
    source.write_text(data(100))
    monkeypatch.setattr(w, "develop", develop)
    monkeypatch.setattr(obs.field, "experiment", lambda *a: pytest.fail("ignored working predecessor"))
    seen = []

    def ask(model, instructions, content, **kwargs):
        seen.append(w.pack(content))
        if kwargs.get("schema"):
            return "{}"
        return "[]" if instructions.startswith("Design") else "revision"

    def execute(code, x, *, batch=False):
        if batch:
            return dict(actual=[execute(code, v) for v in x])
        if code == w.repair.TRACE:
            return dict(actual=dict(steps=[], actual="err"))
        if code == "stub" and baseline_correct and x in (lab / "2" / "sealed.csv").read_text():
            return dict(actual="label-" + x)
        if code == "stub" and int(x[-2:]) % 4 == 0:
            return dict(actual="err")
        return dict(actual="label-" + x)

    monkeypatch.setattr(w, "ask", ask)
    monkeypatch.setattr(w, "execute", execute)
    second = obs.observe(lab, project, source, doc)
    if project == "one":
        assert second["change"]["disagreements"] > 0
    if baseline_correct:
        assert second["state"] == "no_confirmed_gain"
        assert not (lab / "2" / "checker.json").exists()
        return
    assert second["state"] == "accepted" and not second["reused"]
    assert second["adapted_from"] == w.digest(json.loads(original))
    assert second["receipt"]["parent_misses"] > 0
    assert (lab / "1" / "checker.json").read_bytes() == original
    for line in (lab / "2" / "sealed.csv").read_text().splitlines()[1:]:
        assert line.split(",")[0] not in "".join(seen)


def test_incomplete_batch_is_never_a_transfer_seed(tmp_path, monkeypatch):
    import json

    lab, source, doc = setup_fixture(tmp_path, monkeypatch)
    obs.observe(lab, "one", source, doc)
    item = json.loads((lab / "1" / "checker.json").read_bytes())
    adaptations = {}
    monkeypatch.setattr(w, "execute", lambda *a, **kw: dict(actual=[]))
    assert obs.reuse(data(100).encode(), [item], adaptations) is None
    assert not adaptations


def test_change_monitor_surfaces_conflicts_without_a_model(tmp_path, monkeypatch):
    import json

    lab, source, doc = setup_fixture(tmp_path, monkeypatch)
    assert obs.observe(lab, "one", source, doc)["state"] == "accepted"
    monkeypatch.setattr(obs.LocalModel, "configured", lambda: None)
    source.write_text(data(0).replace("label-", "different-"))
    run = obs.observe(lab, "one", source, doc)
    assert run["state"] == "needs_review"
    delta = json.loads((lab / "2" / "changes.json").read_text())
    assert run["change_digest"] == w.digest(delta)
    assert delta["state"] == "disagreement" and delta["changed"] == 40 and not delta["new"]
    assert len(delta["evidence"]) == 40
    assert all(e["predicted"] in e["previously"] for e in delta["evidence"])
    assert not (lab / "2" / "checker.json").exists()
    (lab / "1" / "sealed.csv").write_text("tampering")
    source.write_text(data(200))
    assert obs.observe(lab, "one", source, doc)["change"]["state"] == "baseline_unavailable"


def test_monitor_separates_execution_errors_from_observed_changes(tmp_path, monkeypatch):
    lab, source, doc = setup_fixture(tmp_path, monkeypatch)
    assert obs.observe(lab, "one", source, doc)["state"] == "accepted"
    source.write_text(data(900))
    monkeypatch.setattr(w, "execute", lambda *a, **kw: dict(error="broken"))
    run = obs.observe(lab, "one", source, doc)
    assert run["change"]["state"] == "execution_inconclusive"
    assert run["change"]["disagreements"] == 0
