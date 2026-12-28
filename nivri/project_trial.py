"""Offline review of a disposable project snapshot. Never import project code."""

import hashlib
import json
import os
import posixpath
import re
import stat
import sys
from collections import defaultdict
from pathlib import Path


def rank(rows):
    return [
        r[0]
        for r in sorted(rows, key=lambda r: (-r[4], r[0]))
        if not r[2]
        and not r[3]
        and r[1] in {"MIT", "BSD-2-Clause", "BSD-3-Clause"}
        and r[4] >= 100
        and r[5] <= 60000
    ]


REF = re.compile(
    r"(?P<md>\]\()(?P<link>[\w./-]+)(?=[#)])|^\s*\.\. (?:image|include|figure)::\s+(?P<rst>[\w./-]+)\s*$"
)


def linked(path):
    return path.is_symlink() or bool(
        getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def inspect_tree(root):
    root = Path(root)
    if linked(root) or not root.is_dir():
        raise ValueError("snapshot")
    files = {}

    def fail(e):
        raise e

    for base, dirs, names in os.walk(root, onerror=fail):
        names = set(names)
        for name in dirs + list(names):
            path = Path(base) / name
            if linked(path):
                raise ValueError("linked path")
            if name in names and not stat.S_ISREG(path.stat().st_mode):
                raise ValueError("special file")
            if name in names:
                files[path.relative_to(root).as_posix()] = path
            if len(files) > 20000:
                raise ValueError("file limit")
    index = defaultdict(list)
    for name in files:
        index[posixpath.basename(name).casefold()].append(name)
    issues = []
    checked = 0
    budget = 16000000
    for name, path in sorted(files.items()):
        if path.suffix.lower() not in {".md", ".rst"}:
            continue
        budget -= path.stat().st_size
        if budget < 0:
            raise ValueError("text limit")
        raw = path.read_bytes()
        fence = None
        for n, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
            if line.lstrip().startswith(("~~~", "```")):
                fence = None if fence else True
                continue
            if fence:
                continue
            for m in REF.finditer(re.sub(r"`[^`]*`", lambda m: " " * len(m[0]), line)):
                link = m["link"] or m["rst"]
                if link.startswith("/") or "." not in posixpath.basename(link):
                    continue
                folder = posixpath.dirname(name)
                target = posixpath.normpath(posixpath.join(folder, link))
                if target.startswith("../"):
                    continue
                checked += 1
                if target in files:
                    continue
                hits = index[posixpath.basename(target).casefold()]
                replacement = (
                    posixpath.relpath(hits[0], folder or ".")
                    if len(hits) == 1 and re.fullmatch(r"[\w./-]+", hits[0])
                    else None
                )
                issues.append(
                    dict(
                        file=name,
                        line=n,
                        link=link,
                        target=target,
                        replacement=replacement,
                        digest=hashlib.sha256(raw).hexdigest(),
                    )
                )
    return dict(files=len(files), checked=checked, issues=issues)


def generate(root, out):
    report = inspect_tree(root)
    edits = []
    for item in report["issues"]:
        if item["file"] != "README.md" or not item["replacement"]:
            continue
        line = (root / "README.md").read_bytes().splitlines()[item["line"] - 1].decode("utf8")
        old = "](" + item["link"]
        if line.count(old) != 1 or not re.fullmatch(r"[a-zA-Z0-9_./-]+", item["replacement"]):
            continue
        edits.append((item["line"], old, "](" + item["replacement"], item["digest"]))
    if not edits:
        raise ValueError("No unique entry document repair")
    out.mkdir()
    source = (
        """\"""Rebuild an offline reading copy from the exact reviewed input.\"""
import hashlib
import sys

EDITS = %r


def repair(data):
    if hashlib.sha256(data).hexdigest() != EDITS[0][3]:
        raise ValueError("changed input")
    lines = data.splitlines(keepends=True)
    for number, old, new, _ in EDITS:
        line = lines[number - 1]
        if line.count(old.encode()) != 1:
            raise ValueError("ambiguous edit")
        lines[number - 1] = line.replace(old.encode(), new.encode())
    return b"".join(lines)


if __name__ == "__main__":
    sys.stdout.buffer.write(repair(sys.stdin.buffer.read()))
"""
        % edits
    )
    test = """import subprocess
import sys
from pathlib import Path

tool = Path(__file__).with_name("repair.py")
data = Path(sys.argv[1]).read_bytes()
def run(raw):
    return subprocess.run([sys.executable, "-I", "-B", tool], input=raw, capture_output=True)
trial = run(data)
if trial.returncode or trial.stdout == data or not run(data + b" ").returncode:
    raise SystemExit("unexpected input guard or output")
print("Input guard passed. Review destinations independently.")
"""
    for name, text in (
        ("repair.py", source),
        ("test.py", test),
        ("review.json", json.dumps(report, indent=2)),
        (
            "HOWTO.txt",
            "Use cmd.exe in this folder with Python 3.12+.\npython -I test.py path-to-README.md\npython -I repair.py < path-to-README.md > NEW.md\nUse a fresh output beside the input. Inspect the diff and verify each destination. Discard the copy to revert.\nOnly root README.md with unique basename matches. A moved file and an unrelated namesake can look alike. Check generated documentation separately. No edits to included fragments.\n",
        ),
    ):
        (out / name).write_text(text, encoding="utf8")
    return len(edits)


if __name__ == "__main__":
    p = Path(sys.argv[1])
    if len(sys.argv) == 3:
        print(generate(p, Path(sys.argv[2])))
    else:
        print(
            json.dumps(
                inspect_tree(p)
                if p.is_dir()
                else rank([json.loads(s) for s in p.read_text("utf-8-sig").splitlines()])
            )
        )
