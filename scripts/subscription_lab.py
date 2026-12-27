"""Open a separate personal workspace. Metadata on setup, never an automatic prompt."""

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def prepare(folder):
    from nivri.connections import discover
    from nivri.store import database, require
    from scripts.team_lab import initialize

    path = folder / "personal.sqlite3"
    if path.exists():
        with database(path) as s:
            if s.last("team_lab", "local"):
                require(s.last("project", "local-team"), "请核对试用工作区")
                return
            require(not s.conn.execute("select 1 from entries limit 1").fetchone(), "请使用独立空目录")
    directory = discover(dict(op="model_discover", provider="codex"))
    models = [m.info() for m in directory.values() if m.model.startswith("gpt-")]
    require(len(models) >= 2, "订阅团队需要两个不同的 GPT 模型，请核对 Codex 登录和模型目录。")
    initialize(path, models[:2], directory=directory)


def add_manual(folder, source):
    """Import one catalog choice without rebinding anyone or resuming a paused target."""
    from nivri.connections import discover
    from nivri.store import database, require
    from scripts.team_lab import bind

    prefix = {"antigravity": "gemini-", "grok": "grok-", "claude": "claude-manual"}.get(source)
    require(prefix, "请选择 Gemini、Claude 或 Grok")
    options = discover(dict(op="model_discover", provider=source))
    choice = next((item for item in options.values() if item.model.startswith(prefix)), None)
    require(choice, "未发现合适的模型")
    with database(folder / "personal.sqlite3") as s:
        require(s.last("team_lab", "local"), "请先创建试用区")
        if not s.last("app_target", choice.key):
            bind(s, dict(op="model_import", model_key=choice.key), directory=options)
    return choice.model


def main():
    from nivri.web import serve_local
    from scripts.local_model import available

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18754)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument(
        "--add-manual", action="append", choices=("antigravity", "grok", "claude"), default=[]
    )
    args = parser.parse_args()
    for name in list(os.environ):
        if name.startswith("NIVRI_"):
            del os.environ[name]
    available(args.port)
    folder = ROOT / "local" / "subscription-team"
    try:
        prepare(folder)
        for source in args.add_manual:
            add_manual(folder, source)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    serve_local(folder, args.port, not args.headless, personal=True)


if __name__ == "__main__":
    main()
