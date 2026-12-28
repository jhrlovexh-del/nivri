"""A passive local profile pins one pre-existing team and a fixed argument set."""

import json
import re
import stat
from pathlib import Path

from nivri.store import require
from scripts.launcher_health import _unique

BAD = "未能核对工作台、交付清单或模型。请检查本机登记，未切换到其他工作区。"


def _direct(folder, relative, *, directory=False, optional=False):
    """Only read existing local entries below the designated root, never redirects."""
    current = folder
    for segment in relative.split("/"):
        require(segment and segment not in (".", ".."), BAD)
        current = current / segment
        try:
            info = current.lstat()
        except FileNotFoundError:
            if optional:
                return None
            raise ValueError(BAD) from None
        require(
            not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            BAD,
        )
    require(current.is_dir() if directory else current.is_file(), BAD)
    return current


def options(root, *, headless=False):
    root = Path(root).resolve()
    base = _direct(root, "local", directory=True, optional=True)
    if base is None:
        return None
    folder = _direct(base, "NivriWorkbench", directory=True, optional=True)
    if folder is None:
        return None
    file = _direct(folder, "desktop.json")
    require(file.stat().st_size <= 4096, BAD)
    try:
        obj = json.loads(file.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    except (OSError, ValueError, RecursionError):
        raise ValueError(BAD) from None
    require(
        type(obj) is dict and set(obj) == {"version", "server", "writer", "reviewer", "checks", "port"},
        BAD,
    )
    port = obj["port"]
    require(
        type(obj["version"]) is int
        and obj["version"] == 1
        and type(port) is int
        and 1026 <= port <= 65535,
        BAD,
    )
    specs = [obj[k] for k in ("server", "writer", "reviewer")]
    checks = obj["checks"]
    require(
        all(isinstance(v, str) for v in specs)
        and re.fullmatch(r"llama-[A-Za-z0-9_-]{1,60}/llama-server\.exe", specs[0])
        and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,136}\.gguf", p) for p in specs[1:])
        and specs[1].casefold() != specs[2].casefold()
        and isinstance(checks, list)
        and len(checks) == 3
        and all(isinstance(h, str) and re.fullmatch(r"[a-fA-F0-9]{64}", h) for h in checks)
        and len(set(h.lower() for h in checks)) == 3,
        BAD,
    )
    runtime = _direct(base, "runtime", directory=True)
    server, writer, reviewer = (_direct(runtime, n) for n in specs)
    _direct(folder, "home/personal.sqlite3")
    index = _direct(folder, "deliveries.json")
    cmd = [
        "--workspace",
        str(folder / "home"),
        "--deliveries",
        str(index),
        "--server",
        str(server),
        "--writer",
        str(writer),
        "--reviewer",
        str(reviewer),
        "--verify-files",
        *checks,
        "--port",
        str(port),
    ]
    if headless:
        cmd.append("--headless")
    return cmd
