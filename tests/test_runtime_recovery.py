import subprocess
from types import SimpleNamespace

import pytest

from nivri import intake
from nivri import workshop as w


def test_timeout_preserves_primary_failure(monkeypatch):
    calls = []

    def timeout(cmd, **kwargs):
        calls.append(cmd)
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(w.RuntimeInterrupted, match="container timeout") as err:
        w.execute("unused", None)
    info = err.value.receipt
    assert info["cleanup"] == "unknown"
    assert info["container"] == calls[0][calls[0].index("--name") + 1]
    assert calls[1] == [*w.ENGINE, "rm", "-f", info["container"]]


def test_check_runtime_never_removes_or_retries(tmp_path, monkeypatch):
    name = "nivri-" + "1" * 32
    (tmp_path / "interrupted.json").write_text(w.pack(dict(interrupted=dict(container=name))))
    status = SimpleNamespace(returncode=0, stdout=name.encode())

    def inspect(cmd, **kwargs):
        assert cmd[len(w.ENGINE)] == "ps" and "name=^/" + name + "$" in cmd
        return status

    monkeypatch.setattr(subprocess, "run", inspect)
    assert intake.check_runtime(tmp_path) == dict(ready=False, original="present")
    status.stdout = b""
    monkeypatch.setattr(w, "execute", lambda source, x: dict(actual=x))
    assert intake.check_runtime(tmp_path) == dict(ready=True, original="absent")


def test_break_watch_on_runtime_interruption(tmp_path, monkeypatch):
    monkeypatch.setattr(intake.investigate.LocalModel, "configured", lambda: True)
    monkeypatch.setattr(intake, "proposal", lambda name: dict(versions=["1", "2"]))
    monkeypatch.setattr(intake, "materialize", lambda plan, folder: dict(digest="test"))
    monkeypatch.setattr(intake, "run", lambda *args: 75)
    results = list(intake.watch(tmp_path, ["one", "two"], budget=2, polls=1, interval=900))
    assert [(r["project"], r["state"]) for r in results] == [("one", "interrupted")]
