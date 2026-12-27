"""Official CLI entry points, never a terminal command supplied by the UI."""

import json
import os
import re
import subprocess
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from .provider import ProviderError
from .store import clean, require

DENY = {
    "permissions": {
        "deny": [
            f"{action}(*)"
            for action in (
                "read_file",
                "write_file",
                "command",
                "mcp",
                "read_url",
                "execute_url",
                "download_url",
            )
        ]
    }
}


def _distinct(items):
    output = dict(items)
    if len(output) != len(items):
        raise ProviderError("app_protocol")
    return output


def _bad_number(_):
    raise ProviderError("app_protocol")


def status_json(text):
    """Refuse conflicting metadata and never return a raw status to the browser."""
    if not isinstance(text, str) or not text.strip() or len(text) > 262144:
        raise ProviderError("app_protocol")
    try:
        value = json.loads(text, object_pairs_hook=_distinct, parse_constant=_bad_number)
    except (TypeError, ValueError, RecursionError):
        raise ProviderError("app_protocol") from None
    if type(value) is not dict:
        raise ProviderError("app_protocol")
    return value


def executable(*names):
    paths = [p for p in os.get_exec_path() if os.path.isabs(p)]
    for name in names:
        for folder in paths:
            for ext in (
                ((".exe", ".cmd") if name == "freebuff" else (".exe",)) if os.name == "nt" else ("",)
            ):
                target = Path(folder) / (name + ext)
                if target.is_file() and os.access(target, os.X_OK):
                    return str(target)
    raise ProviderError("app_missing")


def parse_catalog(provider, raw):
    text = re.sub(r"\x1b\[[\d;]*m", "", raw)
    if provider == "antigravity":
        names = re.findall(r"(?m)^([a-z0-9][a-zA-Z0-9.+_-]{0,95})\t[^\n]+", text)
        return "current", list(dict.fromkeys(names))
    login = re.search(r"You are logged in with (cursor\.com|grok\.com|x\.ai)\.", text)
    if not login:
        raise ProviderError("app_account")
    names = re.findall(
        r"(?m)^[ \t]*[-*] ([a-zA-Z0-9][a-zA-Z0-9.+_/-]{0,95})(?: \(default\))?\s*$", text
    )
    return login[1], list(dict.fromkeys(n for n in names if n != "default"))


class Native:
    def __init__(self):
        self.stopped = threading.Event()
        self.process = None

    def stop(self):
        self.stopped.set()
        p = self.process
        if p and p.poll() is None:
            try:
                p.kill()
            except OSError:
                pass

    @contextmanager
    def session(self):
        self.binary = executable(*self.commands)
        try:
            with tempfile.TemporaryDirectory(prefix="nivri-cli-", ignore_cleanup_errors=True) as folder:
                self.folder = folder
                yield self
        except (
            OSError,
            subprocess.SubprocessError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            RecursionError,
        ):
            raise ProviderError("app_protocol") from None

    def invoke(self, args, payload=b"", *, metadata=False):
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith(
                (
                    "NIVRI_",
                    "OPENAI_",
                    "XAI_",
                    "GROK_",
                    "CURSOR_",
                    "GOOGLE_API_",
                    "GOOGLE_APPLICATION_CREDENTIALS",
                    "GEMINI_",
                    "ANTIGRAVITY_",
                )
            )
        }
        if self.stopped.is_set():
            raise ProviderError("cancelled")
        if getattr(self, "provider", None) == "claude":
            allowed = {
                "PATH",
                "SYSTEMROOT",
                "WINDIR",
                "SYSTEMDRIVE",
                "USERPROFILE",
                "HOME",
                "LOCALAPPDATA",
                "APPDATA",
                "TEMP",
                "TMP",
                "TMPDIR",
                "PATHEXT",
            }
            env = {k: v for k, v in env.items() if k.upper() in allowed}
        with subprocess.Popen(
            [self.binary, *args],
            cwd=self.folder,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE if metadata else subprocess.DEVNULL,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as proc:
            self.process = proc
            if self.stopped.is_set():
                self.stop()
                raise ProviderError("cancelled")
            out, err = proc.communicate(payload)
            self.process = None
            if proc.returncode or len(out) > 4_000_000:
                raise ProviderError("app_protocol")
            return (out + b"\n" + (err or b"")).decode("utf8", errors="replace")

    def catalog(self):
        if self.provider == "grok" and not self.invoke(["--version"], metadata=True).strip().startswith(
            "grok "
        ):
            raise ProviderError("app_protocol")
        return parse_catalog(self.provider, self.invoke(["models"], metadata=True))

    def answer(self, config, messages):
        account, names = self.catalog()
        if account != config.account or config.model not in names:
            raise ProviderError("app_account")
        prompt = "\n\n".join(m["content"] for m in messages)
        reply = self.ask(config.model, prompt)
        if not isinstance(reply, str) or not 0 < len(reply.strip()) <= 8000:
            raise ProviderError("invalid_reply")
        result = dict(text=reply.strip(), finish="stop")
        try:
            clean(result)
        except ValueError:
            raise ProviderError("filtered_reply") from None
        return result


class Antigravity(Native):
    LABEL = "Antigravity"
    provider = "antigravity"
    commands = ("agy",)

    def ask(self, model, prompt):
        raw = self.invoke(
            [
                "--no-server",
                "--model",
                model,
                "--settings",
                json.dumps(DENY),
                "--input-format",
                "stream-json",
                "--output-format",
                "stream-json",
                "--print-timeout",
                "90s",
            ],
            (json.dumps(dict(event="user", message=dict(content=prompt))) + "\n").encode(),
        )
        events = [json.loads(line) for line in raw.splitlines() if line.strip()]
        initial = [e["init"] for e in events if e.get("event") == "init"]
        results = [e["result"] for e in events if e.get("event") == "result"]
        if len(initial) != 1 or initial[0].get("model") != model:
            raise ProviderError("wrong_model")
        if len(results) == 1 and results[0].get("status") == "SUCCESS":
            return results[0]["response"]
        raise ProviderError("app_protocol")


class Cursor(Native):
    LABEL = "Cursor"
    provider = "cursor"
    commands = ("cursor-agent",)

    def catalog(self):
        from .store import digest

        status = self.invoke(["status"], metadata=True)
        users = set(re.findall(r"[\w.+-]+@[\w.-]+\.\w+", status))
        if len(users) != 1 or not re.search(r"(?i)logged in as", status):
            raise ProviderError("app_account")
        raw = self.invoke(["--list-models"], metadata=True)
        names = re.findall(r"(?m)^[ \t]*(?:[-*] )?([a-zA-Z0-9][\w.+/-]*)\s+[-–—]\s+.+$", raw)
        return digest(["cursor", users.pop().casefold()]), names


class Grok(Native):
    LABEL = "Grok Build"
    provider = "grok"
    commands = ("grok",)

    def ask(self, model, prompt):
        # Single-turn input on stdin. Never put the prompt in argv or in shell syntax.
        return self.invoke(
            [
                "--model",
                model,
                "--no-memory",
                "--no-subagents",
                "--disable-web-search",
                "--tools",
                "",
                "--permission-mode",
                "dontAsk",
                "--max-turns",
                "1",
                "--verbatim",
                "--output-format",
                "plain",
                "--single",
            ],
            prompt.encode("utf8"),
        )


class Claude(Native):
    """One handoff slot. A sign-in report is neither model discovery nor quota data."""

    LABEL = "Claude Code"
    provider = "claude"
    commands = ("claude",)
    slot = "claude-manual"

    def personal_plan(self):
        if os.environ.get("CLAUDE_CONFIG_DIR") or os.environ.get("CLAUDE_SECURE_STORAGE_DIR"):
            raise ProviderError("app_account")
        info = status_json(self.invoke(["auth", "status", "--json"]))
        if (
            info.get("loggedIn") is not True
            or info.get("authMethod") != "claude.ai"
            or info.get("apiProvider", "firstParty") != "firstParty"
            or info.get("apiKeySource") not in (None, "none")
            or info.get("subscriptionType") not in ("pro", "max", "ultra")
        ):
            raise ProviderError("app_account")
        return "Claude " + info["subscriptionType"].title()

    def catalog(self):
        self.personal_plan()
        return "manual", [self.slot]

    def answer(self, config, messages):
        raise ProviderError("app_protocol")


class Freebuff(Native):
    LABEL = "Freebuff"
    provider = "freebuff"
    commands = ("freebuff",)

    def catalog(self):
        # An interactive app, not a verified login or an individual model.
        return "manual", ["Freebuff"]

    def ask(self, model, prompt):
        raise ProviderError("app_protocol")


def open_freebuff():
    """Open the official interactive client only. No pasted text, auto-trust or shell."""
    require(os.name == "nt", "请在系统终端中打开 Freebuff，再回填结果")
    try:
        binary = Path(executable("freebuff"))
        args = [str(binary)]
        if binary.suffix.lower() == ".cmd":
            # The npm shim is a batch program. Run its installed entry directly.
            entry = binary.parent / "node_modules" / "freebuff" / "index.js"
            require(entry.is_file(), "请在终端中打开 Freebuff")
            args = [executable("node"), str(entry)]
        folder = Path(tempfile.mkdtemp(prefix="nivri-freebuff-"))
        try:
            child = subprocess.Popen(
                args,
                cwd=folder,
                creationflags=subprocess.CREATE_NEW_CONSOLE,
                env={
                    k: v
                    for k, v in os.environ.items()
                    if not k.upper().startswith(("NIVRI_", "OPENAI_", "CODEX_"))
                },
            )
        except OSError:
            folder.rmdir()
            raise

        def release():
            child.wait()
            try:
                folder.rmdir()  # Leave any user-created files intact.
            except OSError:
                pass

        threading.Thread(target=release, daemon=True).start()
    except (OSError, ProviderError):
        raise ValueError("无法启动 Freebuff，请在终端中手动打开。") from None
