"""Rehearse upgrades without reusing an installation, provider grant or browser draft."""

import json
from types import SimpleNamespace

import pytest

from nivri import __version__
from nivri.cli import run
from nivri.store import database, export_file
from nivri.team import setup
from scripts import open as launcher


def backup(tmp_path):
    path = tmp_path / "old.jsonl"
    with database() as s:
        setup(s, ["Paper", "Lab"])
        s.put("binding", "2", member_id=3, mode="adapter", target={}, project="old", project_id=3)
        export_file(s, path)
    return path


def test_staging_is_opt_in_and_keeps_a_verified_rollback(tmp_path, monkeypatch):
    before = backup(tmp_path)
    original = before.read_bytes()
    active = tmp_path / "active"
    target = tmp_path / "trial"
    monkeypatch.setenv("NIVRI_HOME", str(active))
    info = run(["stage", str(before), str(target)])
    assert not active.exists() and info["members"] == 2
    assert before.read_bytes() == original == (target / "rollback.jsonl").read_bytes()
    assert info["verified"] == json.loads(original.splitlines()[-1])["checksum"]
    assert "Paper" not in str(info)
    monkeypatch.setenv("NIVRI_HOME", str(target))
    view = run(["status"])
    assert [m["binding"]["mode"] for m in view["members"]] == ["off", "off"]
    with pytest.raises(FileExistsError):
        run(["stage", str(before), str(target)])
    assert run(["status"]) == view
    monkeypatch.setenv("NIVRI_HOME", str(active))
    assert run(["restore", str(target / "rollback.jsonl")])["verified"] == info["verified"]
    assert run(["status"])["members"][0]["binding"]["mode"] == "legacy"


def test_bad_input_never_creates_a_preview(tmp_path):
    path = backup(tmp_path)
    path.write_bytes(path.read_bytes().replace(b"Paper", b"Other"))
    target = tmp_path / "bad"
    with pytest.raises(ValueError, match="checksum"):
        run(["stage", str(path), str(target)])
    assert not target.exists()


def test_launcher_refuses_another_installation(monkeypatch, tmp_path):
    response = {"app": "nivri", "ready": True}
    conn = SimpleNamespace(
        request=lambda *_: None,
        getresponse=lambda: SimpleNamespace(status=200, read=lambda _: json.dumps(response).encode()),
        close=lambda: None,
    )
    monkeypatch.setattr(launcher.http.client, "HTTPConnection", lambda *a, **k: conn)
    monkeypatch.setenv("NIVRI_HOME", str(tmp_path))
    with pytest.raises(RuntimeError):
        launcher.ready(7345)
    from nivri.web import instance_id

    response.update(version=__version__, instance=instance_id(tmp_path))
    assert launcher.ready(7345)
    monkeypatch.setenv("NIVRI_HOME", str(tmp_path / "other"))
    with pytest.raises(RuntimeError):
        launcher.ready(7345)
    response.update(version="0.1.0", instance=instance_id(tmp_path / "other"))
    with pytest.raises(RuntimeError):
        launcher.ready(7345)


def test_normal_legacy_restore_stays_compatible(monkeypatch, tmp_path):
    monkeypatch.setenv("NIVRI_HOME", str(tmp_path / "other"))
    run(["restore", str(backup(tmp_path))])
    assert run(["status"])["members"][0]["binding"]["mode"] == "legacy"


def test_cold_launcher_waits_for_local_tcp_refusal():
    import socket

    # Reserve a local port without listening. Windows can take ~2s to refuse the connection.
    with socket.socket() as idle:
        idle.bind(("127.0.0.1", 0))
        assert launcher.ready(idle.getsockname()[1]) is False


def test_slow_or_busy_port_is_not_a_start_signal(monkeypatch):
    def stalled(*args):
        raise TimeoutError("unresponsive listener")

    conn = SimpleNamespace(request=stalled, close=lambda: None)
    monkeypatch.setattr(launcher.http.client, "HTTPConnection", lambda *a, **k: conn)
    with pytest.raises(RuntimeError, match="端口"):
        launcher.ready(7345)
