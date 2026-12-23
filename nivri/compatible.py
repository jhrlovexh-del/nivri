"""Operator-provisioned HTTPS Chat Completions endpoints for a single public question."""

import json
import os
import re
from dataclasses import asdict, dataclass

from .provider import LocalModel, ProviderError
from .store import clean, digest, require


@dataclass(frozen=True)
class Endpoint:
    host: str
    model: str
    unmetered: bool
    path: str = "/v1/chat/completions"
    tokens: int = 256
    timeout: int = 75
    auth: str = "windows"

    def __post_init__(self):
        LocalModel(self.model, 8443, self.tokens, self.timeout)
        require(
            self.unmetered is True and self.auth in ("none", "windows"), "仅支持明确声明免计费的接口"
        )
        require(
            isinstance(self.host, str)
            and len(self.host) < 254
            and "skydive" not in re.sub(r"[^a-z0-9]", "", self.host)
            and "skydive" not in re.sub(r"[^a-z0-9]", "", str(self.path).lower())
            and re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", self.host),
            "invalid HTTPS host",
        )
        require(
            isinstance(self.path, str)
            and len(self.path) <= 160
            and re.fullmatch(r"(?:/[a-zA-Z0-9_-]+)*/chat/completions", self.path),
            "invalid HTTPS path",
        )
        clean(asdict(self))

    def info(self):
        return asdict(self)

    @property
    def key(self):
        return "https-" + digest(self.info())

    def credential(self):
        if self.auth == "none":
            return None
        try:
            from keyring.backends.Windows import WinVaultKeyring

            value = WinVaultKeyring().get_password("Nivri/" + self.host + self.path, self.model)
            if isinstance(value, str) and re.fullmatch(r"[!-~]{1,4096}", value):
                return value
        except Exception:
            pass
        raise ProviderError("unavailable")


def catalog():
    try:
        records = json.loads(os.environ.get("NIVRI_HTTPS_MODELS", "[]"))
        require(isinstance(records, list), "invalid list")
        entries = [Endpoint(**r) for r in records]
        return {model.key: model for model in entries}
    except (ValueError, TypeError, RecursionError):
        return {}
