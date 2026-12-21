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
