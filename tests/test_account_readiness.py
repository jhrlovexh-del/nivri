"""A provider can expose sign-in without proving available models or authorizing a turn."""

import pytest

from nivri import connections, native_apps, subscriptions
from nivri.store import encode

OK = dict(
    loggedIn=True,
    authMethod="claude.ai",
    subscriptionType="pro",
    apiProvider="firstParty",
    email="private-test",
    orgId="private-org",
    configDirectory="private-home",
)


def test_personal_plan_is_one_manual_slot_not_a_model_catalog_or_a_permit(monkeypatch):
    calls = []

    def only_status(self, args, payload=b"", *, metadata=False):
        assert args == ["auth", "status", "--json"] and not payload and not metadata
        calls.append(self.provider)
        return encode(OK)

    monkeypatch.setattr(native_apps, "executable", lambda *_: "client.exe")
    monkeypatch.setattr(native_apps.Native, "invoke", only_status)
    assert connections.available()["claude"]["installed"] and not calls
    options = connections.discover(dict(op="model_discover", provider="claude"))
    assert len(options) == 1 and calls == ["claude"]
    model = next(iter(options.values()))
    assert model.model == "claude-manual" and model.account == "manual"
    info = subscriptions.inspect(dict(op="subscription_status", provider="claude"))
    assert info["count"] is None and info["mode"] == "manual" and info["login"] == "Claude Pro"
    assert "未核实" in info["quota"] and "private" not in encode([model.info(), info])
    with pytest.raises(ValueError):
        connections.subscription(model, lambda: None)
    with pytest.raises(ValueError):
        model.control()
    assert calls == ["claude", "claude"]


def claude_stub(monkeypatch, body):
    monkeypatch.setattr(native_apps, "executable", lambda *a: "client.exe")
    monkeypatch.setattr(native_apps.Native, "invoke", lambda *a, **kw: body)


@pytest.fixture(autouse=True)
def clean_profile(monkeypatch):
    for key in ("CLAUDE_CONFIG_DIR", "CLAUDE_SECURE_STORAGE_DIR"):
        monkeypatch.delenv(key, raising=False)


@pytest.mark.parametrize(
    "change",
    [
        dict(loggedIn=False),
        dict(loggedIn=1),
        dict(authMethod="api_key"),
        dict(authMethod="console"),
        dict(authMethod="claude.ai", apiKeySource="environment"),
        dict(subscriptionType="enterprise"),
        dict(subscriptionType=None),
        dict(subscriptionType="team"),
        dict(apiProvider="bedrock"),
        dict(apiProvider="vertex"),
    ],
)
def test_only_recognized_personal_plan_metadata_can_be_used_for_handoff(monkeypatch, change):
    claude_stub(monkeypatch, encode(dict(OK, **change)))
    for method, op in [
        (connections.discover, "model_discover"),
        (subscriptions.inspect, "subscription_status"),
    ]:
        with pytest.raises(ValueError) as error:
            method(dict(op=op, provider="claude"))
        assert "private" not in str(error.value)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "private-error",
        "[]",
        "null",
        '{"subscriptionType":"pro","loggedIn":true}',
        '{"loggedIn":false,"loggedIn":true,"authMethod":"claude.ai","subscriptionType":"max"}',
        '{"loggedIn":true,"authMethod":"claude.ai","subscriptionType":"pro","apiKeySource":NaN}',
        '{"loggedIn":true,"authMethod":"claude.ai","subscriptionType":"pro"}"second"',
        " " * 262145 + encode(OK),
    ],
)
def test_malformed_reply_is_neither_a_plan_nor_a_credential(monkeypatch, raw):
    claude_stub(monkeypatch, raw)
    with pytest.raises(ValueError, match="未发送任务"):
        subscriptions.inspect(dict(op="subscription_status", provider="claude"))


@pytest.mark.parametrize("source", ["CLAUDE_CONFIG_DIR", "CLAUDE_SECURE_STORAGE_DIR"])
def test_a_named_profile_cannot_fall_back_to_another_account(monkeypatch, source):
    monkeypatch.setattr(native_apps, "executable", lambda *a: "client.exe")
    monkeypatch.setattr(
        native_apps.Native,
        "invoke",
        lambda *a, **kw: pytest.fail("must not silently use default profile"),
    )
    monkeypatch.setenv(source, "another-profile")
    with pytest.raises(ValueError, match="个人方案"):
        connections.discover(dict(op="model_discover", provider="claude"))


def test_untrusted_overrides_are_not_inherited_for_a_status_check(monkeypatch):
    import subprocess

    forbidden = [
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "CLAUDE_CODE_USE_BEDROCK",
        "CLAUDE_CODE_OAUTH_TOKEN",
        "AWS_PROFILE",
        "NIVRI_TEST",
    ]
    for key in forbidden:
        monkeypatch.setenv(key, "SHOULD_NOT_PASS")
    monkeypatch.setattr(native_apps, "executable", lambda *a: "client.exe")

    class Fake:
        returncode = 0

        def __init__(self, args, **kwargs):
            assert args == ["client.exe", "auth", "status", "--json"]
            assert set(kwargs["env"]).isdisjoint(forbidden)
            assert "SHOULD_NOT_PASS" not in encode(kwargs["env"])
            assert kwargs["stdin"] == subprocess.PIPE

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def communicate(self, payload):
            assert payload == b""
            return encode(OK).encode(), None

    monkeypatch.setattr(native_apps.subprocess, "Popen", Fake)
    assert len(connections.discover(dict(op="model_discover", provider="claude"))) == 1


def test_direct_execution_and_fake_model_ids_are_not_offered_by_the_cli():
    from nivri.provider import ProviderError

    with pytest.raises(ValueError, match="手动交接"):
        connections.AppModel("claude", "opus-auto", "manual")
    with pytest.raises(ValueError):
        connections.AppModel("claude", "claude-manual", "tenant")
    with pytest.raises(ProviderError):
        native_apps.Claude().answer(None, [])
    for field in ("account", "model", "command", "message"):
        with pytest.raises(ValueError):
            subscriptions.inspect(dict(op="subscription_status", provider="claude", **{field: "x"}))


def test_grok_via_cursor_and_gemini_use_separate_measurements(monkeypatch):
    monkeypatch.setattr(native_apps, "executable", lambda *a: "client.exe")
    account = ["cursor.com"]

    def catalog(client):
        return account[0], ["test"]

    monkeypatch.setattr(native_apps.Native, "catalog", catalog)
    data = dict(status="ok", usedPercent=35, payAsYouGo=dict(mode="disabled"))

    def invoke(client, cmd):
        assert cmd == ["usage", "--json"]
        return encode(data)

    monkeypatch.setattr(native_apps.Native, "invoke", invoke)
    info = subscriptions.inspect(dict(op="subscription_status", provider="grok"))
    assert "Cursor" in info["note"] and "已关闭" in info["note"] and info["mode"] == "manual"
    assert info["count"] == 1 and "cursor.com" in info["login"]
    account[0] = "current"
    bucket = dict(id="gemini-weekly", remaining_fraction=0.4)
    data = dict(
        command=dict(name="usage", data=dict(groups=[dict(buckets=[bucket])])),
        num_turns=0,
        status="SUCCESS",
    )
    info = subscriptions.inspect(dict(op="subscription_status", provider="antigravity"))
    assert "40.0%" in info["note"] and "额外点数" in info["quota"] and info["mode"] == "manual"
    data["command"]["data"]["groups"][0]["buckets"].append(dict(bucket, remaining_fraction=1))
    with pytest.raises(ValueError, match="无法核实"):
        subscriptions.inspect(dict(op="subscription_status", provider="antigravity"))


def test_malformed_quota_is_rejected_even_when_some_other_values_parse():
    with pytest.raises(ValueError):
        subscriptions.summary("grok", dict(status="ok", usedPercent=5, payAsYouGo=[]))
    with pytest.raises(ValueError):
        subscriptions.summary(
            "antigravity",
            dict(command=dict(name="usage", data=dict(groups=[])), status="SUCCESS", num_turns=False),
        )


def test_quota_for_one_selected_model_cannot_silently_follow_another_account(monkeypatch):
    from contextlib import nullcontext

    first = "c" * 64
    second = "f" * 64
    key = connections.AppModel("codex", "gpt-review", first).key
    account = [first]
    models = [["gpt-one", "gpt-review"]]
    attempts = []

    class Client:
        def stop(self):
            pass

        def session(self):
            return nullcontext(self)

        def catalog(self):
            return account[0], models[0]

        def allowance(self):
            attempts.append("usage")
            return [25]

    monkeypatch.setitem(connections.APPS, "codex", Client)
    cmd = dict(op="subscription_status", provider="codex", model_key=key)
    report = subscriptions.inspect(cmd)
    assert report["count"] == 2 and report["mode"] == "scoped" and first not in encode(report)
    account[0] = second
    with pytest.raises(ValueError, match="重新读取"):
        subscriptions.inspect(cmd)
    account[0] = first
    models[0] = ["gpt-one"]
    with pytest.raises(ValueError, match="重新读取"):
        subscriptions.inspect(cmd)
    assert attempts == ["usage"]
    for malformed in (None, "", "user", "app-" + "f" * 63, ["wrong"]):
        with pytest.raises(ValueError):
            subscriptions.inspect(dict(cmd, model_key=malformed))
    assert attempts == ["usage"]
