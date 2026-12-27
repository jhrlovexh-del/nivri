"""Local launchers never start another team to resolve a busy port."""

import http.client
import io
import json
import os
import sys
import webbrowser
from types import SimpleNamespace

import pytest

from nivri import __version__, web
from scripts import local_model, research_preview, team_lab
from scripts import open as launcher


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(
        os, "environ", {k: v for k, v in os.environ.items() if not k.startswith("NIVRI_")}
    )
    monkeypatch.setattr(team_lab, "ROOT", tmp_path)
    monkeypatch.setattr(research_preview, "ROOT", tmp_path)
    folder = tmp_path / "team"
    monkeypatch.setenv("NIVRI_HOME", str(folder))
    dist = tmp_path / "dist"
    dist.mkdir()
    index = dist / "index.html"
    index.write_bytes(b"<!doctype html><title>fixture</title>")
    monkeypatch.setattr(web, "DIST", dist)
    original_id = web.instance_id
    monkeypatch.setattr(
        web, "instance_id", lambda root, dist=dist, **kwargs: original_id(root, dist, **kwargs)
    )
    writer, reviewer, server = [tmp_path / n for n in ("writer", "reviewer", "server")]
    for f in (writer, reviewer, server):
        f.write_bytes(f.name.encode())
    args = ["team_lab", "--server", str(server), "--writer", str(writer), "--reviewer", str(reviewer)]
    models = team_lab.local_models(server, writer, reviewer, 18753)
    opened = []
    launched = []
    stops = []
    served = []
    wire = []
    mock = SimpleNamespace(
        response=None, body=index.read_bytes(), code=200, refused=False, mime="text/html"
    )

    def point_to(where):
        mock.response = dict(
            app="nivri", version=__version__, ready=True, instance=web.instance_id(where, dist)
        )

    point_to(folder)

    class Connection:
        def __init__(self, host, port, *, timeout):
            assert host == "127.0.0.1" and 0 < timeout <= 5
            self.port = port

        def request(self, method, target):
            assert method == "GET" and target in ("/", "/api/health")
            wire.append((self.port, target))
            if mock.refused:
                raise ConnectionRefusedError
            self.target = target

        def getresponse(self):
            if self.target == "/api/health":
                reply = mock.response
                if isinstance(reply, BaseException):
                    raise reply
                raw = reply if isinstance(reply, bytes) else json.dumps(reply).encode()
                return SimpleNamespace(status=200, read=io.BytesIO(raw).read)
            return SimpleNamespace(
                status=mock.code, read=io.BytesIO(mock.body).read, getheader=lambda *_: mock.mime
            )

        def close(self):
            pass

    def busy(port):
        raise OSError("bound")

    def invoke(fn, *argv):
        monkeypatch.setattr(sys, "argv", list(argv))
        fn()

    monkeypatch.setattr(http.client, "HTTPConnection", Connection)
    monkeypatch.setattr(webbrowser, "open", opened.append)
    monkeypatch.setattr(web, "serve_local", lambda *a, **kw: served.append((a, kw)))
    monkeypatch.setattr(local_model, "available", busy)
    monkeypatch.setattr(local_model, "launch", lambda server, w, *a, **kw: launched.append(w) or w)
    monkeypatch.setattr(local_model, "stop", stops.append)
    return SimpleNamespace(**locals())


@pytest.mark.parametrize(
    "mode,subdir",
    [
        ("", "team-workspace"),
        ("--experiment", "experiment-team"),
        ("--table", "table-team"),
        ("--member-exam", "member-exam"),
        ("--selection", "selection-team"),
        ("--workspace", "team"),
    ],
)
def test_second_open_reuses_only_same_workspace_and_starts_nothing(app, mode, subdir):
    folder = app.tmp_path / "local" / subdir if mode != "--workspace" else app.folder
    folder.mkdir(parents=True)
    db = folder / "personal.sqlite3"
    team_lab.initialize(db, app.models)
    original = db.read_bytes()
    app.point_to(folder)
    args = [*app.args] + ([mode] if mode else []) + ([str(folder)] if mode == "--workspace" else [])
    app.invoke(team_lab.main, *args)
    app.invoke(team_lab.main, *args, "--headless")
    assert app.opened == ["http://127.0.0.1:18753/?space=personal"]
    assert not app.served and not app.launched and not app.stops and db.read_bytes() == original


@pytest.mark.parametrize(
    "change",
    [
        dict(app="unknown"),
        dict(version="prior"),
        dict(instance="other"),
        dict(ready=False),
        dict(ready=1),
        dict(extra="field"),
        b"{}",
        "duplicate",
        b"plain server",
        b"[]",
        pytest.param(b" " * 9000, id="large"),
        TimeoutError(),
        ConnectionRefusedError(),
    ],
)
def test_occupied_service_cannot_authorize_cold_start_or_create_a_home(app, change):
    if isinstance(change, dict):
        app.mock.response.update(change)
    elif change == "duplicate":
        app.mock.response = b'{"ready":false,' + json.dumps(app.mock.response).encode()[1:]
    else:
        app.mock.response = change
    with pytest.raises(RuntimeError, match="端口"):
        app.invoke(team_lab.main, *app.args, "--workspace", str(app.folder))
    assert app.wire == [(18753, "/api/health")]
    assert not app.folder.exists() and not app.served and not app.opened and not app.launched


@pytest.mark.parametrize(
    "code,body",
    [
        (404, None),
        (302, None),
        (200, b"old index"),
        (200, b""),
        pytest.param(200, b"x" * 100000, id="large"),
    ],
)
def test_ready_heartbeat_with_a_bad_page_is_not_an_app(app, code, body):
    app.mock.code = code
    if body is not None:
        app.mock.body = body
    with pytest.raises((RuntimeError, SystemExit)):
        app.invoke(launcher.main, "open", "--personal")
    assert not app.opened and not app.served


def test_research_mount_rejects_stale_version_and_a_different_backup(app):
    folder = app.tmp_path / "local" / "research-migration"
    folder.mkdir(parents=True)
    backup = app.tmp_path / "export"
    backup.write_bytes(b"synthetic")
    (folder / "rollback.jsonl").write_bytes(backup.read_bytes())
    app.point_to(folder)
    args = ["research", "--backup", str(backup)]
    app.mock.response["version"] = "old"
    with pytest.raises((RuntimeError, SystemExit)):
        app.invoke(research_preview.main, *args)
    assert not app.opened and not app.served
    app.point_to(folder)
    app.invoke(research_preview.main, *args, "--headless")
    app.invoke(research_preview.main, *args)
    backup.write_bytes(b"other")
    with pytest.raises(SystemExit):
        app.invoke(research_preview.main, *args)
    assert app.opened == ["http://127.0.0.1:18744/?space=personal"] and not app.served
    assert (folder / "rollback.jsonl").read_bytes() == b"synthetic"


def test_team_marker_model_identity_and_hash_checks_are_retained(app):
    app.folder.mkdir()
    args = [*app.args, "--workspace", str(app.folder)]
    with pytest.raises((RuntimeError, ValueError)):
        app.invoke(team_lab.main, *args)
    db = app.folder / "personal.sqlite3"
    assert not db.exists()
    team_lab.initialize(db, app.models)
    with pytest.raises(ValueError, match="未启动"):
        app.invoke(team_lab.main, *args, "--verify-files", "0", "0", "0")
    app.writer.write_bytes(b"another model")
    with pytest.raises(ValueError, match="模型"):
        app.invoke(team_lab.main, *args)
    assert not app.opened and not app.launched and not app.served


def test_current_nivri_routes_supply_both_checks_and_another_installation_is_rejected(app, monkeypatch):
    import asyncio

    import httpx

    from nivri import connections

    monkeypatch.setattr(connections, "available", lambda: {})

    async def actual():
        transport = httpx.ASGITransport(app=web.app_for(app.folder, dist=app.dist))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:7316") as client:
            app.mock.response = (await client.get("/api/health")).content
            page = await client.get("/")
            app.mock.code = page.status_code
            app.mock.body = page.content
            app.mock.mime = page.headers["content-type"]

    asyncio.run(actual())
    app.invoke(launcher.main, "open", "--personal")
    app.invoke(launcher.main, "open")
    assert app.opened == ["http://127.0.0.1:7316/?space=personal", "http://127.0.0.1:7316/"]
    app.mock.mime = "text/plain"
    with pytest.raises(RuntimeError):
        app.invoke(launcher.main, "open")
    app.mock.mime = "text/html"
    other = app.tmp_path / "other"
    other.mkdir()
    (other / "index.html").write_bytes(app.mock.body)
    monkeypatch.setattr(web, "DIST", other)
    with pytest.raises(RuntimeError):
        app.invoke(launcher.main, "open")
    assert len(app.opened) == 2 and not app.served


def test_reopen_requires_the_same_registered_delivery_list(app):
    from dataclasses import replace

    from nivri.delivery_sources import Source
    from scripts.launcher_health import ready

    item = Source(str(app.tmp_path / "old.db"), "team", 2, "已核对", "a" * 64)
    app.mock.response["instance"] = web.instance_id(app.folder, app.dist, registered=(item,))
    assert ready(7316, app.folder, registered=(item,))
    for wrong in ((), (replace(item, original="b" * 64),), (replace(item, number=3),)):
        with pytest.raises(RuntimeError):
            ready(7316, app.folder, registered=wrong)
    assert not app.opened and not app.served


def test_only_a_cold_open_can_start_a_server_and_a_busy_port_cannot_trigger_migration(app, monkeypatch):
    from nivri import staging

    stages = []
    monkeypatch.setattr(staging, "stage", lambda *a: stages.append(a))
    args = ["research", "--backup", str(app.tmp_path / "sample"), "--headless"]
    with pytest.raises(SystemExit):
        app.invoke(research_preview.main, *args)
    assert not stages and not app.served
    app.mock.refused = True
    with pytest.raises(ValueError):
        app.invoke(team_lab.main, *app.args)
    assert not app.launched
    app.invoke(research_preview.main, *args)
    assert len(stages) == 1 and app.served == [((stages[0][1], 18744, False), dict(personal=True))]
    assert not app.opened


def test_run_keeps_the_separate_cli_route_and_never_reopens(app, monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO("synthetic goal"))
    calls = []

    def run(path, goal, **kw):
        calls.append((path, goal))
        return dict(status="delivered")

    monkeypatch.setattr(team_lab, "run_goal", run)
    app.invoke(team_lab.main, *app.args, "--run")
    assert calls == [(app.tmp_path / "local" / "team-cli" / "personal.sqlite3", "synthetic goal")]
    assert app.launched == [app.writer, app.reviewer] and app.stops == app.launched[::-1]
    assert not app.opened and not app.wire and not app.served
