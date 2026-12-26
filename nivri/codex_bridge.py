"""Use the signed-in Codex app server over private stdio. No credentials or user commands."""

import json
import os
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager

from . import __version__
from .provider import ProviderError
from .store import clean, digest


def included(snapshot):
    """Accept a current, unambiguous personal allowance with no spendable credits."""
    limits = snapshot.get("rateLimits") or {}
    buckets = snapshot.get("rateLimitsByLimitId") or {}
    credits = limits.get("credits") or {}
    if (
        limits.get("limitId") != "codex"
        or limits.get("planType") not in ("free", "go", "plus", "pro", "prolite")
        or buckets != {"codex": limits}
        or credits.get("hasCredits") is not False
        or credits.get("unlimited") is not False
        or limits.get("individualLimit") is not None
        or limits.get("spendControlReached") is not False
        or limits.get("rateLimitReachedType") is not None
    ):
        raise ProviderError("app_quota")
    windows = [limits.get("primary")]
    if limits.get("secondary") is not None:
        windows.append(limits["secondary"])
    for window in windows:
        if not isinstance(window, dict) or not (
            type(window.get("usedPercent")) is int
            and 0 <= window["usedPercent"] < 100
            and type(window.get("resetsAt")) is int
            and window["resetsAt"] > time.time()
        ):
            raise ProviderError("app_quota")
    return [w["usedPercent"] for w in windows]


class Client:
    LABEL = "ChatGPT · Codex"

    def __init__(self):
        self.process = None
        self.stopped = threading.Event()
        self.sequence = 0
        self.identified = False

    def stop(self):
        self.stopped.set()
        self.close_transport()

    def close_transport(self):
        # A clean exit is not a user cancellation. Runtime checks stopped on publication.
        process = self.process
        if process and process.poll() is None:
            try:
                process.kill()
            except OSError:
                pass

    @contextmanager
    def session(self):
        # Never search the project directory, accept a command line from the UI,
        # or pass an API key as a fallback when a subscription has expired.
        from .native_apps import executable

        binary = executable("codex")
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith(
                ("OPENAI_", "NIVRI_", "CODEX_API_", "CODEX_CI_", "AZURE_OPENAI_")
            )
        }
        try:
            with tempfile.TemporaryDirectory(prefix="nivri-") as folder:
                self.folder = folder
                with subprocess.Popen(
                    [binary, "app-server", "--forced-login-method", "chatgpt", "--stdio"],
                    cwd=folder,
                    env=env,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                ) as process:
                    self.process = process
                    try:
                        self.call(
                            "initialize",
                            dict(
                                clientInfo=dict(name="nivri", title="Nivri", version=__version__),
                                capabilities=dict(experimentalApi=True),
                            ),
                        )
                        self.write(dict(method="initialized", params={}))
                        yield self
                    finally:
                        self.close_transport()
                        process.wait()
                        self.process = None
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            RecursionError,
        ):
            raise ProviderError("app_protocol") from None

    def write(self, message):
        if self.stopped.is_set():
            raise ProviderError("cancelled")
        self.process.stdin.write((json.dumps(message) + "\n").encode())
        self.process.stdin.flush()

    def read(self):
        raw = self.process.stdout.readline(2_000_001)
        if not raw.endswith(b"\n") or len(raw) > 2_000_000:
            raise ProviderError("app_protocol")
        event = json.loads(raw)
        # Never approve or answer a server request for tools, login or user input.
        if not isinstance(event, dict) or "method" in event and "id" in event:
            raise ProviderError("app_protocol")
        if self.identified and event.get("method") == "account/updated":
            raise ProviderError("app_account")
        return event

    def call(self, method, params):
        self.sequence += 1
        self.write(dict(method=method, params=params, id=self.sequence))
        while True:
            msg = self.read()
            if msg.get("id") == self.sequence:
                if not isinstance(msg.get("result"), dict):
                    raise ProviderError("app_protocol")
                return msg["result"]

    def account(self):
        result = self.call("account/read", dict(refreshToken=False))
        account = result.get("account") or {}
        identity = result.get("userId") or account.get("email")
        self.identified = True
        if account.get("type") != "chatgpt" or not identity:
            raise ProviderError("app_account")
        return digest(["codex", identity, account.get("workspaceName"), account.get("planType")])

    def catalog(self):
        account = self.account()
        choices = {}
        cursor = None
        for _ in range(10):
            page = self.call(
                "model/list",
                dict(modelProvider="openai", includeHidden=False, cursor=cursor, limit=100),
            )
            for m in page["data"]:
                name = m.get("model")
                if name and not m.get("hidden") and "text" in m.get("inputModalities", ["text"]):
                    choices[name] = bool(m.get("isDefault"))
            cursor = page.get("nextCursor")
            if not cursor:
                return account, sorted(choices, key=lambda name: not choices[name])
        raise ProviderError("app_protocol")

    def isolate(self, config, instructions):
        account, choices = self.catalog()
        if account != config.account or config.model not in choices:
            raise ProviderError("app_account")
        session = self.call(
            "thread/start",
            dict(
                model=config.model,
                modelProvider="openai",
                allowProviderModelFallback=False,
                cwd=self.folder,
                ephemeral=True,
                isolatedDynamicTools=True,
                dynamicTools=[],
                environments=[],
                approvalPolicy="never",
                sandbox="read-only",
                baseInstructions=instructions,
                developerInstructions="仅输出文本。",
            ),
        )
        thread = session["thread"]
        if (
            session.get("model") != config.model
            or session.get("modelProvider") != "openai"
            or session.get("isolatedDynamicTools") is not True
            or thread.get("ephemeral") is not True
            or session.get("instructionSources")
            or session.get("approvalPolicy") != "never"
            or session.get("sandbox", {}).get("type") != "readOnly"
            or session["sandbox"].get("networkAccess") is not False
            or not thread.get("id")
        ):
            raise ProviderError("app_isolation")
        if self.account() != config.account:
            raise ProviderError("app_account")
        return thread["id"]

    def allowance(self):
        return included(self.call("account/rateLimits/read", {}))

    def answer(self, config, messages, *, schema=None):
        thread = self.isolate(config, messages[0]["content"])
        self.allowance()
        if self.account() != config.account:
            raise ProviderError("app_account")
        if getattr(self, "before_send", None):
            self.before_send()
        turn = self.call(
            "turn/start",
            dict(
                threadId=thread,
                environments=[],
                **({"outputSchema": schema} if schema else {}),
                input=[
                    dict(type="text", text=messages[1]["content"], text_elements=[]),
                ],
            ),
        )["turn"]["id"]
        reply = None
        usage = {}
        while True:
            event = self.read()
            method = event.get("method")
            params = event.get("params") or {}
            if params.get("threadId") != thread:
                continue
            if method in ("model/rerouted", "model/verification", "error"):
                raise ProviderError("app_protocol")
            if method == "turn/completed" and params["turn"]["id"] == turn:
                if params["turn"].get("status") != "completed" or not reply:
                    raise ProviderError("app_protocol")
                result = dict(text=reply, finish="stop", reported_model=config.model, **usage)
                try:
                    clean(result)
                except ValueError:
                    raise ProviderError("filtered_reply") from None
                return result
            if params.get("turnId") != turn:
                continue
            if method == "thread/tokenUsage/updated":
                last = params["tokenUsage"]["last"]
                usage = {
                    k: last[v]
                    for k, v in (
                        ("prompt_tokens", "inputTokens"),
                        ("completion_tokens", "outputTokens"),
                    )
                    if type(last.get(v)) is int
                }
            if method == "item/completed":
                item = params["item"]
                if item.get("type") not in (
                    "agentMessage",
                    "reasoning",
                    "userMessage",
                    "contextCompaction",
                    "plan",
                ):
                    raise ProviderError("app_isolation")
                if item.get("type") == "agentMessage" and item.get("phase") in (None, "final_answer"):
                    reply = item["text"].strip()
                    if len(reply) > 8000:
                        raise ProviderError("invalid_reply")
