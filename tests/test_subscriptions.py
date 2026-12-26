"""Private mock protocols only. No live account, key, app process or paid request."""

import time
from pathlib import Path

import pytest

from nivri import codex_bridge, connections, engine
from nivri.provider import ProviderError
from nivri.store import database
from scripts.team_lab import initialize


def quota():
    d = dict(
        limitId="codex",
        planType="plus",
        primary=dict(usedPercent=20, resetsAt=int(time.time()) + 500),
        credits=dict(hasCredits=False, unlimited=False),
        spendControlReached=False,
    )
    return dict(rateLimits=d, rateLimitsByLimitId={"codex": d})


@pytest.mark.parametrize(
    "change",
    [
        dict(primary=None),
        dict(primary=dict(usedPercent=100, resetsAt=9999999999)),
        dict(secondary=dict(usedPercent=0, resetsAt=1)),
        dict(credits=None),
        dict(planType="business"),
        dict(credits=dict(hasCredits=True, unlimited=False)),
        dict(credits=dict(hasCredits=False, unlimited=True)),
        dict(spendControlReached=True),
        dict(rateLimitReachedType="limit"),
        dict(individualLimit={"max": 2}),
    ],
)
def test_included_usage_never_assumed(change):
    data = quota()
    assert codex_bridge.included(data) == [20]
    data["rateLimits"].update(change)
    with pytest.raises(ProviderError, match="app_quota"):
        codex_bridge.included(data)


def team(path):
    models = [connections.AppModel("codex", name, "b" * 64) for name in ("gpt-one", "gpt-two")]
    initialize(path, [m.info() for m in models], directory={m.key: m for m in models})
    with database(path) as s:
        return dict(key="local-team", expected=s.last("project", "local-team")["id"]), models


def fake(monkeypatch, log, *, limited=False):
    from contextlib import contextmanager

    class Client(codex_bridge.Client):
        @contextmanager
        def session(self):
            yield self

        def catalog(self):
            return "b" * 64, ["gpt-one", "gpt-two"]

        def account(self):
            return "b" * 64

        def call(self, method, params):
            if method == "account/rateLimits/read":
                return {} if limited else quota()
            if method == "thread/start":
                assert (
                    params["approvalPolicy"] == "never"
                    and not params["dynamicTools"]
                    and params["environments"] == []
                )
                return dict(
                    thread=dict(id="t", ephemeral=True),
                    model=params["model"],
                    modelProvider="openai",
                    isolatedDynamicTools=True,
                    approvalPolicy="never",
                    sandbox=dict(type="readOnly", networkAccess=False),
                )
            assert method == "turn/start" and not params.get("environments")
            log.append(params)
            self.inbox = iter(
                [
                    dict(
                        method="item/completed",
                        params=dict(
                            threadId="t", turnId="a", item=dict(type="agentMessage", text="hello")
                        ),
                    ),
                    dict(
                        method="turn/completed",
                        params=dict(threadId="t", turn=dict(id="a", status="completed")),
                    ),
                ]
            )
            return dict(turn=dict(id="a"))

        def read(self):
            return next(self.inbox)

    Client.folder = str(Path("."))
    monkeypatch.setattr(codex_bridge, "Client", Client)


@pytest.mark.parametrize("limited", [False, True])
def test_subscription_one_prompt_only_with_specific_ack_and_current_quota(
    tmp_path, monkeypatch, limited
):
    db = tmp_path / "personal.sqlite3"
    ref, models = team(db)
    rt = engine.Runtime(None)
    log = []
    fake(monkeypatch, log, limited=limited)
    base = dict(**ref, role=1, message="test prompt", evidence=[])
    preview = rt.action(db, "personal", dict(op="model_preview", **base))
    assert preview["messages"][1]["content"] == "test prompt"
    run = dict(op="model_run", permit=preview["permit"], external_ack=models[0].key, **base)
    with pytest.raises(ValueError, match="额度"):
        rt.action(db, "personal", run)
    run.update(subscription_ack="chatgpt-included")
    with pytest.raises(ValueError):
        rt.action(db, "demo", run)
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(run, message="changed"))
    assert not log
    result = rt.action(db, "personal", run)
    for _ in range(200):
        if not rt.active:
            break
        time.sleep(0.01)
    with database(db) as s:
        current = engine.runs(s)[-1]
    assert current["id"] == result["id"]
    assert rt.action(db, "personal", run)["duplicate"]
    if limited:
        assert current["error"] == "app_quota" and not log
    else:
        assert current["status"] == "succeeded" and current["text"] == "hello"
        assert [t["input"][0]["text"] for t in log] == ["test prompt"]


def test_named_subscriptions_and_quota_fields_are_separate():
    from nivri.subscriptions import summary

    assert "未设上限" in summary(
        "grok", dict(status="ok", usedPercent=17, payAsYouGo={"mode": "unlimited"})
    )
    with pytest.raises(ValueError):
        summary("grok", dict(status="ok", usedPercent=float("nan")))
    data = dict(
        num_turns=0,
        status="SUCCESS",
        command=dict(
            name="usage",
            data=dict(groups=[dict(buckets=[dict(id="gemini-5h", remaining_fraction=0.65)])]),
        ),
    )
    assert "65.0%" in summary("antigravity", data)
    with pytest.raises(ValueError):
        summary("antigravity", dict(data, num_turns=1))


def test_goal_grant_is_specific_to_project_payload_models_and_limit(tmp_path, monkeypatch):
    from test_missions import DRAFT, FINAL, GOAL, PLAN

    from nivri.missions import Missions
    from nivri.store import encode
    from scripts.team_lab import bind

    db = tmp_path / "personal.sqlite3"
    ref, models = team(db)
    log = []
    fake(monkeypatch, log)
    board = Missions(engine.Runtime(None))

    def cmd(op, **data):
        return board.command(db, dict(op="mission_" + op, **ref, **data))

    assert not cmd("status")["enabled"] and cmd("status")["has_chatgpt"]
    state = cmd("status", with_chatgpt=True)
    assert state["enabled"] and "account" not in state["seats"][0]
    assert state["reviewer"] == 3
    request = dict(with_chatgpt=True, stamp=state["stamp"], limit=9, goal=GOAL)
    with pytest.raises(ValueError):
        cmd("start", **request)
    grant = cmd("preview", **request)
    assert not log and grant["used"] == [20] and grant["models"] == ["gpt-one", "gpt-two"]
    request["subscription_permit"] = grant["permit"]
    for change in (
        dict(goal="different"),
        dict(limit=12),
        dict(with_chatgpt=False),
        dict(subscription_permit="other"),
    ):
        with pytest.raises(ValueError):
            cmd("start", **{**request, **change})
    assert not log

    def reply(body, control):
        assert "给出一个公开目标" not in encode(body)
        control.before_send()
        stage = body["messages"][0]["content"].split("】")[0][1:]
        assert (control.config == models[1]) == (stage == "复核")
        log.append(stage)
        if stage == "拆解":
            assert body["response_format"]["schema"]["properties"]["tasks"]
            text = encode(PLAN)
        elif stage == "复核":
            ok = "原文" in body["messages"][1]["content"]
            text = encode(
                dict(
                    line=2,
                    verdict="通过" if ok else "返工",
                    reason="引用原文使问题有依据" if ok else "请补充引用原文的要求",
                )
            )
        else:
            text = {"执行": "不附旧记录", "整合": DRAFT, "返工": FINAL}[stage]
        return dict(text=text, reported_model=control.config.model, finish="stop")

    monkeypatch.setattr(connections, "infer", reply)
    cmd("start", **request)
    board.thread.join(6)
    r = cmd("status")["current"]
    assert r["status"] == "delivered" and r["subscription"] and r["artifact"]["text"] == FINAL
    assert log == ["拆解", "执行", "执行", "整合", "复核", "返工", "复核"]
    with pytest.raises(ValueError):
        cmd("start", **request)
    request.pop("subscription_permit")
    request["stamp"] = cmd("status", with_chatgpt=True)["stamp"]
    grant = cmd("preview", **request)
    with database(db) as s:
        bind(s, dict(op="model_pause", model_key=models[1].key, paused=True))
    with pytest.raises(ValueError):
        cmd("start", **request, subscription_permit=grant["permit"])
    assert len(log) == 7


def test_checked_connection_rechecks_before_turn_and_never_switches_account(monkeypatch):
    log = []
    fake(monkeypatch, log)
    config = connections.AppModel("codex", "gpt-one", "b" * 64)
    control = connections.subscription(config, lambda: None)
    monkeypatch.setattr(control, "account", lambda: "c" * 64)
    with pytest.raises(ProviderError, match="app_account"):
        connections.infer(dict(messages=[dict(content="system"), dict(content="question")]), control)
    assert not log


def test_transport_shutdown_does_not_counterfeit_timeout():
    client = codex_bridge.Client()
    client.close_transport()
    assert not client.stopped.is_set()
    client.stop()
    assert client.stopped.is_set()
