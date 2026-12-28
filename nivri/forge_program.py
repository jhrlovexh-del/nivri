"""Compile discovered rules to a standalone worker, then review actual patches."""

import inspect
import re
import string
import subprocess
import sys
from collections import Counter
from pathlib import Path

from . import forge_author as author
from . import forge_oracle as oracle
from . import workshop
from .store import integer, require


def compile_tool(rules):
    require(0 < len(rules) <= 24, "超出方法容量")
    code = (
        "import io,tokenize,warnings\n"
        + inspect.getsource(author.observation)
        + inspect.getsource(author.sites)
    )
    code += """
def solve(files):
    edits=[]
    for i,text in enumerate(files):
        offsets=[0]
        for line in text.split("\\n"):
            offsets.append(offsets[-1]+len(line)+1)
        for part,state in sites(text):
            word=part.string
            base=offsets[part.start[0]-1]+part.start[1]
"""
    for kind, category, (pos, drop, add), support in rules:
        integer(kind, 1, 256)
        integer(support, 1, 24)
        integer(pos, -1, 191)
        integer(drop, 0, 1)
        require(
            re.fullmatch("[a-zA-Z]+Warning", category)
            and len(add) <= 1
            and add in (string.ascii_letters + string.digits + string.punctuation)
            and (pos != -1 or (add and not drop)),
            "非法方法",
        )
        if pos == -1:
            expr = f"word.replace({add!r},{add + add!r})"
            delta = f"[[i,base+j,0,c] for j,c in enumerate(word) if c=={add!r}]"
        else:
            expr = f"word[:{pos}]+{add!r}+word[{pos + drop}:]"
            delta = f"[[i,base+{pos},{drop},{add!r}]]"
        code += f"""
            if part.type=={kind} and state[1][0][1]=={category!r} and len(word)>={pos + drop}:
                candidate={expr}
                if observation(candidate)==(state[0],[]):
                    edits.extend({delta})
                    continue
"""
    return code + "    return edits\n"


def sandbox(source, value, legacy=False):
    result = workshop._execute(source, value, batch=False, reference=not legacy, legacy=legacy)
    require("actual" in result, "隔离计算失败或超出预算")
    return result["actual"]


def chunks(files):
    batch = []
    size = 0
    for path, source in files.items():
        if batch and (size + len(source) > 500000 or len(batch) >= 120):
            yield batch
            batch = []
            size = 0
        batch.append(path)
        size += len(source)
    if batch:
        yield batch


def apply(files, source):
    result = files.copy()
    for paths in chunks(files):
        edits = sandbox(source, [files[p] for p in paths])
        limits = {}
        for index, offset, drop, add in reversed(edits):
            path = paths[integer(index, 0, len(paths) - 1)]
            integer(drop, 0, 1)
            integer(offset, 0, min(limits.get(path, len(files[path])), len(files[path])) - drop)
            require(
                type(add) is str
                and len(add) <= 1
                and add in string.printable[:94]
                and files[path][offset : offset + drop] not in ("\r", "\n"),
                "非法修改",
            )
            text = result[path]
            result[path] = text[:offset] + add + text[offset + drop :]
            limits[path] = offset - 1 if not drop else offset
    return result


def diagnostics(text):
    exe = Path(sys.executable).with_name("ruff.exe" if sys.platform == "win32" else "ruff")
    report = subprocess.run(
        [
            str(exe),
            "check",
            "--isolated",
            "--no-cache",
            "--no-fix",
            "--ignore-noqa",
            "--select",
            "F,W",
            "--output-format",
            "concise",
            "-",
        ],
        input=text.encode(),
        capture_output=True,
        timeout=8,
    )
    matches = re.findall(rb"(?m)^.*?:(\d+):\d+: ([A-Z]+\d+|invalid-syntax) ", report.stdout)
    require(
        report.returncode in (0, 1) and bool(matches) == bool(report.returncode), "静态检查器不可用"
    )
    return Counter(matches)


def verify(before, after):
    require(before.keys() == after.keys(), "文件集合变化")
    report = {}
    for paths in chunks(before):
        pairs = [[before[p], after[p]] for p in paths]
        for legacy in (False, True):
            rows = sandbox(inspect.getsource(oracle), pairs, legacy)
            for path, row in zip(paths, rows, strict=True):
                report.setdefault(path, []).append(row)
    for path, rows in report.items():
        if before[path] == after[path]:
            continue
        require(
            all(row and row[0] and row[3] and row[1] > row[2] for row in rows),
            "编译行为变化或无独立收益",
        )
        old, new = diagnostics(before[path]), diagnostics(after[path])
        require(new < old, "静态复核未通过")
    return report


def learn(files):
    sample = {}
    size = 0
    for path, text in files.items():
        if size + len(text) <= 500000:
            sample[path] = text
            size += len(text)
    return dict(training=list(sample), **sandbox(inspect.getsource(author), list(sample.values())))
