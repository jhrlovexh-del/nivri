"""Pin explicitly selected Nivri deliveries for the local viewer. Never migrate an account."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri import delivery_sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--record",
        nargs=4,
        action="append",
        required=True,
        metavar=("DATABASE", "PROJECT", "NUMBER", "TITLE"),
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    rows = [
        delivery_sources.reference(db, key, int(number), title)
        for db, key, number, title in args.record
    ]
    delivery_sources.save(args.output, rows)
    print(f"已登记 {len(rows)} 条任务。请将本机文件位置保密。")


if __name__ == "__main__":
    main()
