"""Read-only MCP tools over an explicitly launched child process. No listener."""

import json
import sys

from . import __version__, plugins
from .store import encode

VERSION = "2025-11-25"
LIMIT = 2_000_000


def _object(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("duplicate keys")
    return data


class Session:
    def __init__(self):
        self.stage = "new"

    def handle(self, raw):
        key = None

        def error(code, message):
            return dict(jsonrpc="2.0", id=key, error=dict(code=code, message=message))

        try:
            data = json.loads(raw.decode("utf8"), object_pairs_hook=_object)
            encode(data).encode()
        except (ValueError, RecursionError, OverflowError):
            return error(-32700, "Invalid JSON")
        if (
            not isinstance(data, dict)
            or data.get("jsonrpc") != "2.0"
            or type(data.get("method")) is not str
        ):
            return error(-32600, "Invalid request")
        method = data["method"]
        args = data.get("params", {})
        if "id" not in data:
            if method == "notifications/initialized" and self.stage == "handshake":
                self.stage = "ready"
            return None
        if type(data["id"]) not in (int, str):
            return error(-32600, "Invalid request ID")
        key = data["id"]
        if type(args) is not dict:
            return error(-32602, "Expected an object")
        if method == "initialize" and self.stage == "new":
            if not isinstance(args.get("protocolVersion"), str):
                return error(-32602, "Missing protocol version")
            self.stage = "handshake"
            result = dict(
                protocolVersion=VERSION,
                capabilities=dict(tools=dict(listChanged=False)),
                serverInfo=dict(name="nivri-local", version=__version__),
            )
        elif method == "ping":
            result = {}
        elif self.stage != "ready":
            return error(-32600, "Initialize before calling tools")
        elif method == "tools/list":
            result = dict(tools=plugins.catalog())
        elif method == "tools/call":
            name = args.get("name")
            if type(name) is not str or name not in plugins.TOOLS:
                return error(-32602, "Unknown tool")
            try:
                answer = plugins.call(name, args.get("arguments"))
                text = encode(answer)
                if len(text.encode()) > LIMIT:
                    raise ValueError("Limit")
                result = dict(
                    content=[dict(type="text", text=text)], structuredContent=answer, isError=False
                )
            except (ValueError, RecursionError):
                result = dict(
                    content=[dict(type="text", text="核对未完成，请检查输入范围和格式。")], isError=True
                )
        else:
            return error(-32601, "Method not found")
        return dict(jsonrpc="2.0", id=key, result=result)


def serve():
    session = Session()
    while raw := sys.stdin.buffer.readline(LIMIT + 1):
        if len(raw) > LIMIT:
            while raw and not raw.endswith(b"\n"):
                raw = sys.stdin.buffer.readline(LIMIT + 1)
            reply = dict(jsonrpc="2.0", id=None, error=dict(code=-32600, message="Request too large"))
        else:
            reply = session.handle(raw)
        if reply is not None:
            sys.stdout.buffer.write(encode(reply).encode() + b"\n")
            sys.stdout.buffer.flush()
