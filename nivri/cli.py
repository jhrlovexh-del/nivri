"""Command-line entry points. All writes run in one transaction per command."""

import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from . import __version__
from .demo import NAMES, seed
from .service import execute, state
from .store import database, encode, export_file, require, restore_file
from .team import setup, tick


def home():
    return (
        Path(os.environ.get("NIVRI_HOME", Path(__file__).resolve().parents[1] / "local"))
        .expanduser()
        .resolve()
    )


def run(argv=None):
    p = argparse.ArgumentParser(prog="nivri")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    forge = sub.add_parser("forge", help="检查指定公开 Python 包，在本机隔离生成与复核工具")
    forge.add_argument("project")
    forge.add_argument("--expected", type=int, required=True)
    target = forge.add_mutually_exclusive_group(required=True)
    target.add_argument(
        "--probe", metavar="RUN", help="在无网容器内运行本项目已封存的公开单文件模块并对照修改行"
    )
    target.add_argument("--public", metavar="PYPI_NAME")
    target.add_argument("--recheck", action="store_true", help="离线回放工具升级历史，不计新任务")
    forge.add_argument("--release", help="指定公开发布版本，默认使用最新版本")
    forge.add_argument("--library", action="store_true", help="允许同一主责的项目复用并更新方法")
    plugin = sub.add_parser("plugin", help="列出插件、处理选定记录或启动本机标准输入输出工具服务")
    plugin.add_argument("operation", nargs="?", default="list")
    linking = sub.add_parser("link-evidence", help="从标准输入学习或独立复核两组证据的对应关系")
    linking.add_argument("--explain", action="store_true", help="用行号和列名说明多项凭据的核对结果")
    trial = sub.add_parser("recovery-trial", help="固定或重放隔离恢复对照")
    trial.add_argument("--seed", type=int, required=True)
    trial.add_argument("--expect", help="已固定方案的指纹")
    stage = sub.add_parser("stage", help="从备份建立隔离试用副本，保留回退文件")
    stage.add_argument("source")
    stage.add_argument("target")
    stage.add_argument("--expect", help="先核对原机导出时的交付核对值，再建立新目录")
    audit = sub.add_parser("check-backup", help="在内存中核对私人备份的成果与权限，不切换安装")
    audit.add_argument("source")
    audit.add_argument("--expect", required=True, help="原机导出时的交付核对值")
    research = sub.add_parser("research", help="追踪官方发行，生成隔离验证的兼容候选")
    research.add_argument("folder", type=Path)
    research.add_argument("--assets", required=True, type=Path)
    research.add_argument("--exclude", type=Path, action="append", default=[])
    research.add_argument("--snapshot", help="指定当前目录下已封存的 watch 文件名，禁止联网")
    research.add_argument("--limit", type=int, default=25)
    research.add_argument("--budget", type=int, default=2)
    research.add_argument("--workers", type=int, default=1)
    research.add_argument("--rounds", type=int, default=1, help="前台巡查轮数，默认只查一次")
    research.add_argument("--hours", type=int, default=24, help="两轮间隔小时数")
    verify = sub.add_parser("research-audit", help="只核对现有原件和回执，无网络和测试执行")
    verify.add_argument("folder", type=Path)
    assets = sub.add_parser("research-tools", help="下载已锁定的公开测试依赖，不安装")
    assets.add_argument("folder", type=Path)
    feed = sub.add_parser("frontier", help="比对手选的 GitHub Atom 和 PyPI RSS 本地快照")
    for name in ("project", "repo", "package", "current"):
        feed.add_argument(name)
    feed.add_argument("--expected", type=int, required=True)
    feed.add_argument("--atom", type=Path)
    feed.add_argument("--rss", type=Path)
    feed.add_argument(
        "--public", action="store_true", help="授权本次前台匿名读取指定 GitHub 与 PyPI 公开索引"
    )
    feed.add_argument("--rounds", type=int, default=1)
    feed.add_argument("--hours", type=int, default=24)
    cancel = sub.add_parser("frontier-stop", help="撤销本项目正在进行的公开巡查")
    cancel.add_argument("project")
    feed.add_argument("--keep", action="store_true", help="为项目负责人保留一次本地提醒")
    sub.add_parser("demo")
    sub.add_parser("status")
    work = sub.add_parser("next", help="从当前项目的实际派工中选择下一步，不调用助手")
    work.add_argument("project", help="项目编号")
    work.add_argument("--job", type=int, help="只查看指定派工及其复核")
    sub.add_parser("tick")
    sub.add_parser("doctor")
    init = sub.add_parser("init")
    init.add_argument("--names", nargs="*", default=NAMES)
    init.add_argument("--goal", default="")
    sub.add_parser("run").add_argument("file", nargs="?")
    actor = sub.add_parser("agent")
    actor.add_argument("role", type=int)
    actor.add_argument("file", nargs="?")
    context = sub.add_parser("context")
    context.add_argument("role", type=int)
    context.add_argument("--project")
    template = sub.add_parser("public-template", help="生成不带私人内容或权限的通用模板")
    template.add_argument("role", type=int)
    template.add_argument("file")
    export = sub.add_parser("export")
    export.add_argument("file")
    export.add_argument("--deliveries", action="store_true", help="同时离线验证成果并给出另存的核对值")
    sub.add_parser("restore").add_argument("file")
    serve = sub.add_parser("start")
    serve.add_argument("--port", type=int, default=7316)
    serve.add_argument("--open", action="store_true")
    compare = sub.add_parser(
        "compare-releases", help="离线比较两个本地 Git 提交的项目声明，生成新工作区"
    )
    compare.add_argument("repository", type=Path)
    compare.add_argument("older")
    compare.add_argument("newer")
    compare.add_argument("target", type=Path)
    check = sub.add_parser("check-releases", help="复查已交付的版本简报与原始提交")
    check.add_argument("repository", type=Path)
    check.add_argument("target", type=Path)
    check.add_argument("--expect", required=True, help="另存的交接核对值")
    check.add_argument("--open", action="store_true", help="核对成功后打开该本机工作区")
    check.add_argument("--port", type=int, default=7316)
    audit_close = sub.add_parser("audit-closure", help="只读核对末次复核与交付，禁止重发")
    audit_close.add_argument("database", type=Path)
    audit_close.add_argument("runs", type=int, nargs="+")
    audit_close.add_argument("--downloads", type=Path, nargs="+", help="按编号顺序提供各份落盘原件")
    audit_close.add_argument("--save", type=Path, help="另存一份重建文件，仅支持单份有效交付，禁止覆盖")
    pairs = sub.add_parser("audit-selection", help="只读核对项目内全部双人选型记录，包含未完成任务")
    pairs.add_argument("database", type=Path)
    pairs.add_argument("project")
    pairs.add_argument("--download", type=Path, help="将下载的本轮对照与原始回件核对")
    args = p.parse_args(argv)
    if args.cmd == "audit-selection":
        from .pairing_audit import project

        return project(args.database, args.project, args.download)
    if args.cmd == "audit-closure":
        from .terminal_audit import audit

        return audit(args.database, args.runs, args.downloads, save=args.save)
    if args.cmd in ("compare-releases", "check-releases"):
        from . import release_handover

        if args.cmd == "compare-releases":
            return release_handover.build(args.repository, args.older, args.newer, args.target)
        result = release_handover.verify(args.repository, args.target, args.expect)
        if args.open:
            from .web import serve_local

            serve_local(args.target.resolve(), args.port, True, personal=True)
        return result
    if args.cmd == "research-tools":
        from .release_checks import provision

        return provision(args.folder)
    if args.cmd == "research-audit":
        from .release_cycle import audit

        return audit(args.folder)
    if args.cmd == "research":
        from .release_cycle import monitor

        return monitor(
            args.folder,
            args.assets,
            args.exclude,
            limit=args.limit,
            budget=args.budget,
            workers=args.workers,
            snapshot=args.snapshot,
            rounds=args.rounds,
            interval=args.hours,
        )
    if args.cmd == "plugin":
        from . import plugins
        from .plugin_stdio import LIMIT, _object, serve

        if args.operation == "list":
            return plugins.catalog()
        if args.operation == "serve":
            return serve()
        content = sys.stdin.buffer.read(LIMIT + 1)
        require(len(content) <= LIMIT, "插件输入过大")
        try:
            values = json.loads(content.decode("utf8"), object_pairs_hook=_object)
            encode(values).encode()
        except (ValueError, RecursionError):
            raise ValueError("插件输入格式无效") from None
        return plugins.call(args.operation, values)
    if args.cmd == "link-evidence":
        from .link_review import command

        result = command(sys.stdin.buffer.read(4_000_001))
        if args.explain:
            from .witnesses import explain

            print(explain(result))
            return None
        return result
    if args.cmd == "recovery-trial":
        from . import recovery_trial

        if args.expect is None:
            return recovery_trial.prepare(args.seed)
        return recovery_trial.replay(args.seed, args.expect)
    if args.cmd == "stage":
        from .staging import stage

        return stage(args.source, args.target, expected=args.expect)
    if args.cmd == "check-backup":
        from .portable import inspect

        return inspect(args.source, args.expect)
    if args.cmd == "demo":
        with database() as s:
            seed(s)
            d = state(s)
            return {
                "synthetic": True,
                "members": len(d["members"]),
                "projects": len(d["projects"]),
                "sealed": d["meetings"][0]["submitted"],
                "pending": len(d["pending"]),
            }
    if args.cmd == "start":
        from .web import serve_local

        serve_local(home(), args.port, args.open)
        return
    if args.cmd == "doctor":
        return dict(
            version=__version__,
            python=sys.version.split()[0],
            sqlite=sqlite3.sqlite_version,
            ui=(Path(__file__).parent.parent / "ui/dist/index.html").is_file(),
            initialized=(home() / "personal.sqlite3").is_file(),
        )
    path = home() / "personal.sqlite3"
    if args.cmd == "export" and args.deliveries:
        from .portable import export_checked

        return export_checked(path, args.file)
    if args.cmd == "forge":
        if args.probe:
            from . import forge_probe

            return forge_probe.run(path, args)
        from . import forge

        return forge.run(path, args)
    if args.cmd == "frontier" and args.public:
        from .frontier import watch

        return watch(path, args)
    with database(path) as s:
        if args.cmd == "restore":
            return restore_file(s, args.file)
        if args.cmd == "export":
            return export_file(s, args.file)
        if args.cmd == "init":
            require(not s.last("start", "team"), "已初始化，未覆盖")
            setup(s, args.names, args.goal)
            return dict(initialized=True, members=len(args.names))
        require(s.last("start", "team"), "请先运行 init")
        if args.cmd == "public-template":
            from .profiles import public_template

            data = public_template(s, args.role)
            with Path(args.file).open("x", encoding="utf-8", newline="\n") as f:
                f.write(encode(data) + "\n")
            return dict(version=data["version"], lens=data["lens"], private=False)
        if args.cmd == "frontier-stop":
            require(s.last("project", args.project), "项目不存在")
            return s.put("frontier_stop", args.project)
        if args.cmd == "frontier":
            require(
                args.atom and args.rss and args.rounds == 1 and args.hours == 24,
                "请选择两份本地快照，或明确授权 --public",
            )
            from .frontier import inspect

            return inspect(s, args)
        if args.cmd == "status":
            return state(s)
        if args.cmd == "next":
            project = s.last("project", args.project)
            require(project, "项目不存在")
            request = dict(op="next_step", key=project["key"], expected=project["id"])
            if args.job is not None:
                request["job"] = args.job
            return execute(s, request)
        if args.cmd == "tick":
            return tick(s)
        if args.cmd == "context":
            return execute(s, dict(op="context", role=args.role, project=args.project))
        content = Path(args.file).read_bytes() if args.file else sys.stdin.buffer.read(65536)
        d = json.loads(content.decode("utf-8-sig"))
        if args.cmd == "agent":
            from .connect import agent

            return agent(s, args.role, d)
        return execute(s, d)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        result = run()
        if result is not None:
            print(encode(result))
    except (ValueError, TypeError, KeyError, AttributeError, OSError, sqlite3.Error) as e:
        sys.exit(
            "Nivri: "
            + (
                str(e)
                if isinstance(e, ValueError)
                else type(e).__name__ + "，请核对输入字段、路径和数据权限"
            )
        )
