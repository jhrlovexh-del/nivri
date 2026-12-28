"""Separate loopback preview. Start empty or explicitly stage an exported backup."""

import argparse
import os
import sys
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
    from scripts import launcher_health

    folder = ROOT / "local" / ("research-migration" if args.backup else "research-preview")
    port = 18744 if args.backup else 18743
    try:
        running = launcher_health.ready(port, folder)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
    if args.backup:
        if folder.exists():
            rollback = folder / "rollback.jsonl"
            if not rollback.is_file() or rollback.read_bytes() != args.backup.read_bytes():
                raise SystemExit("已有其他迁移副本，不覆盖。")
        elif running:
            raise SystemExit("未核对迁移副本，未切换。")
        else:
            staging.stage(args.backup, folder)
    if running:
        if not args.headless:
            launcher_health.open_page(port)
        return
    web.serve_local(folder, port, not args.headless, personal=True)


if __name__ == "__main__":
    main()
