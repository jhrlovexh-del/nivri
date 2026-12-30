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

from . import __version__, compatible, connections, delivery_library
from .clock_ranges import sheet
from .demo import seed
from .engine import MODEL_OPS, Runtime, runs
from .missions import OPS as MISSION_OPS
from .missions import Missions
from .model_center import catalog
from .owner import COMPARISON_CHANGES, OWNER_OPS, OwnerChanges
from .project_run import Jobs
from .provider import LocalModel
from .service import execute, state
from .store import database, digest
from .team import setup, tick
from .voice import Voice

DIST = Path(__file__).resolve().parents[1] / "ui" / "dist"


def instance_id(root, dist=DIST, *, registered=()):
    """Distinguish local installations. This is not an authentication token."""
    from dataclasses import asdict

    page = Path(dist) / "index.html"
    identity = [
        str(Path(root).resolve()),
        str(page.resolve()),
        page.read_text(encoding="utf-8") if page.is_file() else None,
    ]
    if registered:
        identity.append(digest([asdict(entry) for entry in registered]))
    return digest(identity)


def app_for(root, port=7316, dist=DIST, runtime=None, *, registered=()):
    runtime = runtime if runtime is not None else Runtime(LocalModel.configured())
    from contextlib import asynccontextmanager

    from .release_watch import Watches

    watches = Watches()
    missions = Missions(runtime, directory=connections.Directory(), registered=registered)

    @asynccontextmanager
    async def lifetime(app):
        try:
            yield
        finally:
            missions.close()
            watches.close()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifetime)
    instance = instance_id(root, dist, registered=registered)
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
    reviewing = threading.Lock()
    researching = threading.Lock()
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
            if isinstance(cmd, dict) and cmd.get("op") in COMPARISON_CHANGES:
                raise ValueError("请在配对核对中预览登记内容，再由本人确认。")
            if isinstance(cmd, dict) and cmd.get("op") == "owner_next_comparison":
                from .portable import snapshot

                if space != "personal" or release_view:
                    raise ValueError("配对立项仅限个人工作区。")
                with snapshot(Path(root) / "personal.sqlite3") as s:
                    return {"result": owner.action(s, space, cmd)}
            if isinstance(cmd, dict) and cmd.get("op") == "owner_cancel":
                # Cancelling only releases a pending preview. No workspace snapshot.
                with lock:
                    return {"result": owner.cancel(space, cmd)}
            if (
                isinstance(cmd, dict)
                and cmd.get("op") in ("owner_preview", "owner_confirm")
                and isinstance(cmd.get("change"), dict)
                and cmd["change"].get("op") in COMPARISON_CHANGES
            ):
                if space != "personal" or release_view:
                    raise ValueError("配对登记仅限个人工作区。")
                with lock, database(Path(root) / "personal.sqlite3") as s:
                    return {"result": owner.action(s, space, cmd)}
            if (
                isinstance(cmd, dict)
                and cmd.get("op") == "outcome_review"
                and (space != "personal" or release_view)
            ):
                raise ValueError("配对核对仅限个人工作区。")
            if isinstance(cmd, dict) and cmd.get("op") in delivery_library.OPS:
                if space != "personal" or release_view:
                    raise ValueError("交付记录仅限个人工作区。")
                with reviewing:
                    active = missions.active
                    return {
                        "result": delivery_library.action(
                            root, cmd, registered=registered, active=getattr(active, "number", None)
                        )
                    }
            if isinstance(cmd, dict) and str(cmd.get("op")).startswith("voice_"):
                if space != "personal":
                    raise ValueError("仅个人区使用本机转写")
                return {"result": voice.action(cmd)}
            if isinstance(cmd, dict) and cmd.get("op") == "clock_sheet":
                if set(cmd) != {"op", "text"}:
                    raise ValueError("时段核算只接受时段文本。")
                return {"result": sheet(cmd["text"])}
            if isinstance(cmd, dict) and cmd.get("op") == "subscription_status":
                from . import subscriptions

                if space != "personal" or release_view:
                    raise ValueError("只在个人工作区核对订阅")
                if not discovering.acquire(blocking=False):
                    raise ValueError("正在核对订阅")
                try:
                    return {"result": subscriptions.inspect(cmd)}
                finally:
                    discovering.release()
            if (
                release_view
                and isinstance(cmd, dict)
                and ("subscription_ack" in cmd or cmd.get("op") == "model_discover")
            ):
                raise ValueError("只读工作区不能连接订阅")
            if isinstance(cmd, dict) and cmd.get("op") == "mission_catalog":
                if space != "personal" or release_view or set(cmd) != {"op"}:
                    raise ValueError("仅在个人开发工作区读取本次 ChatGPT 目录。")
                if not discovering.acquire(blocking=False):
                    raise ValueError("正在读取模型目录")
                try:
                    options = connections.discover(dict(op="model_discover", provider="codex"))
                    with missions.lock, database(Path(root) / "personal.sqlite3") as s:
                        paused = connections.connected(s, paused=True)
                        visible = {
                            k: m
                            for k, m in options.items()
                            if k not in paused
                            and isinstance(m, connections.AppModel)
                            and m.provider == "codex"
                            and m.model.startswith("gpt-")
                        }
                        missions.grant = None
                        missions.directory = connections.Directory()
                        missions.directory.offer(visible)
                        return {
                            "result": [dict(model_key=k, model=m.model) for k, m in visible.items()]
                        }
                finally:
                    discovering.release()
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
            if isinstance(cmd, dict) and cmd.get("op") in MISSION_OPS:
                if space != "personal" or release_view:
                    raise ValueError("自主任务仅限个人开发工作区")
                return {"result": missions.command(path, cmd)}
            if isinstance(cmd, dict) and str(cmd.get("op")).startswith("work_"):
                if space != "personal" or not jobs:
                    raise ValueError("未启用项目目录")
                if release_view and cmd["op"] not in ("work_file", "work_list"):
                    raise ValueError("发行核对工作区只允许查看研究记录和获取已验证文件")
                return {"result": jobs.action(cmd)}
            research = isinstance(cmd, dict) and cmd.get("op") in ("forge_launch", "forge_promote")
            watching = isinstance(cmd, dict) and cmd.get("op") in ("watch_start", "watch_stop")
            if watching:
                if space != "personal" or release_view:
                    raise ValueError("仅个人工作区可发起巡查")
                out = watches.command(path, cmd)
            if research:
                from .research_flow import launch, promote

                if space != "personal" or release_view:
                    raise ValueError("请在个人开发工作区运行")
                if not researching.acquire(blocking=False):
                    raise ValueError("本机已有研发任务运行中")
                try:
                    out = promote(path, cmd) if cmd["op"] == "forge_promote" else launch(path, cmd)
                except (OSError, RuntimeError) as exc:
                    raise ValueError("公开源或隔离环境不可用，未提交复核") from exc
                finally:
                    researching.release()
            model_action = isinstance(cmd, dict) and cmd.get("op") in MODEL_OPS
            if model_action:
                out = runtime.action(path, space, cmd)
            with lock, database(path) as s:
                if space == "demo":
                    seed(s)
                else:
                    setup(s)
                if cmd is not None and not model_action and not research and not watching:
                    if not isinstance(cmd, dict):
                        raise ValueError("请输入 JSON 对象")
                    if cmd.get("op") == "forge_diff":
                        from .research_flow import files

                        p = s.last("project", cmd["key"])
                        if (
                            space != "personal"
                            or not p
                            or p["id"] != cmd["expected"]
                            or not p.get("research")
                        ):
                            raise ValueError("候选已变化")
                        return {"result": files(s, p["research"])}
                    if cmd.get("op") in ("review", "advance"):
                        from .comparison_review import guard

                        guard(s, cmd, personal=space == "personal" and not release_view)
                    out = owner.action(s, space, cmd) if cmd.get("op") in OWNER_OPS else execute(s, cmd)
                elif cmd is None:
                    tick(s)
                    out = None
                data = state(s)
                if space == "personal" and not release_view:
                    active_watches = watches.keys()
                    pending = {
                        r["project"]: r["key"]
                        for r in s.get("forge_result")
                        if r["status"] == "reviewed"
                    }
                    for p in data["projects"]:
                        p["watching"] = p["key"] in active_watches
                        if p["id"] in pending:
                            p["research_pending"] = pending[p["id"]]
                else:
                    # POST state returns the dashboard in both result and state.
                    views = [data, out] if cmd and cmd.get("op") == "state" else [data]
                    for view in views:
                        for p in view["projects"]:
                            if "comparison_review" in p:
                                p["comparison_review"] = {"blocked": "配对复核与签收仅限个人工作区。"}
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
        if isinstance(cmd, dict) and (
            cmd.get("op")
            in (
                "forge_launch",
                "forge_promote",
                "model_discover",
                "mission_catalog",
                "subscription_status",
                *MISSION_OPS,
                *delivery_library.OPS,
            )
            or str(cmd.get("op")).startswith("voice_")
        ):
            from starlette.concurrency import run_in_threadpool

            return await run_in_threadpool(visit, space, cmd)
        return visit(space, cmd)

    if dist.is_dir():
        app.mount("/", StaticFiles(directory=str(dist), html=True), name="ui")
    return app


def serve_local(root, port, open_browser, *, personal=False, registered=()):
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
        app_for(root, port, registered=registered),
        host="127.0.0.1",
        port=port,
        access_log=False,
        proxy_headers=False,
    )
    LocalServer(config).run()
