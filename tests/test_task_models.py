"""Controlled subscription clients only. No account, model or quota probe leaves the process."""

from types import SimpleNamespace

import pytest
from test_missions import DRAFT, FINAL, GOAL, PLAN, workspace
from test_subscriptions import fake

from nivri import connections, document_trace
from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.store import database, digest, encode


@pytest.fixture
def sample(tmp_path, monkeypatch):
    path = tmp_path / "personal.sqlite3"
    ref = workspace(path)
    log = []
    fake(monkeypatch, log)
    directory = connections.Directory()
    board = Missions(Runtime(None), directory=directory)
    models = [
        connections.AppModel("codex", m, "b" * 64) for m in ("gpt-one", "gpt-two", "gpt-ONE", "wrong")
    ]
    models.extend(
        (
            connections.AppModel("codex", "gpt-two", "e" * 64),
            connections.AppModel("antigravity", "gemini-test", "current"),
        )
    )
    directory.offer({m.key: m for m in models})

    def cmd(op, **rest):
        return board.command(path, dict(op="mission_" + op, **ref, **rest))

    source = dict(with_chatgpt=True, model_pair=[m.key for m in models[:2]])

    def check():
        status = cmd("status", **source)
        spec = dict(**source, stamp=status["stamp"], goal=GOAL, limit=8)
        grant = cmd("preview", **spec)
        assert grant["used"] == [20] and not log
        return dict(**spec, subscription_permit=grant["permit"])

    yield SimpleNamespace(**locals())
    board.close()


def test_only_actual_directory_choices_distinct_gpt_same_account(sample):
    w = sample
    assert w.cmd("status")["can_select_pair"] and not w.cmd("status")["has_chatgpt"]
    a, b, c, d, e, f = [m.key for m in w.models]
    for bad in (
        None,
        "",
        [],
        [a],
        [a, b, c],
        [a, a],
        [a, c],
        [a, d],
        [a, e],
        [a, f],
        [a, {}],
        [a, "app-other"],
    ):
        with pytest.raises(ValueError):
            w.cmd("status", with_chatgpt=True, model_pair=bad)
    with pytest.raises(ValueError):
        w.cmd("status", model_pair=[a, b])
    with pytest.raises(ValueError):
        w.cmd("status", delivery="table", **w.source)
    w.directory.entries[a] = (0, w.models[0])
    with pytest.raises(ValueError, match="目录"):
        w.cmd("status", **w.source)
    assert not w.log


def test_grant_is_bound_to_order_budget_and_local_revision(sample):
    w = sample
    grant = w.check()
    swap = dict(with_chatgpt=True, model_pair=list(reversed(w.source["model_pair"])))
    for args in (
        dict(limit=9),
        dict(goal=GOAL + "。"),
        dict(goal="仅限本机，" + GOAL),
        swap,
        dict(**swap, stamp=w.cmd("status", **swap)["stamp"]),
        dict(delivery="auto"),
        dict(subscription_permit="other"),
    ):
        with pytest.raises(ValueError):
            w.cmd("start", **{**grant, **args})
    with database(w.path) as s:
        b = s.last("binding", "1")
        row = s.by_id("local_target", b["model_revision"])
        s.put("local_target", row["key"], target=row["target"], paused=True)
    with pytest.raises(ValueError):
        w.cmd("start", **grant)
    assert not w.log


def test_pause_or_reregister_rejects_previously_checked_option(sample):
    w = sample
    m = w.models[1]
    grant = w.check()
    with database(w.path) as s:
        s.put("app_target", m.key, target=m.info(), paused=True)
    with pytest.raises(ValueError, match="不可用"):
        w.cmd("status", **w.source)
    with database(w.path) as s:
        s.put("app_target", m.key, target=m.info(), paused=False)
    with pytest.raises(ValueError):
        w.cmd("start", **grant)
    assert not w.log


def test_block_unknown_quota_and_overridden_owner_before_contact(sample, monkeypatch):
    w = sample
    request = dict(**w.source, stamp=w.cmd("status", **w.source)["stamp"], limit=8)
    fake(monkeypatch, w.log, limited=True)
    with pytest.raises(ValueError):
        w.cmd("preview", goal=GOAL, **request)
    monkeypatch.setattr(connections, "check_subscription", lambda *_: pytest.fail("quota check"))
    for phrase in ("暂缓，请写一份说明", "只用本机模型，写一份说明", "请问可以写一份说明吗？"):
        with pytest.raises(ValueError):
            w.cmd("preview", goal=phrase, **request)
    assert w.board.grant is None and not w.log


@pytest.mark.parametrize("revoke", ["", "writer", "reviewer", "member"])
def test_checked_ephemeral_models_and_read_only_replay_after_expiry(sample, monkeypatch, revoke):
    w = sample
    local = w.cmd("status")["seats"]
    view = w.cmd("status", **w.source)
    assert view["enabled"] and view["reviewer"] == 3
    assert [r["model"] for r in view["seats"]] == ["gpt-one", "gpt-one", "gpt-two"]
    assert "b" * 64 not in encode(view)
    with database(w.path) as s:
        before = list(s.get("binding"))
    grant = w.check()

    def infer(body, control):
        control.before_send()
        assert "do not silently send" not in encode(body)
        stage = body["messages"][0]["content"].split("】")[0][1:]
        assert control.config == w.models[int(stage == "复核")]
        w.log.append(stage)
        if stage == "拆解":
            text = encode(PLAN)
            w.directory.entries.clear()
            if revoke:
                with database(w.path) as s:
                    if revoke == "member":
                        target = s.last("binding", "1")["target"]
                        s.put("local_target", digest(target), target=target, paused=True)
                    else:
                        m = w.models[int(revoke == "reviewer")]
                        s.put("app_target", m.key, target=m.info(), paused=True)
        elif stage == "复核":
            ok = "原文" in body["messages"][1]["content"]
            text = encode(
                dict(
                    line=2,
                    verdict="通过" if ok else "返工",
                    reason="引用原文明确了讨论依据" if ok else "请补充引用原文的要求",
                )
            )
        else:
            text = {"执行": "独立内容", "整合": DRAFT, "返工": FINAL}[stage]
        return dict(text=text, reported_model=control.config.model, finish="stop")

    monkeypatch.setattr(connections, "infer", infer)
    run = w.cmd("start", **grant)["run"]
    w.board.thread.join(6)
    assert not w.board.thread.is_alive()
    out = w.cmd("status")
    assert "b" * 64 not in encode(out)
    assert out["current"]["id"] == run
    if revoke:
        assert w.log == ["拆解"] and out["current"]["status"] != "delivered"
        return
    assert w.log == ["拆解", "执行", "执行", "整合", "复核", "返工", "复核"]
    assert out["current"]["artifact"]["text"] == FINAL and out["seats"] == local
    assert not out["with_chatgpt"] and not out["has_chatgpt"]
    with database(w.path) as s:
        assert before == list(s.get("binding")) and not list(s.get("app_target"))
        row = s.by_id("mission", run)
        with pytest.raises(ValueError):
            document_trace.archived_seats(s, dict(row, model_pair=row["model_pair"][::-1]))
        m = w.models[0]
        s.put("app_target", m.key, target=m.info(), paused=True)
    assert w.cmd("status")["current"]["artifact"]["text"] == FINAL
    with pytest.raises(ValueError):
        w.cmd("start", **grant)
    assert len(w.log) == 7


@pytest.mark.parametrize("release", [True, False])
def test_directory_does_not_expose_account_or_offer_paused_models(tmp_path, monkeypatch, release):
    import asyncio

    import httpx
    from test_web import URL

    from nivri.web import app_for

    if release:
        (tmp_path / "work").mkdir()
        (tmp_path / "work" / ".release-workspace").touch()
    path = tmp_path / "personal.sqlite3"
    workspace(path)
    one, two, paused = [
        connections.AppModel("codex", m, "b" * 64) for m in ("gpt-one", "gpt-two", "gpt-paused")
    ]
    with database(path) as s:
        s.put("app_target", paused.key, target=paused.info(), paused=True)
    reads = []

    def catalog(cmd):
        reads.append(cmd)
        return {m.key: m for m in (one, two, paused)}

    monkeypatch.setattr(connections, "discover", catalog)

    async def exercise():
        transport = httpx.ASGITransport(app=app_for(tmp_path))
        async with httpx.AsyncClient(transport=transport, base_url=URL) as c:
            doc = (await c.get("/api/personal")).json()
            c.headers.update({"x-nivri": doc["token"], "origin": URL})
            request = dict(op="mission_catalog")
            assert (await c.post("/api/demo", json=request)).status_code == 422
            assert (
                await c.post("/api/personal", json=dict(**request, goal="private"))
            ).status_code == 422
            assert not reads
            catalog = await c.post("/api/personal", json=request)
            if release:
                assert catalog.status_code == 422 and not reads
            else:
                assert catalog.json() == {
                    "result": [{"model": m.model, "model_key": m.key} for m in (one, two)]
                }
                assert reads == [dict(op="model_discover", provider="codex")]
                assert (
                    await c.post(
                        "/api/personal",
                        json=dict(
                            op="owner_preview", change=dict(op="model_import", model_key=one.key)
                        ),
                    )
                ).status_code == 422

    asyncio.run(exercise())


def test_late_allowance_on_a_different_catalog_cannot_create_permit(sample, monkeypatch):
    w = sample

    def change(models):
        w.board.directory = connections.Directory()
        w.board.directory.offer({m.key: m for m in models})
        return dict(used=[5], models=[m.model for m in models])

    monkeypatch.setattr(connections, "check_subscription", change)
    with pytest.raises(ValueError, match="目录已更换"):
        w.check()
    assert w.board.grant is None and not w.log
