"""Loopback UI. No remote access, arbitrary paths, command execution or provider credentials."""

import json
import secrets
import sqlite3
import threading
import webbrowser
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .demo import seed
from .engine import MODEL_OPS, Runtime, runs
from .owner import OWNER_OPS, OwnerChanges
from .provider import LocalModel
from .service import execute, state
from .store import database
from .team import setup, tick

DIST = Path(__file__).resolve().parents[1] / "ui" / "dist"


def app_for(root, port=7316, dist=DIST, runtime=None):
    runtime = runtime if runtime is not None else Runtime(LocalModel.configured())
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    nonce = secrets.token_urlsafe(32)
    allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
    lock = threading.Lock()
    owner = OwnerChanges(runtime.config)

    @app.get("/api/health")
    def health():
        return {"app": "nivri", "ready": (dist / "index.html").is_file()}

    @app.middleware("http")
    async def local(request: Request, call_next):
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        if host not in allowed or (origin and origin != "http://" + host):
            return PlainTextResponse("local only", 403)
        if request.method != "GET" and (
            origin != "http://" + host or request.headers.get("x-nivri") != nonce
        ):
            return PlainTextResponse("refresh local tab", 403)
        response = await call_next(request)
        response.headers.update(
            {
                "Content-Security-Policy": "default-src 'self'; object-src 'none'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Cross-Origin-Resource-Policy": "same-origin",
            }
        )
        return response

    def visit(space, cmd=None):
        if space not in ("personal", "demo"):
            return JSONResponse({"error": "无此工作区"}, 404)
        try:
            path = Path(root) / (space + ".sqlite3")
            model_action = isinstance(cmd, dict) and cmd.get("op") in MODEL_OPS
            if model_action:
                out = runtime.action(path, space, cmd)
            with lock, database(path) as s:
                if space == "demo":
                    seed(s)
                else:
                    setup(s)
                if cmd is not None and not model_action:
                    if not isinstance(cmd, dict):
                        raise ValueError("请输入 JSON 对象")
                    out = owner.action(s, space, cmd) if cmd.get("op") in OWNER_OPS else execute(s, cmd)
                elif cmd is None:
                    tick(s)
                    out = None
                data = state(s)
                data.update(runs=runs(s), local_model=runtime.config.info() if runtime.config else None)
                return {"space": space, "token": nonce, "state": data, "result": out}
        except (ValueError, KeyError, TypeError, AttributeError, sqlite3.Error) as e:
            msg = str(e) if isinstance(e, ValueError) else "请检查字段或本地数据库"
            if isinstance(e, KeyError):
                msg = "缺少或不支持字段 " + str(e)[:60]
            return JSONResponse({"error": msg[:200]}, 422)

    @app.get("/api/{space}")
    def read(space: str):
        return visit(space)

    @app.post("/api/{space}")
    async def write(space: str, request: Request):
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > 65536:
                return JSONResponse({"error": "内容过长"}, 413)
        try:
            cmd = json.loads(data)
        except (ValueError, RecursionError):
            return JSONResponse({"error": "JSON 格式错误"}, 422)
        return visit(space, cmd)

    if dist.is_dir():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="ui")
    return app


def serve_local(root, port, open_browser):
    import uvicorn

    if not (DIST / "index.html").is_file():
        raise ValueError("请先运行 npm --prefix ui ci 和 npm --prefix ui run build")
    if not 1024 <= port <= 65535:
        raise ValueError("端口范围 1024–65535")
    if open_browser:
        threading.Timer(1.3, lambda: webbrowser.open(f"http://127.0.0.1:{port}/")).start()
    uvicorn.run(app_for(root, port), host="127.0.0.1", port=port, access_log=False, proxy_headers=False)
