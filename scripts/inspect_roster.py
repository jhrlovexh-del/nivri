"""Read-only inventory against an explicit roster. No calls to agents or delivery commands."""

import argparse
import json
import re
import subprocess
import sys
from collections import Counter

from nivri.store import require


def _json(command):
    require(command in (("orca", "status"), ("orca", "bot", "list"), ("grok", "usage")), "未知查询")
    proc = subprocess.run(
        [*command, "--json"], stdin=subprocess.DEVNULL, capture_output=True, timeout=40, check=True
    )
    data = json.loads(proc.stdout)
    if command[0] == "orca":
        require(data["ok"] is True, "Orca 未确认")
        return data["result"]
    return data


def _valid(value):
    return (
        type(value) is str and 0 < len(value) <= 120 and value == value.strip() and value.isprintable()
    )


def inspect(roster, *, usage=False, read=_json):
    require(type(roster) is list and 1 <= len(roster) <= 64, "核对范围不符")
    for item in roster:
        require(
            type(item) is dict
            and set(item) == {"id", "name", "agent"}
            and all(_valid(v) for v in item.values())
            and re.fullmatch("[a-zA-Z0-9_-]{1,100}", item["id"]),
            "需原收件人、名字与后端",
        )
    for key in ("id", "name"):
        require(len({item[key] for item in roster}) == len(roster), "清单有重复成员")
    status = read(("orca", "status"))
    running = status["app"]["running"] is True
    online = running and status["runtime"]["reachable"] is True
    bots = read(("orca", "bot", "list"))["bots"] if online else []
    require(type(bots) is list and len(bots) <= 4096, "目录不可用")
    names = Counter(b["name"] for b in bots)
    results = []
    for index, expected in enumerate(roster, 1):
        matches = [b for b in bots if b["id"] == expected["id"]]
        state = "match"
        if not online:
            state = "offline"
        elif len(matches) != 1 or names[expected["name"]] != 1:
            state = "unresolved"
        elif any(matches[0].get(k) != expected[k] for k in ("name", "agent")):
            state = "changed"
        elif matches[0].get("paused") is not False:
            state = "unavailable"
        results.append(dict(position=index, identity=state))
    risk = "unchecked"
    if usage and online and any(item["agent"] == "grok" for item in roster):
        risk = "unknown"
        try:
            account = read(("grok", "usage"))
            if account.get("payAsYouGo", {}).get("mode") == "unlimited":
                risk = "unlimited"
        except (OSError, ValueError, TypeError, AttributeError, KeyError, subprocess.SubprocessError):
            pass
    return dict(
        running=running,
        reachable=online,
        members=results,
        grok_usage=risk,
        extra_cost_verified=False,
        delivery_authorized=False,
        sent=0,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read-orca", action="store_true", required=True)
    parser.add_argument("--check-grok-usage", action="store_true")
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(65537)
        require(len(raw) <= 65536, "清单过大")
        result = inspect(json.loads(raw.decode("utf-8-sig")), usage=args.check_grok_usage)
    except (
        OSError,
        ValueError,
        TypeError,
        AttributeError,
        KeyError,
        RecursionError,
        subprocess.SubprocessError,
    ):
        sys.exit("核对未完成。请检查本机应用、清单与 CLI 状态，不提供发送权限。")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
