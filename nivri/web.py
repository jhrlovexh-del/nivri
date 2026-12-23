"""Loopback UI. Optional fixed application connectors, never user-supplied commands."""

import json
import os
import secrets
import sqlite3
import threading
import webbrowser
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, compatible, connections
from .clock_ranges import sheet
from .demo import seed
from .engine import MODEL_OPS, Runtime, runs
from .model_center import catalog
from .owner import OWNER_OPS, OwnerChanges
from .project_run import Jobs
from .provider import LocalModel
from .service import execute, state
from .store import database, digest
from .team import setup, tick
from .voice import Voice

DIST = Path(__file__).resolve().parents[1] / "ui" / "dist"


def instance_id(root, dist=DIST):
    """Distinguish local installations. This is not an authentication token."""
    page = Path(dist) / "index.html"
    return digest(
        [
            str(Path(root).resolve()),
            str(page.resolve()),
            page.read_text(encoding="utf-8") if page.is_file() else None,
        ]
    )


def app_for(root, port=7316, dist=DIST, runtime=None):
    runtime = runtime if runtime is not None else Runtime(LocalModel.configured())
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    instance = instance_id(root, dist)
    folder = os.getenv("NIVRI_PUBLIC_POOL")
    release_view = (Path(root) / "work" / ".release-workspace").is_file()
    jobs = (
        Jobs(root, Path(root) / "work" if release_view else folder) if release_view or folder else None
    )
    nonce = secrets.token_urlsafe(32)
    allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
    lock = threading.Lock()
    owner = OwnerChanges(runtime.config)
    discovering = threading.Lock()
    providers = connections.available()
    voice = Voice(os.getenv("NIVRI_ASR_DIR") if not release_view else None)

    @app.get("/api/health")
    def health():
        return dict(
            app="nivri", ready=(dist / "index.html").is_file(), instance=instance, version=__version__
        )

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
            if isinstance(cmd, dict) and str(cmd.get("op")).startswith("voice_"):
                if space != "personal":
                    raise ValueError("仅个人区使用本机转写")
                return {"result": voice.action(cmd)}
            if isinstance(cmd, dict) and cmd.get("op") == "clock_sheet":
                if set(cmd) != {"op", "text"}:
                    raise ValueError("时段核算只接受时段文本。")
                return {"result": sheet(cmd["text"])}
            if isinstance(cmd, dict) and cmd.get("op") == "model_discover":
                if space != "personal":
                    raise ValueError("仅能在个人区连接应用")
                if not discovering.acquire(blocking=False):
                    raise ValueError("正在读取模型目录")
                try:
                    options = connections.discover(cmd)
                    with lock:
                        return {"result": owner.directory.offer(options)}
                finally:
                    discovering.release()
            path = Path(root) / (space + ".sqlite3")
            if isinstance(cmd, dict) and str(cmd.get("op")).startswith("work_"):
                if space != "personal" or not jobs:
                    raise ValueError("未启用项目目录")
                if release_view and cmd["op"] not in ("work_file", "work_list"):
                    raise ValueError("发行核对工作区只允许查看研究记录和获取已验证文件")
                return {"result": jobs.action(cmd)}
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
                active = catalog(s, runtime.config)
                data.update(
                    voice_enabled=bool(voice.folder and space == "personal"),
                    providers=providers if space == "personal" else {},
                    app_models=[
                        dict(model_key=k, **m.info()) for k, m in connections.connected(s).items()
                    ]
                    if space == "personal"
                    else [],
                    paused_apps=[
                        dict(model_key=k, **m.info())
                        for k, m in connections.connected(s, paused=True).items()
                    ]
                    if space == "personal"
                    else [],
                    external_models=[
                        dict(model_key=k, **v.info()) for k, v in compatible.catalog().items()
                    ]
                    if space == "personal"
                    else [],
                    work_enabled=bool(jobs and space == "personal"),
                    release_view=release_view,
                    instance=instance,
                    version=__version__,
                    preview=bool(s.last("preview", "upgrade")),
                    runs=runs(s),
                    paused_models=[
                        dict(model_key=k, **v.info())
                        for k, v in catalog(s, runtime.config, paused=True).items()
                    ],
                    local_models=[
                        dict(model_key=k, registered=bool(s.last("local_target", k)), **v.info())
                        for k, v in active.items()
                    ],
                    local_model=runtime.config.info()
                    if runtime.config and digest(runtime.config.info()) in active
                    else None,
                )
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
        if isinstance(cmd, dict) and str(cmd.get("op")).startswith("voice_"):
            from starlette.concurrency import run_in_threadpool

            return await run_in_threadpool(visit, space, cmd)
        return visit(space, cmd)

    if dist.is_dir():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="ui")
    return app


def serve_local(root, port, open_browser, *, personal=False):
    import uvicorn

    if not (DIST / "index.html").is_file():
        raise ValueError("请先运行 npm --prefix ui ci 和 npm --prefix ui run build")
    if not 1024 <= port <= 65535:
        raise ValueError("端口范围 1024–65535")

    class LocalServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets)
            if self.started and open_browser:
                url = f"http://127.0.0.1:{port}/" + ("?space=personal" if personal else "")
                threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()

    config = uvicorn.Config(
        app_for(root, port), host="127.0.0.1", port=port, access_log=False, proxy_headers=False
    )
    LocalServer(config).run()
