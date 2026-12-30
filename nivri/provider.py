"""Small, explicitly configured chat client. No proxy, redirect or tool support."""

import http.client
import json
import os
import re
import socket
import threading
from dataclasses import dataclass

from .store import clean, encode, integer, require


class ProviderError(Exception):
    """Only these short codes may be shown or persisted. Never copy a remote error body."""


@dataclass(frozen=True)
class LocalModel:
    model: str
    port: int
    tokens: int = 256
    timeout: int = 75

    def __post_init__(self):
        require(
            isinstance(self.model, str)
            and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,95}", self.model),
            "请配置有效的模型标识",
        )
        require("skydive" not in re.sub("[^a-z0-9]", "", self.model.lower()), "该渠道不可用")
        clean(self.model)
        integer(self.port, 1024, 65535)
        integer(self.tokens, 32, 1024)
        integer(self.timeout, 3, 180)

    @classmethod
    def configured(cls):
        name = os.environ.get("NIVRI_MODEL", "")
        port = os.environ.get("NIVRI_MODEL_PORT", "")
        if not name and not port:
            return None
        if not port.isdecimal():
            raise ValueError("NIVRI_MODEL_PORT 必须是本机端口")
        return cls(
            name,
            int(port),
            int(os.getenv("NIVRI_MAX_TOKENS", "256")),
            int(os.getenv("NIVRI_TIMEOUT", "75")),
        )

    def info(self):
        return dict(model=self.model, port=self.port, tokens=self.tokens, timeout=self.timeout)


class Control:
    def __init__(self, config):
        self.config = config
        self.connection = (
            http.client.HTTPConnection("127.0.0.1", config.port, timeout=config.timeout)
            if isinstance(config, LocalModel)
            else http.client.HTTPSConnection(config.host, timeout=config.timeout)
        )
        self.stopped = threading.Event()

    def stop(self):
        self.stopped.set()
        sock = self.connection.sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def parse(data, model, *, receipt=False):
    try:
        reply = json.loads(data)
        if not isinstance(reply, dict) or reply.get("model", model) != model:
            raise ProviderError("wrong_model")
        choices = reply["choices"]
        if not isinstance(choices, list) or len(choices) != 1:
            raise ProviderError("invalid_reply")
        msg = choices[0]["message"]
        finish = choices[0]["finish_reason"]
        if msg.get("role") != "assistant" or msg.get("tool_calls") or msg.get("function_call"):
            raise ProviderError("invalid_reply")
        text = msg["content"]
        if (
            not isinstance(text, str)
            or not text.strip()
            or len(text) > 8000
            or finish not in ("stop", "length")
        ):
            raise ProviderError("invalid_reply")
        usage = reply.get("usage") or {}
        result = dict(text=text.strip(), finish=finish)
        if receipt and "model" in reply:
            result["reported_model"] = model
        for key in ("prompt_tokens", "completion_tokens"):
            if key in usage and usage[key] is not None:
                result[key] = integer(usage[key])
        try:
            clean(result)
            encode(result).encode("utf-8")
        except ValueError:
            raise ProviderError("filtered_reply") from None
        return result
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RecursionError):
        raise ProviderError("invalid_reply") from None


def infer(body, control):
    conn = control.connection
    if control.stopped.is_set():
        raise ProviderError("cancelled")
    try:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        path = "/v1/chat/completions"
        token = None
        if not isinstance(control.config, LocalModel):
            path = control.config.path
            token = control.config.credential()
            if token:
                headers["Authorization"] = "Bearer " + token
        conn.connect()
        if control.stopped.is_set():
            raise ProviderError("cancelled")
        conn.request(
            "POST",
            path,
            body=encode(body).encode("utf8"),
            headers=headers,
        )
        res = conn.getresponse()
        if res.status != 200:
            raise ProviderError("service_error")
        data = res.read(131073)
        if len(data) > 131072:
            raise ProviderError("invalid_reply")
        reply = parse(data, control.config.model, receipt=True)
        if token and token in reply["text"]:
            raise ProviderError("filtered_reply")
        return reply
    except TimeoutError:
        raise ProviderError("timeout") from None
    except (OSError, http.client.HTTPException):
        raise ProviderError("unavailable") from None
    finally:
        conn.close()
