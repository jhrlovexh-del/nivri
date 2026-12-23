"""Separate loopback preview. Start empty or explicitly stage an exported backup."""

import argparse
import http.client
import json
import os
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backup", type=Path)
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args()
    for name in list(os.environ):
        if name.startswith("NIVRI_"):
            del os.environ[name]
    from nivri import staging, web

    folder = ROOT / "local" / ("research-migration" if args.backup else "research-preview")
    port = 18744 if args.backup else 18743
    if args.backup:
        if not folder.exists():
            staging.stage(args.backup, folder)
        elif (
            not (folder / "rollback.jsonl").is_file()
            or (folder / "rollback.jsonl").read_bytes() != args.backup.read_bytes()
        ):
            raise SystemExit("已有其他迁移副本，不覆盖。")
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET", "/api/health")
        response = connection.getresponse()
        if response.status != 200 or json.loads(response.read(8192)).get("instance") != web.instance_id(
            folder
        ):
            raise SystemExit("端口已被其他服务占用，未切换。")
    except ConnectionRefusedError:
        web.serve_local(folder, port, not args.headless, personal=True)
    else:
        if not args.headless:
            webbrowser.open(f"http://127.0.0.1:{port}/?space=personal")
    finally:
        connection.close()


if __name__ == "__main__":
    main()
