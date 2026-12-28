"""Isolated local selection workspace. No model process, account or network client is required."""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
KEY = "local-calculation"


def initialize(path):
    from nivri.service import execute
    from nivri.store import database, require
    from nivri.team import setup

    with database(path) as s:
        if not s.last("start", "team"):
            require(
                not s.conn.execute("select 1 from entries limit 1").fetchone(), "请使用空白工作区。"
            )
            setup(s, ["记录"])
            execute(
                s,
                dict(
                    op="project",
                    key=KEY,
                    version="v1",
                    role=1,
                    title="本机选型",
                    goal="按原始条件核对方案，保留复测和本人判断。",
                ),
            )
            s.put("selection_workspace", KEY, created=True)
        project = s.last("project", KEY)
        require(project and s.last("selection_workspace", KEY), "非独立核算工作区，未写入。")
        return dict(key=KEY, expected=project["id"])


def calculate(path, ref, goal, raw):
    from nivri.engine import Runtime
    from nivri.missions import Missions
    from nivri.store import require

    board = Missions(Runtime(None))
    try:
        args = dict(op="mission_status", **ref)
        stamp = board.command(path, args)["stamp"]
        ticket = board.command(
            path,
            dict(
                op="mission_start",
                **ref,
                stamp=stamp,
                goal=goal.strip(),
                table=raw,
                delivery="selection",
                option_ref=None,
                strategy="calculation",
                limit=0,
            ),
        )
        report = board.command(path, dict(args, run=ticket["run"]))["current"]
        require(report["status"] == "delivered" and not report["calls"], "未能确认本机核算。")
        return report
    finally:
        board.close()


def main():
    from nivri.store import require

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18873)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument(
        "--run", action="store_true", help="从标准输入接收一行选型目标，后续行可附方案 CSV。"
    )
    args = parser.parse_args()
    for k in list(os.environ):
        if k.startswith("NIVRI_"):
            del os.environ[k]
    folder = ROOT / "local" / "selection-offline"
    path = folder / "personal.sqlite3"
    if not args.run:
        from nivri.web import serve_local
        from scripts.local_model import available

        available(args.port)
        initialize(path)
        serve_local(folder, args.port, not args.headless, personal=True)
        return
    text = sys.stdin.read(4353)
    require(len(text) <= 4352, "资料过长。")
    goal, _, raw = text.lstrip("\ufeff").strip().partition("\n")
    report = calculate(path, initialize(path), goal, raw)
    output = folder / f"selection-{report['id']}.md"
    with output.open("x", encoding="utf8") as f:
        f.write(report["artifact"]["text"])
    print(output)


if __name__ == "__main__":
    main()
