"""Offline compatibility gate. All upstream code stays inside the existing sandbox."""

import base64
import re
from pathlib import PurePosixPath

from . import isolated_release, workshop
from .store import require

PROBE = r"""def solve(data):
    import ast, base64, hashlib, io, pathlib, subprocess, sys, warnings, zipfile
    raw = base64.b64decode(data["wheel"])
    z = zipfile.ZipFile(io.BytesIO(raw))
    dest = pathlib.Path("/tmp/lib")
    if data["install"]:
        wheel = pathlib.Path("/tmp") / data["install"]
        wheel.write_bytes(raw)
        subprocess.run([sys.executable, "-I", "-m", "pip", "--isolated",
                        "--disable-pip-version-check", "install", "--no-index",
                        "--no-cache-dir", "--no-compile", "--no-deps", "--target", str(dest), str(wheel)],
                        capture_output=True, check=True, timeout=12)
    problems = []
    tree = hashlib.sha256()
    sources = hashlib.sha256()
    checked = 0
    for name in sorted(z.namelist()):
        if not name.endswith(".py"): continue
        source = z.read(name)
        if data["install"] and (dest/name).read_bytes()!=source: raise ValueError("installation differs")
        sources.update(hashlib.sha256(source).digest())
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            code = compile(source,name,"exec",dont_inherit=True)
            tree.update(hashlib.sha256(ast.dump(ast.parse(source)).encode()).digest())
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            for opt in ([0,1,2] if data["install"] else [0]):
                try: compile(source,name,"exec",dont_inherit=True,optimize=opt)
                except (SyntaxError,Warning) as e:
                    problems.append([name,getattr(e,"lineno",None),str(e)[:150]])
                    break
        checked += 1
    return dict(files=checked,tree=tree.hexdigest(),source=sources.hexdigest(),
                failures=len(problems),examples=problems[:6],installed=bool(data["install"]))
"""


def inspect(raw, filename=None):
    require(not filename or re.fullmatch(r"[\w.+-]+\.whl", filename), "wheel name")
    isolated_release.archive(raw)
    data = dict(wheel=base64.b64encode(raw).decode(), install=filename)
    result = workshop._execute(PROBE, data, batch=False, install=bool(filename))
    require("actual" in result, "isolated compilation failed")
    return result["actual"]


def implementation(name):
    path = PurePosixPath(name)
    return not (
        {"tests", "test", "testing", "examples", "docs"} & set(path.parts)
        or path.name.startswith("test_")
        or path.name.endswith("_test.py")
    )
