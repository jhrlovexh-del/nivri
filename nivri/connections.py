"""Owner-selected model sources. Only application adapters implement the session interface."""

import http.client
import json
import re
import threading
import time
from dataclasses import asdict, dataclass

from . import codex_bridge, native_apps
from .provider import LocalModel, ProviderError
from .store import digest, integer, require

# A new provider supplies a client (session, catalog, answer, stop). A browser
# cannot supply an executable, an environment, an account or a command.
APPS = {
    "codex": codex_bridge.Client,
    "antigravity": native_apps.Antigravity,
    "claude": native_apps.Claude,
    "cursor": native_apps.Cursor,
    "grok": native_apps.Grok,
    "freebuff": native_apps.Freebuff,
}
ERRORS = {
    "app_quota": "无法确认个人订阅还有可用额度且不会使用额外点数，本次停止。可在 Codex 查看用量，或改用手动回填。",
    "app_missing": "找不到 Codex CLI。请在本机安装 Codex 并用 ChatGPT 登录，再重启工作台。",
    "app_account": "请核对 Codex 的 ChatGPT 登录、工作区和模型，再重新读取目录。不会改用 API 密钥。",
    "app_protocol": "没有取得完整的 Codex 响应。请确认本机 Codex 支持此连接，再检查登录与用量。",
    "app_isolation": "未能确认会话隔离或所选模型，未发送问题。请更新 Codex 后重连。",
}


@dataclass(frozen=True)
class AppModel:
    provider: str
    model: str
    account: str

    tokens = None  # The application owns generation limits.
    timeout = 120

    def __post_init__(self):
        require(
            self.provider in APPS
            and (
                re.fullmatch("[0-9a-f]{64}", self.account)
                if self.provider in ("codex", "cursor")
                else self.account
                in {
                    "grok": ("grok.com", "cursor.com", "x.ai"),
                    "antigravity": ("current",),
                    "freebuff": ("manual",),
                    "claude": ("manual",),
                }[self.provider]
            ),
            "无效的应用连接",
        )
        if self.provider == "claude":
            require(self.model == native_apps.Claude.slot, "Claude 只提供当前会话的手动交接")
        LocalModel(self.model, 8080)

    @property
    def key(self):
        return "app-" + digest(self.info())

    def info(self):
        return asdict(self)

    def control(self):
        # A login or an acknowledgement cannot prove remaining free usage.
        raise ValueError("未核实本次免费额度，已停止发送。可预览或手动回填。")


def infer(body, control):
    try:
        with control.session():
            if control.config.provider == "codex":
                return control.answer(
                    control.config,
                    body["messages"],
                    schema=(body.get("response_format") or {}).get("schema"),
                )
            return control.answer(control.config, body["messages"])
    except ProviderError as exc:
        if control.config.provider != "codex" and str(exc) in ERRORS:
            raise ProviderError("native_failed") from None
        raise


def subscription(config, before_send):
    """Only an explicit personal request may enter this path. Legacy control stays off."""
    require(isinstance(config, AppModel) and config.provider == "codex", "此来源仅可手动转交")
    client = codex_bridge.Client()
    client.config = config
    client.before_send = before_send
    return client


def check_subscription(expected):
    """Account/model/allowance metadata only. No thread, prompt or token in the result."""
    require(expected and all(m.provider == "codex" for m in expected), "请选择 ChatGPT 模型")
    c = codex_bridge.Client()
    timer = threading.Timer(30, c.stop)
    timer.daemon = True
    timer.start()
    try:
        with c.session():
            account, names = c.catalog()
            if any(m.account != account or m.model not in names for m in expected):
                raise ProviderError("app_account")
            return dict(models=[m.model for m in expected], used=c.allowance())
    except ProviderError as exc:
        raise ValueError(ERRORS.get(str(exc), ERRORS["app_protocol"])) from None
    finally:
        timer.cancel()


def _listed(client):
    timer = threading.Timer(20, client.stop)
    timer.daemon = True
    timer.start()
    try:
        with client.session():
            return client.catalog()
    except ProviderError as exc:
        msg = ERRORS.get(str(exc), ERRORS["app_protocol"])
        if getattr(client, "provider", None) == "claude" and str(exc) != "app_missing":
            msg = "没有核实 Claude Code 默认个人方案登录。请在官方客户端查看账号和方案，不能用 API 登录代替。"
        elif not isinstance(client, codex_bridge.Client):
            msg = "请先安装并登录 " + client.LABEL + " 的官方命令行，再重新读取目录。"
        raise ValueError(msg) from None
    finally:
        timer.cancel()


def _local(port):
    connection = http.client.HTTPConnection("127.0.0.1", integer(port, 1024, 65535), timeout=4)
    try:
        connection.request("GET", "/v1/models", headers={"Accept": "application/json"})
        result = connection.getresponse()
        if result.status != 200:
            raise ValueError
        raw = result.read(262145)
        if len(raw) > 262144:
            raise ValueError
        return [m["id"] for m in json.loads(raw)["data"] if isinstance(m, dict) and "id" in m]
    except (OSError, http.client.HTTPException, ValueError, TypeError, KeyError, RecursionError):
        raise ValueError("无法读取本机 /v1/models 目录。请核对端口，或手动登记模型。") from None
    finally:
        connection.close()


def discover(d):
    source = d.get("provider")
    local = source == "local"
    require(
        set(d) == ({"op", "provider", "port"} if local else {"op", "provider"})
        and (local or source in APPS),
        "请选择支持的模型来源",
    )
    if local:
        identifiers = _local(d["port"])
    else:
        account, identifiers = _listed(APPS[source]())
    options = {}
    for name in identifiers:
        try:
            model = LocalModel(name, d["port"]) if local else AppModel(source, name, account)
        except ValueError:
            continue
        key = digest(model.info()) if local else model.key
        options[key] = model
    require(options, "没有可用的文本模型，请核对登录和服务。")
    return options


def available():
    """Local executable discovery only. Login is checked on demand."""
    result = {}
    for provider, client in APPS.items():
        try:
            native_apps.executable(*getattr(client, "commands", ("codex",)))
            installed = True
        except ProviderError:
            installed = False
        result[provider] = dict(label=client.LABEL, installed=installed)
    return result


class Directory:
    """An explicit discovery offers only known models for a short time, never permission to run."""

    def __init__(self):
        self.entries = {}

    def offer(self, options):
        now = time.monotonic()
        self.entries = {k: v for k, v in self.entries.items() if v[0] > now}
        self.entries.update({k: (now + 600, m) for k, m in options.items()})
        return [dict(model_key=k, **m.info()) for k, m in options.items()]

    def resolve(self, key):
        until, model = self.entries.get(key, (0, None))
        require(model and until > time.monotonic(), "请重新读取模型目录并选择模型")
        return model


def connected(s, *, paused=False):
    models = {}
    for row in s.get("app_target"):
        model = AppModel(**row["target"])
        require(row["key"] == model.key, "订阅模型记录不一致")
        if row.get("paused", False) == paused:
            models[model.key] = model
        else:
            models.pop(model.key, None)
    return models
