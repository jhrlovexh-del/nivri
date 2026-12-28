"""Start the local app or reopen the browser when this installation is running."""

import argparse
import http.client
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def ready(port, *, verify_page=False):
    from nivri.cli import home
    from scripts import launcher_health

    return launcher_health.ready(
        port, home(), verify_page=verify_page, connection=http.client.HTTPConnection
    )


def main(argv=None):
    from nivri.cli import home
    from nivri.web import serve_local
    from scripts.launcher_health import open_page

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--personal", action="store_true")
    parser.add_argument("--port", type=int, default=7316)
    parser.add_argument(
        "--workbench", action="store_true", help="Open this installation's registered desktop team."
    )
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args(argv)
    if args.workbench:
        from scripts import desktop, team_lab

        if args.personal or args.port != 7316:
            parser.error("工作台使用已登记的个人空间和端口。")
        config = desktop.options(ROOT, headless=args.headless)
        if config is not None:
            print("Nivri · 已登记的个人工作台，仅启动本机模型。不会自动使用订阅。", flush=True)
            return team_lab.main(config)
    if ready(args.port, verify_page=True):
        if not args.headless:
            open_page(args.port, personal=args.personal)
        return

    serve_local(home(), args.port, not args.headless, personal=args.personal)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as exc:
        raise SystemExit(
            str(exc) if not isinstance(exc, OSError) else "本机工作台无法启动，请检查文件与端口。"
        ) from exc
