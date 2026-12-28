"""Freeze authorized test directories and retrieve evidence from release sources."""

import ast
import io
import os
import re
import stat
import zipfile
from pathlib import Path

from . import published


def snapshot(root):
    root = Path(root)
    pending = [root]
    size = visited = 0
    files = set()
    while pending:
        item = pending.pop()
        visited += 1
        if visited > 10000:
            raise ValueError("consumer directory exceeds budget")
        meta = item.lstat()
        if (
            stat.S_ISLNK(meta.st_mode)
            or getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise ValueError("linked consumer root or changed entry")
        if stat.S_ISDIR(meta.st_mode):
            with os.scandir(item) as entries:
                for entry in entries:
                    if len(pending) + visited >= 10000:
                        raise ValueError("too many entries")
                    if entry.name.startswith(".") or entry.name.lower() in {
                        "venv",
                        "node_modules",
                        "build",
                        "dist",
                        "__pycache__",
                        "vendor",
                        "site-packages",
                    }:
                        continue
                    if (
                        entry.is_symlink()
                        or getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
                        & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    ):
                        continue
                    pending.append(Path(entry.path))
            continue
        if (
            not stat.S_ISREG(meta.st_mode)
            or meta.st_nlink != 1
            or not (item.match("test_*.py") or item.match("*_test.py"))
        ):
            continue
        if meta.st_size > 250000:
            raise ValueError("oversized test file")
        with item.open("rb") as stream:
            if not os.path.samestat(meta, os.fstat(stream.fileno())):
                raise ValueError("file replaced during snapshot")
            data = stream.read(250001)
        size += len(data)
        if size > 16000000 or len(data) != meta.st_size or item.lstat().st_mtime_ns != meta.st_mtime_ns:
            raise ValueError("test material changed or exceeds budget")
        files.add(data)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for i, data in enumerate(sorted(files)):
            archive.writestr(zipfile.ZipInfo(f"test_{i}.py"), data, compress_type=zipfile.ZIP_DEFLATED)
    raw = out.getvalue()
    if len(raw) > 4000000 or not published.collect(raw):
        raise ValueError("no supported expectations within budget")
    return raw


def evidence(raws, indices, key, query):
    """Rank changed expressions ahead of unchanged lines in the observed function."""
    words = set(re.findall("[a-z]{3,}", query.lower()))
    sides = []
    for raw, index in zip(raws, indices, strict=True):
        entry = index.get(key)
        rows = {}
        if entry:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                matches = [i for i in archive.infolist() if i.filename == entry["path"]]
                if len(matches) != 1 or matches[0].file_size > 400000:
                    return []
                text = archive.read(matches[0]).decode("utf-8-sig")
            node = next(
                n
                for n in ast.parse(text).body
                if isinstance(n, ast.FunctionDef) and n.lineno == entry["line"]
            )
            for n in ast.walk(node):
                if isinstance(
                    n,
                    (
                        ast.Return,
                        ast.If,
                        ast.Raise,
                        ast.Assign,
                        ast.AugAssign,
                        ast.For,
                        ast.While,
                        ast.Assert,
                    ),
                ):
                    rows[n.lineno] = True
                    if len(rows) >= 256:
                        break
            lines = text.split("\n")
            rows = {i: lines[i - 1].strip()[:300] for i in rows}
        sides.append(rows)
    result = []
    for i, rows in enumerate(sides):
        if not rows:
            continue
        other = set(sides[1 - i].values())

        def rank(line):
            value = rows[line]
            return (
                value not in other,
                len(words.intersection(re.findall("[a-z]{3,}", value.lower()))),
                -line,
            )

        for line in sorted(rows, key=rank, reverse=True)[:2]:
            if rows[line] not in other or rank(line)[1]:
                tag = ("prior", "updated")[i]
                result.append(
                    dict(
                        api=key,
                        path=indices[i][key]["path"],
                        line=line,
                        release=tag,
                        excerpt=tag + " " + rows[line][:160],
                    )
                )
    return result
