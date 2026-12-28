"""A local catalog cannot dispatch, expose another edition, or inherit an account."""

import asyncio
import base64
import hashlib
from dataclasses import replace

import httpx
import pytest
from test_document_trace import modify
from test_missions import GOAL as DOC
from test_missions import URL, board_for, scripted, wait
from test_selection_data import TABLE
from test_selection_direct import room
from test_source_revisions import revise

from nivri import delivery_library as shelf
from nivri import delivery_sources as sources
from nivri import portable
from nivri.engine import Runtime
from nivri.store import database, encode
from nivri.web import app_for


def files(home, table=TABLE):
    home.mkdir(exist_ok=True)
    path, _, ref, call, run = room(home)
    n = run(table=table)["run"]
    original = call()["current"]["artifact"]
    return sources.reference(path, ref["key"], n, "已登记任务"), original


def ask(home, rows=(), command="delivery_list", **values):
    return shelf.action(home, dict(op=command, **values), registered=rows)


def select(row):
    return {k: row[k] for k in ("number", "slot", "check")}


def count(path):
    with portable.snapshot(path) as s:
        return s.conn.execute("select count(*) from entries").fetchone()[0]


def test_same_number_different_sources_isolated_at_list_open_and_download(tmp_path):
    home = tmp_path / "work"
    a, first = files(home)
    b, second = files(tmp_path / "older", TABLE.replace("301", "299"))
    assert a.number == b.number and first["text"] != second["text"]
    target = tmp_path / "private.json"
    sources.save(target, [b])
    origins = sources.load(target)
    assert origins == (b,)
    before = [count(r.database) for r in (a, b)]
    response = ask(home, origins)
    rows = response["rows"]
    assert len(rows) == 2 and rows[0]["check"] != rows[1]["check"]
    assert rows[0]["slot"] == 0 and rows[1]["slot"] == 1
    assert all("text" not in row and row["ready"] for row in rows)
    assert str(tmp_path) not in encode(response) and "账单A" not in encode(response)
    for row, expected in zip(rows, [first, second], strict=True):
        info = select(row)
        article = ask(home, origins, "delivery_open", **info)
        assert article["text"] == expected["text"]
        download = ask(home, origins, "delivery_download", **info)
        raw = base64.b64decode(download["content"], validate=True)
        assert raw.decode("utf8") == article["text"]
        assert hashlib.sha256(raw).hexdigest() == download["sha256"]
        assert download["filename"] == row["filename"]
        with pytest.raises(ValueError):
            ask(home, origins, "delivery_open", **dict(info, slot=1 - row["slot"]))
    assert before == [count(r.database) for r in (a, b)]


def test_the_index_names_one_project_and_one_original(tmp_path):
    row, _ = files(tmp_path)
    with pytest.raises(ValueError):
        sources.reference(row.database, "elsewhere", row.number, "另一个项目")
    with pytest.raises(ValueError):
        sources.reference(row.database, row.project, row.number + 1, "未授权的相邻任务")
    with pytest.raises(ValueError):
        sources.save(tmp_path / "duplicate.json", [row, row])
    target = tmp_path / "index.json"
    sources.save(target, [row])
    with pytest.raises(FileExistsError):
        sources.save(target, [row])
    target.write_text(target.read_text("utf8").replace(row.original, "0" * 64), encoding="utf8")
    with pytest.raises(ValueError):
        sources.load(target)
    for name in ["//elsewhere/file.db", r"\\elsewhere\file.db", "relative.sqlite3", "http://x/f.db"]:
        with pytest.raises(ValueError):
            sources.local_path(name)


@pytest.mark.parametrize(
    "change",
    [
        dict(slot=-1),
        dict(slot=True),
        dict(slot=1),
        dict(number=False),
        dict(number=2**64),
        dict(check="not-pinned"),
        dict(path="somewhere"),
        dict(op="mission_resume"),
        dict(filename="file"),
        dict(project="second"),
        dict(permit=True),
        dict(source={}),
    ],
)
def test_browser_input_cannot_supply_a_path_or_change_identity(tmp_path, change):
    files(tmp_path)
    item = ask(tmp_path)["rows"][0]
    with pytest.raises(ValueError):
        shelf.action(tmp_path, {**select(item), "op": "delivery_open", **change})


def test_late_change_to_evidence_withholds_the_old_conclusion(tmp_path):
    source = tmp_path / "prior"
    source.mkdir()
    path, _, ref, call, run = room(source)
    with database(path) as s:
        s.put(
            "note",
            ref["key"],
            project_id=ref["expected"],
            role=1,
            note_type="evidence",
            version="v1",
            message=TABLE,
            source="原件",
        )
    note = call("selection_sources")["sources"][0]
    n = run(table="", option_ref=note["hash"])["run"]
    pin = sources.reference(path, ref["key"], n, "按当时原件核算")
    old = select(ask(tmp_path, [pin])["rows"][0])
    assert ask(tmp_path, [pin], "delivery_open", **old)["text"]
    revise(path, ref, note["id"], TABLE.replace("301", "300"))
    row = ask(tmp_path, [pin])["rows"][0]
    assert row["state"] == "superseded" and not row["ready"] and not row["outcome"]
    for op in ["delivery_open", "delivery_download"]:
        for check in [old, select(row)]:
            with pytest.raises(ValueError):
                ask(tmp_path, [pin], op, **check)


def test_missing_or_changed_source_does_not_break_other_entries(tmp_path):
    a, _ = files(tmp_path / "ok")
    b, _ = files(tmp_path / "other", TABLE.replace("301", "299"))
    gone = replace(a, database=str(tmp_path / "not-created.db"), title="已移走")
    refs = [a, b, gone]
    row = ask(tmp_path, refs)["rows"][1]
    modify(b.database, b.number, lambda r: r.update(table=TABLE))
    assert [i["state"] for i in ask(tmp_path, refs)["rows"]] == [
        "delivered",
        "unavailable",
        "unavailable",
    ]
    assert not (tmp_path / "not-created.db").exists()
    with pytest.raises(ValueError, match="刷新"):
        ask(tmp_path, refs, "delivery_download", **select(row))


def test_real_web_entry_rechecks_bytes_and_omits_prompts_and_paths(tmp_path):
    owner = tmp_path / "work"
    owner.mkdir()
    log = []
    board, call = board_for(owner, scripted(log))
    receipt = call("start", stamp=call()["stamp"], limit=10, goal=DOC)
    result = wait(board, call)
    assert result["status"] == "delivered"
    count_before = len(log)
    book, _ = files(tmp_path / "paper")
    app = app_for(owner, runtime=Runtime(None), registered=(book,))

    async def check():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=URL) as client:
            auth = (await client.get("/api/personal")).json()["token"]
            client.headers.update({"origin": URL, "x-nivri": auth})
            assert (await client.post("/api/demo", json=dict(op="delivery_list"))).status_code == 422
            assert (
                await client.post("/api/personal", json=dict(op="delivery_list", file="test"))
            ).status_code == 422
            response = await client.post("/api/personal", json=dict(op="delivery_list"))
            assert response.status_code == 200 and set(response.json()) == {"result"}
            current, prior = response.json()["result"]["rows"]
            assert current["number"] == receipt["run"] and current["calls"] == current["replies"] == 7
            assert current["reworks"] == 1 and prior["route"] == "未调用模型"
            assert all(
                k not in response.text
                for k in ["local_seats", "request_hash", "personal.sqlite3", "prompt_tokens"]
            )
            doc = await client.post("/api/personal", json=dict(op="delivery_open", **select(current)))
            assert doc.json()["result"]["text"] == result["artifact"]["text"]
            assert "no-store" in doc.headers["cache-control"]
            client.headers["x-nivri"] = "wrong"
            assert (
                await client.post("/api/personal", json=dict(op="delivery_download", **select(current)))
            ).status_code == 403

    asyncio.run(check())
    assert len(log) == count_before


def test_unfinished_requests_never_produce_a_download_even_when_a_run_is_active(tmp_path):
    path, _, ref, _, _ = room(tmp_path)
    with database(path) as s:
        n = s.put(
            "mission",
            ref["key"],
            project_id=ref["expected"],
            goal="一项没收到回件的任务",
            limit=6,
            subscription=True,
        )["id"]
        s.put("mission_event", str(n), action="request", prompt="not-for-browser")
    item = ask(tmp_path)["rows"][0]
    assert item["calls"] == 1 and not item["replies"] and item["state"] == "unfinished"
    assert not item["ready"] and "not-for-browser" not in encode(item)
    active = shelf.action(tmp_path, dict(op="delivery_list"), active=n)["rows"][0]
    assert active["state"] == "running" and not active["ready"]
    for op in ["delivery_download", "delivery_open"]:
        with pytest.raises(ValueError):
            ask(tmp_path, (), op, **select(item))


@pytest.mark.parametrize("which", range(3))
def test_startup_checks_each_local_file_before_running_any_program(tmp_path, which):
    from scripts.team_lab import local_models

    files = [tmp_path / name for name in ("runtime", "a", "b")]
    for file in files:
        file.write_text(file.name, encoding="ascii")
    checks = [hashlib.sha256(file.read_bytes()).hexdigest().upper() for file in files]
    assert [m["port"] for m in local_models(*files, 9999, checks)] == [9997, 9998]
    files[which].write_bytes(b"changed")
    with pytest.raises(ValueError, match="未启动"):
        local_models(*files, 9999, checks)


def test_close_stops_only_launched_models_and_does_not_rebind_an_existing_workspace(
    tmp_path, monkeypatch
):
    import os
    import sys

    from nivri import web
    from scripts import local_model, team_lab

    home = tmp_path / "team-home"
    a, b = tmp_path / "first", tmp_path / "second"
    a.write_bytes(b"primary")
    b.write_bytes(b"critic")
    stopped = []
    monkeypatch.setattr(os, "environ", os.environ.copy())
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "team_lab",
            "--workspace",
            str(home),
            "--headless",
            "--writer",
            str(a),
            "--reviewer",
            str(b),
            "--server",
            str(tmp_path / "ignored"),
        ],
    )
    monkeypatch.setattr(local_model, "available", lambda port: None)
    monkeypatch.setattr(local_model, "launch", lambda server, weights, *args, **kw: weights)
    monkeypatch.setattr(local_model, "stop", stopped.append)

    def interrupt(folder, port, open_browser, *, personal, registered):
        assert folder == home.resolve() and not open_browser and personal and not registered
        raise KeyboardInterrupt

    monkeypatch.setattr(web, "serve_local", interrupt)
    team_lab.main()
    total = count(home / "personal.sqlite3")
    team_lab.main()
    assert stopped == [b, a, b, a] and count(home / "personal.sqlite3") == total
    with portable.snapshot(home / "personal.sqlite3") as s:
        assert not list(s.get("mission"))
        assert len(list(s.get("binding"))) == 3
