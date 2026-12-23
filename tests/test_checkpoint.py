import json
import subprocess
from types import SimpleNamespace

import pytest

from nivri import checkpoint, intake
from nivri import workshop as w


def test_recovery_uses_same_slot_without_redownload(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(intake.investigate.LocalModel, "configured", lambda: True)
    monkeypatch.setattr(intake.time, "sleep", lambda _: None)
    monkeypatch.setattr(intake, "proposal", lambda project: dict(versions=["1", "2"]))
    monkeypatch.setattr(intake, "materialize", lambda plan, folder: dict(digest="seal"))
    available = iter([False, True])
    monkeypatch.setattr(intake, "check_runtime", lambda _: dict(ready=next(available)))

    def process(folder, digest, library, preserve=None, resume=False):
        calls.append((folder, digest, resume))
        if not resume:
            return 75
        (folder / "verified.json").touch()
        return 0

    monkeypatch.setattr(intake, "run", process)
    result = list(intake.watch(tmp_path, ["one", "two"], polls=3, interval=900, budget=1, recover=True))
    assert [r["state"] for r in result] == ["interrupted", "verified"]
    assert calls == [(calls[0][0], "seal", False), (calls[0][0], "seal", True)]


def test_study_replays_only_a_completed_prefix(tmp_path, monkeypatch):
    path = tmp_path / "study.jsonl"
    runs = []
    model = SimpleNamespace(model="test", tokens=128)

    def predict(body, control):
        runs.append("model")
        return dict(finish="stop", text="draft")

    def sandbox(code, value, *, batch):
        runs.append(value)
        if len(runs) == 3:
            raise w.RuntimeInterrupted("container timeout", "nivri-" + "a" * 32)
        return dict(actual=value)

    monkeypatch.setattr(w, "Control", lambda _: None)
    monkeypatch.setattr(w, "infer", predict)
    monkeypatch.setattr(w, "_execute", sandbox)

    def study():
        source = w.ask(model, "create", "goal")
        return [w.execute(source, value) for value in (1, 1, 3)]

    with pytest.raises(w.RuntimeInterrupted), checkpoint.study(path, None):
        study()
    seal = checkpoint.checksum(path)
    with pytest.raises(ValueError, match="sequence"), checkpoint.study(path, seal):
        w.ask(model, "changed", "goal")
    with checkpoint.study(path, seal):
        assert study() == [dict(actual=1), dict(actual=1), dict(actual=3)]
    assert runs == ["model", 1, 1, 1, 3]
    w.execute("draft", 1)
    assert len(runs) == 6
    with pytest.raises(ValueError, match="checkpoint"), checkpoint.study(path, seal):
        pytest.fail("changed checkpoint accepted")


def test_interruption_during_judgment_does_not_regenerate(tmp_path, monkeypatch):
    def save(name, obj):
        (tmp_path / name).write_bytes(w.pack(obj).encode())

    raw = b"data"
    mark = intake.sha(raw)
    files = {name: dict(sha256=mark) for name in ["prior.whl", "current.whl", "source"]}
    plan = dict(files=files)
    for name in [*files, "tests.zip"]:
        (tmp_path / name).write_bytes(raw)
    save("plan.json", plan)
    digest = w.digest([plan, mark])
    study = dict(packages=[mark, mark], checks=mark)
    phases = []

    def invoke(cmd, **opts):
        if "study" in cmd:
            phases.append("study")
            save("study.json", study)
            (tmp_path / "study.jsonl").touch()
            return subprocess.CompletedProcess(cmd, 0, w.pack(dict(digest=w.digest(study))).encode())
        assert "judge" in cmd
        phases.append("judge")
        if len(phases) == 2:
            return subprocess.CompletedProcess(cmd, 75, b'{"interrupted":{"container":"test"}}')
        save("verified.json", {})
        return subprocess.CompletedProcess(cmd, 0, b'{"passed":true}')

    monkeypatch.setattr(subprocess, "run", invoke)
    monkeypatch.setattr(intake, "check_runtime", lambda folder: dict(ready=True))
    assert intake.run(tmp_path, digest) == 75
    assert not (tmp_path / "judgment.json").exists()
    save("study.json", dict(study, changed=True))
    with pytest.raises(ValueError, match="inputs"):
        intake.run(tmp_path, digest, resume=True)
    save("study.json", study)
    assert intake.run(tmp_path, digest, resume=True) == 0
    assert phases == ["study", "judge", "judge"]
    assert json.loads((tmp_path / "recovered.json").read_bytes())["state"] == "verified"
    with pytest.raises(ValueError):
        intake.run(tmp_path, digest, resume=True)


def test_replayed_calls_are_counted_only_once(tmp_path):
    from nivri.delivery import work_log

    path = tmp_path / "study.jsonl"
    with checkpoint.study(path, None):
        checkpoint.perform("model", "sample", lambda: dict(prompt_tokens=4))
    with checkpoint.study(path, checkpoint.checksum(path)):
        checkpoint.perform("model", "sample", lambda: pytest.fail("reissued"))
        checkpoint.perform("sandbox", "check", lambda: dict(actual=1))
    totals = work_log(tmp_path)
    assert totals["model"]["calls"] == totals["sandbox"]["calls"] == 1
    assert totals["model"]["prompt_tokens"] == 4
    assert totals["model"]["completion_tokens"] is None
    assert totals["model"]["seconds"] >= 0
