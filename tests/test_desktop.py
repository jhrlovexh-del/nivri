"""Only the local, named team may replace the ordinary demo launcher."""

import json
from pathlib import Path

import pytest

from nivri import web
from nivri.delivery_sources import Source
from scripts import desktop, team_lab
from scripts import open as opener


@pytest.fixture
def profile(tmp_path):
    folder = tmp_path / "local" / "NivriWorkbench"
    runtime = folder.parent / "runtime"
    (runtime / "llama-buildA").mkdir(parents=True)
    (folder / "home").mkdir(parents=True)
    (folder / "home" / "personal.sqlite3").touch()
    (folder / "deliveries.json").touch()
    for path in ["llama-buildA/llama-server.exe", "first.gguf", "second.gguf"]:
        (runtime / path).touch()
    doc = dict(
        version=1,
        port=18863,
        server="llama-buildA/llama-server.exe",
        writer="first.gguf",
        reviewer="second.gguf",
        checks=["a" * 64, "b" * 64, "c" * 64],
    )
    setup = folder / "desktop.json"
    setup.write_text(json.dumps(doc), encoding="utf8")
    return tmp_path, setup, doc


def test_registered_team_opens_only_on_explicit_desktop_entry(profile, monkeypatch):
    root, file, _ = profile
    monkeypatch.setattr(opener, "ROOT", root)
    calls = []
    monkeypatch.setattr(team_lab, "main", calls.append)
    monkeypatch.setattr(opener, "ready", lambda *_a, **_k: pytest.fail("opened another workspace"))
    opener.main(["--workbench", "--headless"])
    assert len(calls) == 1
    args = calls[0]
    assert args == desktop.options(root, headless=True) and "--run" not in args
    assert args[-1] == "--headless" and args[args.index("--port") + 1] == "18863"
    for key, name in (("--workspace", "home"), ("--deliveries", "deliveries.json")):
        assert Path(args[args.index(key) + 1]) == file.parent / name
    assert args[args.index("--verify-files") + 1 :][:3] == ["a" * 64, "b" * 64, "c" * 64]


@pytest.mark.parametrize(
    "delta",
    [
        {"version": True},
        {"port": True},
        {"port": 1024},
        {"port": 65536},
        {"writer": "../private.gguf"},
        {"server": "x/other.exe"},
        {"reviewer": "first.gguf"},
        {"reviewer": "FIRST.gguf"},
        {"writer": "//network/file.gguf"},
        {"server": "local.exe"},
        {"run": True},
        {"args": ["--run"]},
        {"checks": ["a" * 64] * 3},
        {"checks": ["short"]},
    ],
)
def test_unknown_or_unverifiable_profiles_do_not_launch(profile, delta):
    root, file, doc = profile
    file.write_text(json.dumps({**doc, **delta}), encoding="utf8")
    with pytest.raises(ValueError):
        desktop.options(root)


def test_damaged_or_missing_registration_does_not_fall_back_to_blank_workspace(profile):
    root, file, doc = profile
    file.write_text('{"port":1,' + json.dumps(doc)[1:], encoding="utf8")
    with pytest.raises(ValueError):
        desktop.options(root)
    file.rename(file.with_suffix(".disabled"))
    with pytest.raises(ValueError):
        desktop.options(root)
    assert desktop.options(root / "unconfigured") is None


def test_same_build_and_workspace_with_a_stale_delivery_list_is_different(tmp_path):
    (tmp_path / "index.html").write_text("UI", encoding="utf8")
    app = tmp_path / "app"
    item = Source(str(tmp_path / "one.sqlite3"), "p", 3, "a", "1" * 64)
    other = Source(str(tmp_path / "one.sqlite3"), "p", 5, "b", "2" * 64)
    normal = web.instance_id(app, tmp_path)
    selected = web.instance_id(app, tmp_path, registered=(item,))
    assert normal != selected
    assert selected != web.instance_id(app, tmp_path, registered=(other,))
    assert selected != web.instance_id(app, tmp_path, registered=(item, other))
    assert selected == web.instance_id(app, tmp_path, registered=(item,))
