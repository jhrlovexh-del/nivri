"""Explicit Orca file adapter. A preview never writes. No Orca database access."""

import argparse
import difflib
import hashlib
import json
import os
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nivri.cli import home
from nivri.roles import ROLES
from nivri.store import database, digest, encode, require
from nivri.team import member, soul

BEGIN = "<!-- Nivri:managed -->"
END = "<!-- /Nivri:managed -->"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def propose(root, s, mapping, replace=False):
    changes = {}
    require(isinstance(mapping, dict) and mapping, "empty mapping")
    for number, folder in mapping.items():
        n = int(number)
        require(str(n) == number and re.fullmatch(r"[A-Za-z0-9_-]+", folder), "invalid mapping")
        bot = root / folder
        path = bot / "SOUL.md"
        require(
            path.resolve() == path
            and path.is_file()
            and (bot / "bot.json").resolve() == bot / "bot.json",
            "unsafe home",
        )
        meta = json.loads((bot / "bot.json").read_text(encoding="utf-8-sig"))
        obj = member(s, n)
        require(meta["name"] == obj["name"] and meta.get("id"), "wrong member")
        old = path.read_bytes()
        raw = old.decode("utf-8-sig")
        if BEGIN in raw or END in raw:
            require(
                raw.count(BEGIN) == raw.count(END) == 1 and raw.startswith(BEGIN),
                "unexpected managed block",
            )
            raw = raw.split(END, 1)[1].lstrip()
        if replace:
            # Optional owner-reviewed replacement of the unowned body, tied to the exact source hash.
            source = home() / "overrides" / (number + ".json")
            patch = json.loads(source.read_text(encoding="utf-8-sig"))
            require(patch["before"] == sha(old), "override version changed")
            raw = patch["body"]
        preset = ROLES[obj["lens"]]
        guide = ROOT / "skills" / ("nivri-" + preset.code) / "SKILL.md"
        require(guide.is_file(), "missing skill")
        command = f'python -I -B -X utf8 "{(ROOT / "nivri.py").as_posix()}"'
        block = f"""{BEGIN}
{soul(s, n)}

按需读 {guide.as_posix()}。重要工作先执行 {command} context {n}，读取授权线索。写回前核对原始依据、范围与本人意图，仅用 {command} agent {n} 和 {ROOT.as_posix()}/docs/commands.md 中的字段。本人决定、身份、共享及高阶验收只交本人确认。举例、讨论和巡检默认只读。保留宿主和本机更严格的约束。未经本人明确要求不得更改身份或扩大操作。
{END}

"""
        require(
            BEGIN not in raw and END not in raw and block.count(BEGIN) == block.count(END) == 1,
            "invalid text",
        )
        new = (block + raw).encode("utf-8")
        if new != old:
            changes[folder] = (old, new)
    return changes


def identity(changes):
    return digest({n: [sha(a), sha(b)] for n, (a, b) in changes.items()})


def write_safe(p, src, dst):
    require(p.resolve() == p and p.read_bytes() == src, "changed on disk")
    tmp = p.with_name("nivri-" + uuid.uuid4().hex + ".tmp")
    with tmp.open("xb") as f:
        f.write(dst)
    require(p.read_bytes() == src, "concurrent edit")
    os.replace(tmp, p)


def apply(root, changes, directory, token):
    require(bool(changes) and identity(changes) == token, "preview changed")
    for folder, (a, b) in changes.items():
        require((root / folder / "SOUL.md").read_bytes() == a, "identity changed")
    directory.mkdir(parents=True, exist_ok=False)
    hashes = {}
    for folder, (a, b) in changes.items():
        (directory / (folder + ".original")).write_bytes(a)
        hashes[folder] = [sha(a), sha(b)]
    (directory / "manifest.json").write_text(encode(hashes), encoding="utf8")
    written = []
    try:
        for folder, (a, b) in changes.items():
            path = root / folder / "SOUL.md"
            write_safe(path, a, b)
            written.append((path, b, a))
    except Exception:
        for entry in reversed(written):
            write_safe(*entry)
        raise


def reverse(root, directory):
    out = {}
    hashes = json.loads((directory / "manifest.json").read_text(encoding="utf8"))
    for name, (before, after) in hashes.items():
        require(re.fullmatch("[A-Za-z0-9_-]+", name), "unsafe backup name")
        original = (directory / (name + ".original")).read_bytes()
        current = (root / name / "SOUL.md").read_bytes()
        require(sha(original) == before and sha(current) == after, "later edits or bad backup")
        out[name] = (current, original)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    arg = parser.add_mutually_exclusive_group(required=True)
    arg.add_argument("--map", type=Path)
    arg.add_argument("--restore", type=Path)
    parser.add_argument("--bots", type=Path, default=Path.home() / ".orca/bots")
    parser.add_argument("--diff", action="store_true")
    parser.add_argument(
        "--overrides", action="store_true", help="use reviewed private overrides tied to file hashes"
    )
    parser.add_argument("--apply", metavar="PREVIEW_HASH")
    a = parser.parse_args()
    root = a.bots.resolve(strict=True)
    if a.restore:
        changes = reverse(root, a.restore)
    else:
        mapping = json.loads(a.map.read_text(encoding="utf-8-sig"))
        db = home() / "personal.sqlite3"
        require(db.is_file(), "init first")
        with database(db) as s:
            changes = propose(root, s, mapping, a.overrides)
    if a.diff:
        for name, (old, new) in changes.items():
            print(
                "".join(
                    difflib.unified_diff(
                        old.decode("utf-8-sig").splitlines(True),
                        new.decode().splitlines(True),
                        name,
                        name,
                    )
                )
            )
    if a.apply:
        backup = home() / "backups" / uuid.uuid4().hex
        apply(root, changes, backup, a.apply)
        print(encode({"backup": str(backup), "updated": len(changes)}))
    else:
        print(encode({"changes": list(changes), "preview": identity(changes)}))


if __name__ == "__main__":
    main()
