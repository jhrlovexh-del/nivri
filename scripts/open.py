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


def main():
    from nivri.cli import home
    from nivri.web import serve_local
    from scripts.launcher_health import open_page

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--personal", action="store_true")
    parser.add_argument("--port", type=int, default=7316)
    args = parser.parse_args()
    if ready(args.port, verify_page=True):
        open_page(args.port, personal=args.personal)
        return

    serve_local(home(), args.port, True, personal=args.personal)


if __name__ == "__main__":
    main()
