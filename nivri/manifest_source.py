"""Read only whitelisted, committed Git blobs. No checkout, shell, network or project code."""

import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path

from .store import require

FILES = ("pyproject.toml", "package.json", "ui/package.json")
CAP = 256 * 1024
BAD = "无法离线读取指定提交。请核对仓库、对象号及本机 Git 对 --no-lazy-fetch 的支持。"


def local_path(folder):
    require(not str(folder).startswith(("//", "\\\\")), "只接受本机路径。")
    path = Path(folder).expanduser()
    require(not str(path).startswith(("//", "\\\\")), "只接受本机路径。")
    return path


def repository(folder):
    path = local_path(folder)
    root = path.resolve(strict=True)
    require(root.is_dir() and (root / ".git").exists(), "请选择本地 Git 工作树根目录。")
    exe = shutil.which("git")
    require(exe and Path(exe).is_absolute(), BAD)
    env = {k: os.environ[k] for k in ("WINDIR", "SystemRoot") if k in os.environ}
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_OPTIONAL_LOCKS="0",
        GIT_NO_LAZY_FETCH="1",
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="",
        GIT_NO_REPLACE_OBJECTS="1",
        LC_ALL="C",
    )

    def read(*args):
        try:
            raw = subprocess.run(
                [
                    exe,
                    "--no-pager",
                    "--no-replace-objects",
                    "--no-lazy-fetch",
                    "--literal-pathspecs",
                    "-c",
                    "core.fsmonitor=false",
                    "-c",
                    "gc.auto=0",
                    *args,
                ],
                cwd=root,
                env=env,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                check=True,
                timeout=12,
                close_fds=True,
            ).stdout
        except (OSError, subprocess.SubprocessError):
            raise ValueError(BAD) from None
        require(len(raw) <= CAP, "清单过大，未处理。")
        return raw

    require(
        Path(os.fsdecode(read("rev-parse", "--show-toplevel").rstrip(b"\r\n"))).resolve() == root, BAD
    )
    return read


def commit(read, value):
    require(
        isinstance(value, str) and re.fullmatch(r"[a-fA-F0-9]{7,64}", value),
        "请给出本机已有提交的十六进制对象号或至少七位的唯一前缀。",
    )
    choices = read("rev-parse", "--disambiguate=" + value.lower()).splitlines()
    require(len(choices) == 1, BAD)
    result = choices[0].decode("ascii")
    require(
        result.startswith(value.lower()) and re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", result), BAD
    )
    require(read("cat-file", "-t", result).strip() == b"commit", BAD)
    return result


def snapshot(read, revision):
    listing = read("ls-tree", "--full-tree", "-z", "-l", revision, "--", *FILES)
    result = {}
    for item in listing.split(b"\0"):
        if not item:
            continue
        meta, path = item.decode("ascii").split("\t", 1)
        mode, kind, oid, size = meta.split()
        require(
            path in FILES
            and path not in result
            and mode in ("100644", "100755")
            and kind == "blob"
            and re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", oid),
            "只支持普通文件，不处理链接、子模块或重复路径。",
        )
        require(size.isdecimal() and 0 < int(size) <= CAP, "清单为空或大于 256 KiB，未处理。")
        blob = read("cat-file", "blob", oid)
        require(len(blob) == int(size), BAD)
        result[path] = (
            dict(path=path, blob=oid, size=int(size), sha256=hashlib.sha256(blob).hexdigest()),
            blob,
        )
    require(result, "此提交中没有可读取的 pyproject.toml、package.json 或 ui/package.json。")
    return result
