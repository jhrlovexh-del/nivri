"""Start the local app or reopen the browser when this installation is running."""

import argparse
import http.client
import json
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def ready(port):
    from nivri import __version__
    from nivri.cli import home
    from nivri.web import instance_id

    # Windows loopback may take two seconds to report that nothing is listening.
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
    try:
        conn.request("GET", "/api/health")
        response = conn.getresponse()
        if response.status == 200 and json.loads(response.read(512)) == dict(
            app="nivri", ready=True, version=__version__, instance=instance_id(home())
        ):
            return True
        raise RuntimeError("端口已被其他版本、工作区或应用占用，请用 --port 选择独立端口")
    except ConnectionRefusedError:
        return False
    except TimeoutError as exc:
        raise RuntimeError("端口检查超时，请核对已有工作区或选择其他端口") from exc
    finally:
        conn.close()


def main():
    from nivri.cli import home
    from nivri.web import serve_local

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--personal", action="store_true")
    parser.add_argument("--port", type=int, default=7316)
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/" + ("?space=personal" if args.personal else "")
    if ready(args.port):
        webbrowser.open(url)
        return

    serve_local(home(), args.port, True, personal=args.personal)


if __name__ == "__main__":
    main()
