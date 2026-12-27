"""Isolated, local two-model workspace. No account, download or third-party connector."""

import argparse
import hashlib
import os
import sys
import time
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def bind(s, cmd, *, directory=None):
    from nivri.owner import OwnerChanges

    gate = OwnerChanges()
    if directory is not None:
        gate.directory.offer(directory)
    permit = gate.action(s, "personal", dict(op="owner_preview", change=cmd))["permit"]
    return gate.action(s, "personal", dict(op="owner_confirm", change=cmd, permit=permit))


def _check_team(s, models):
    from nivri.store import digest, require

    team = s.last("team_lab", "local")
    require(team and team["models"] == digest(models), "已有工作区未匹配这组模型，请从原入口打开。")


def initialize(path, models, *, directory=None):
    """Preset only an empty lab. Never rebind, unpause or enroll an existing member."""
    from nivri.service import execute
    from nivri.store import database, digest, require
    from nivri.team import configure, setup

    with database(path) as s:
        if s.last("start", "team"):
            _check_team(s, models)
            return
        require(not s.conn.execute("select 1 from entries limit 1").fetchone(), "请使用独立的空工作区")
        setup(s)
        for name, lens in (("主笔", 3), ("策划", 5), ("审校", 4)):
            configure(s, dict(name=name, lens=lens), preset=True)
        p = execute(
            s,
            dict(
                op="project",
                key="local-team",
                version="v1",
                role=1,
                title="订阅团队" if directory else "我的团队",
                goal="给出一个公开目标，查看团队完成的文稿、依据和修改记录。"
                if directory
                else "给出一个目标，查看团队完成的文稿、依据和修改记录。",
            ),
        )
        for model in models:
            if directory:
                bind(s, dict(op="model_import", model_key="app-" + digest(model)), directory=directory)
            else:
                bind(s, dict(op="model_add", **model))
        for n in (1, 2, 3):
            m = s.last("member", str(n))
            bind(
                s,
                dict(
                    op="binding",
                    mode="model",
                    role=n,
                    expected=m["id"],
                    model_key=("app-" if directory else "") + digest(models[int(n == 3)]),
                    key="local-team",
                    project_id=p["id"],
                ),
            )
        s.put("team_lab", "local", models=digest(models))


def run_goal(
    path,
    goal,
    *,
    experiment=False,
    table=None,
    share=False,
    label=None,
    revise=None,
    reason=None,
    selection=False,
):
    from nivri.engine import Runtime
    from nivri.missions import Missions
    from nivri.store import database, require

    board = Missions(Runtime(None))
    with database(path) as s:
        p = s.last("project", "local-team")
        ref = dict(key=p["key"], expected=p["id"])
    try:
        preview = board.command(path, dict(op="mission_status", **ref))
        if revise is not None:
            previous = board.command(path, dict(op="mission_status", run=revise, **ref))["current"]
            require(previous["goal"] == goal.strip(), "目标与要订正的交付不符。")
            update = dict(**ref, run=revise, table=table, locator=label, reason=reason)
            scan = board.command(path, dict(op="mission_source_preview", **update))
            print("受影响的交付", scan["affected"], flush=True)
            for change in scan["changes"]:
                print(change["formula"], change["before"], "→", change["after"], flush=True)
            cmd = dict(op="mission_correct", **update, proof=scan["proof"])
        else:
            cmd = dict(
                op="mission_start",
                goal=goal,
                **ref,
                **({"delivery": "bpsk"} if experiment else {}),
                **(
                    {
                        "delivery": "selection",
                        "table": table or "",
                        "option_ref": None,
                        "strategy": "witnessed",
                    }
                    if selection
                    else {"delivery": "table", "table": table, "share": share}
                    if table is not None
                    else {}
                ),
                **({"citation": {"label": label}} if label else {}),
            )
        run = board.command(
            path, dict(cmd, stamp=preview["stamp"], limit=8 if selection else preview["limit"])
        )
        seen = 0
        while True:
            report = board.command(path, dict(op="mission_status", **run, **ref))["current"]
            for e in report["events"][seen:]:
                if e["kind"] == "request":
                    print(e["stage"], e["name"], e["model"], flush=True)
            seen = len(report["events"])
            if report["status"] != "running":
                print(
                    report["status"], report["calls"], report["reworks"], report["reason"], flush=True
                )
                if report["artifact"]:
                    print(report["artifact"]["text"], flush=True)
                if selection and report["artifact"]:
                    output = path.parent / f"selection-{report['id']}.md"
                    with output.open("x", encoding="utf8") as stream:
                        stream.write(report["artifact"]["text"])
                    print(output, flush=True)
                elif (experiment or table is not None) and report["artifact"]:
                    import base64

                    prefix = "experiment" if experiment else "table"
                    archive = path.parent / f"{prefix}-{report['id']}.zip"
                    with archive.open("xb") as stream:
                        stream.write(base64.b64decode(report["artifact"]["archive"], validate=True))
                    print(archive, flush=True)
                return report
            time.sleep(0.5)
    finally:
        board.close()


def run_exam(path):
    from nivri.engine import Runtime
    from nivri.missions import Missions
    from nivri.store import database, encode

    with database(path) as s:
        p = s.last("project", "local-team")
        ref = dict(key=p["key"], expected=p["id"])
    board = Missions(Runtime(None))
    try:
        preview = board.command(path, dict(op="mission_bench_preview", **ref))
        print(
            "本机独答",
            preview["calls"],
            "次上限，成员",
            *[v["model"] for v in preview["seats"]],
            flush=True,
        )
        ticket = board.command(
            path, dict(op="mission_bench_start", proof=preview["proof"], limit=preview["calls"], **ref)
        )
        while board.thread.is_alive():
            board.thread.join(0.5)
        result = board.command(path, dict(op="mission_bench_status", **ref, **ticket))["current"]
        print("本轮", result["id"], result["status"])
        if "items" in result:
            for member in result["members"]:
                print(
                    member["seat"]["name"],
                    member["hits"],
                    "/",
                    member["fields"],
                    "项，漏答",
                    member["absent"],
                )
            print(
                "一致才采纳",
                result["consensus"]["hits"],
                "项，未采纳",
                result["consensus"]["absent"],
                "项",
            )
            print("工具复算", result["tool"]["hits"], "项，实际请求", result["cost"]["requests"], "次")
            target = path.parent / f"members-{result['id']}.json"
            with target.open("x", encoding="utf-8") as output:
                output.write(encode(result) + "\n")
            print(target)
        return result
    finally:
        board.close()


def local_models(server, writer, reviewer, port, checks=None):
    from nivri.store import require

    def sha(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()

    keys = [sha(writer), sha(reviewer)]
    if checks is not None:
        require(
            [sha(server), *keys] == [s.lower() for s in checks],
            "本机程序或权重与登记版本不同，未启动。",
        )
    require(keys[0][:12] != keys[1][:12], "复核请使用不同权重")
    return [
        dict(model="gguf-" + key[:12], port=port - 2 + i, tokens=840, timeout=150)
        for i, key in enumerate(keys)
    ]


def main(argv=None):
    from nivri import delivery_sources
    from nivri.store import require
    from scripts import launcher_health
    from scripts.local_model import available, launch, stop

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--writer", type=Path, required=True)
    parser.add_argument("--reviewer", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18753)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument(
        "--verify-files",
        nargs=3,
        metavar=("SERVER_HASH", "WRITER_HASH", "REVIEWER_HASH"),
        help="在启动前核对本机程序、主笔和复核权重的 SHA-256。",
    )
    parser.add_argument(
        "--workspace",
        type=Path,
        help="为本机交互团队指定独立的存储目录。已有目录必须匹配这组本机模型。",
    )
    parser.add_argument("--deliveries", type=Path, help="只读登记的本机交付清单。不能据此重启旧任务。")
    parser.add_argument(
        "--selection",
        action="store_true",
        help="本机选型工作区。与 --run 合用时，第一行写目标，其后按需附 CSV。上限八次，不调用订阅。",
    )
    parser.add_argument(
        "--member-exam",
        action="store_true",
        help="独立考试工作区。加 --run 明确在本机启动六题双人盲测，至多 12 次。",
    )
    parser.add_argument(
        "--experiment",
        action="store_true",
        help="打开独立实验区，配合 --run 执行本机隔离 BPSK 实验并交付文件包",
    )
    parser.add_argument(
        "--run", action="store_true", help="从标准输入读取一个目标，使用独立命令行工作区"
    )
    parser.add_argument(
        "--table",
        action="store_true",
        help="本机指标项目。与 --run 合用时，首行填目标，其余行填含表头的 CSV。",
    )
    parser.add_argument(
        "--share-methods",
        action="store_true",
        help="仅本次表格项目，在本机工作区内允许共享和借用已复核的计算方法。",
    )
    parser.add_argument(
        "--source-label", help="仅本机表格。将本次 CSV 登记为项目证据，填写简短的出处。"
    )
    parser.add_argument("--revise", type=int, help="从相同目标和新 CSV 更正指定的已交付编号并复核。")
    parser.add_argument("--reason", help="更正的依据。与 --revise 和 --source-label 一起使用。")
    args = parser.parse_args(argv)
    require(
        not args.member_exam
        or not (
            args.table
            or args.experiment
            or args.revise
            or args.reason
            or args.source_label
            or args.share_methods
        ),
        "独立考试不接受原目标、数据或分享选项。",
    )
    require(not args.source_label or (args.table and args.run), "仅在本机表格任务登记数据来源。")
    if args.revise is not None or args.reason is not None:
        require(
            args.revise
            and args.revise > 0
            and args.source_label
            and args.reason
            and not args.share_methods,
            "请同时指定编号、出处和更正依据。修订版不沿用共享授权。",
        )
    require(
        sum(map(bool, (args.experiment, args.table, args.selection, args.member_exam))) <= 1,
        "仅选择一个项目类型。",
    )
    require(not args.share_methods or (args.table and args.run), "仅表格命令行任务可用方法借用选项。")
    require(not args.deliveries or not args.run, "交付清单仅供查看。")
    registered = delivery_sources.load(args.deliveries)
    data = None
    if args.run and not args.member_exam:
        text = sys.stdin.read(16001)
        require(len(text) <= 16000, "任务过长。")
        goal = text.strip()
        if args.selection:
            from nivri.selection_data import prepare

            goal, _, data = goal.partition("\n")
            if data.strip():
                prepare(goal.strip(), data)
        elif args.table:
            from nivri.table_plan import prepare

            goal, _, data = goal.partition("\n")
            prepare(goal.strip(), data)
        elif args.experiment:
            from nivri.bpsk import protocol

            protocol(goal)
    for k in list(os.environ):
        if k.startswith("NIVRI_"):
            del os.environ[k]
    folder = ROOT / "local" / ("team-cli" if args.run else "team-workspace")
    if args.workspace:
        require(
            not any((args.run, args.experiment, args.table, args.member_exam, args.selection)),
            "请在独立的交互团队中指定工作区。",
        )
        require(not str(args.workspace).startswith(("//", "\\\\")), "工作区仅支持本机目录。")
        folder = args.workspace.resolve()
        require(not str(folder).startswith(("//", "\\\\")), "工作区仅支持本机目录。")
    if args.experiment:
        folder = ROOT / "local" / "experiment-team"
    if args.table:
        folder = ROOT / "local" / "table-team"
    if args.member_exam:
        folder = ROOT / "local" / "member-exam"
    if args.selection:
        folder = ROOT / "local" / "selection-team"
    path = folder / "personal.sqlite3"
    running = False
    if not args.run:
        try:
            available(args.port)
        except OSError:
            # A bind failure never authorizes a new server, even if the listener disappears.
            require(
                launcher_health.ready(args.port, folder, registered=registered),
                launcher_health.MISMATCH,
            )
            running = True
    models = local_models(args.server, args.writer, args.reviewer, args.port, args.verify_files)
    if running:
        require(path.is_file(), "未找到已启动团队的工作区，未切换。")
    elif args.workspace:
        folder.mkdir(exist_ok=True, parents=True)
    if running or (args.workspace and path.exists()):
        from nivri.portable import snapshot

        with snapshot(path) as old:
            require(
                old.last("start", "team") and old.last("team_lab", "local"),
                "已有资料不属于此独立团队。",
            )
            _check_team(old, models)
    if running:
        if not args.headless:
            launcher_health.open_page(args.port)
        return
    with ExitStack() as stack:
        for weights, m in zip((args.writer, args.reviewer), models, strict=True):
            proc = launch(args.server, weights, m["port"], m["model"], 4, low_memory=True)
            stack.callback(stop, proc)
        initialize(path, models)
        if args.run and args.member_exam:
            if run_exam(path)["status"] != "complete":
                raise SystemExit(1)
        elif args.run:
            report = run_goal(
                path,
                goal,
                experiment=args.experiment,
                selection=args.selection,
                table=data,
                share=args.share_methods,
                label=args.source_label,
                revise=args.revise,
                reason=args.reason,
            )
            if report["status"] != "delivered":
                raise SystemExit(1)
        else:
            from nivri.web import serve_local

            try:
                serve_local(folder, args.port, not args.headless, personal=True, registered=registered)
            except KeyboardInterrupt:
                print("本机工作区已关闭。", flush=True)


if __name__ == "__main__":
    main()
