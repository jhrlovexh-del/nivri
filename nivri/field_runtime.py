"""Independent post-study installer and upstream test runner. Public assets only."""

import argparse
import base64
import io
import json
import re
import zipfile
from pathlib import Path

from . import checkpoint, intake, isolated_release, workshop
from .field_intake import save
from .store import require


def acquire(project, root, version=None):
    require(re.fullmatch(r"[A-Za-z0-9_-]+", project), "distribution name")
    url = "https://pypi.org/pypi/" + project + ("/" + version if version else "") + "/json"
    record = json.loads(intake.download(url))
    available = [
        a
        for a in record["urls"]
        if not a["yanked"]
        and 0 < a["size"] < 2000000
        and (
            a["packagetype"] == "sdist"
            if version
            else a["filename"].endswith(("-py3-none-any.whl", "-py2.py3-none-any.whl"))
        )
    ]
    require(len(available) == 1, "missing unique pure wheel or source distribution")
    asset = available[0]
    require(
        re.fullmatch(r"https://files\.pythonhosted\.org/packages/[a-zA-Z0-9./_+%-]+", asset["url"]),
        "distribution URL",
    )
    require(re.fullmatch(r"[\w.+-]+", asset["filename"]), "asset name")
    raw = intake.download(asset["url"])
    require(
        intake.sha(raw) == asset["digests"]["sha256"] and len(raw) == asset["size"],
        "distribution digest",
    )
    if not version:
        isolated_release.archive(raw)
    with (root / asset["filename"]).open("xb") as f:
        f.write(raw)
    return dict(filename=asset["filename"], url=asset["url"], sha256=intake.sha(raw))


def collect(case, root, packages):
    root.mkdir()
    r = workshop.load(case / "input.json")["release"]
    require(re.fullmatch(r"\d+(\.\d+)+", r["version"]), "version")
    deps = [acquire(name, root) for name in packages]
    src = acquire(r["project"], root, r["version"])
    save(root / "assets.json", dict(archive=r["sha256"], dependencies=deps, source=src))


RUN = r"""def solve(data):
    import pathlib, sys, subprocess, base64, os, json
    tmp=pathlib.Path("/tmp")
    lib=tmp/"lib"
    files=[]
    for key,value in data["wheels"].items():
        target=tmp/key
        target.write_bytes(base64.b64decode(value))
        files.append(str(target))
    cmd=[sys.executable,"-I","-m","pip","--isolated","--disable-pip-version-check","install","--no-index","--no-cache-dir","--no-compile","--no-deps","--target",str(lib)]+files
    install=subprocess.run(cmd,capture_output=True,timeout=11)
    if install.returncode:return dict(blocked="install",detail=install.stderr.decode(errors="replace")[-300:])
    mods=data["modules"]
    script="import sys,importlib;sys.path.insert(0,'/tmp/lib')\nfor n in "+repr(mods)+":\n m=importlib.import_module(n); assert m.__file__.startswith('/tmp/lib/')"
    def call(code,strict=False):
        result=subprocess.run([sys.executable,"-I","-B","-S"]+(["-Werror"] if strict else [])+["-c",code],
            stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd=tmp,timeout=4)
        return dict(status=result.returncode,output=result.stdout[-800:].decode(errors='replace'))
    strict=call(script,True)
    normal=call(script)
    probes=call("import sys;sys.path.insert(0,'/tmp/lib');mods="+repr(mods)+"\n"+data["probes"]) if data["probes"] else None
    tests=[]
    for i,value in enumerate(data["tests"]):
        path=tmp/("test_external_"+str(i)+".py")
        path.write_bytes(base64.b64decode(value))
        tests.append(str(path))
    tests.extend(str(lib/k) for k in data["internal"])
    script="import sys;sys.path.insert(0,'/tmp/lib');import pytest;raise SystemExit(pytest.main("+repr(["-q","-p","no:cacheprovider","--disable-warnings","--tb=short"]+tests)+"))"
    if data["generators"]:
        script = "import sys;sys.path.insert(0,'/tmp/lib');paths="+repr(tests)+"\n"+data["runner"]
    return dict(strict=strict,normal=normal,tests=call(script) if tests else None,probes=probes)
"""


PROBES = r"""import inspect, importlib, hashlib, contextlib, json
values=["","a","0","two words","a.b","abc_123","  sample  ","A,B!","x\ny","Δ 中文","é","a"*128]
outputs=[]
count=0
functions=[]
with contextlib.redirect_stdout(None),contextlib.redirect_stderr(None):
    for name in mods:
        module=importlib.import_module(name)
        if not module.__file__.startswith("/tmp/lib/"):raise ValueError("wrong origin")
        for key,fn in inspect.getmembers(module,inspect.isfunction):
            if key.startswith("_") or fn.__module__!=name or inspect.iscoroutinefunction(fn):continue
            try:inspect.signature(fn).bind("sample")
            except (TypeError,ValueError):continue
            if len(functions)>=20:break
            functions.append(name+"."+key)
            for text in values:
                try:
                    value=fn(text)
                    if not isinstance(value,(str,int,bool,float,list,dict,tuple)):continue
                    reply=json.dumps(value,sort_keys=True,allow_nan=False)
                    count+=1
                except Exception as exc:
                    reply="exception:"+type(exc).__name__
                outputs.append([key,text,reply])
print(json.dumps(dict(normal=count,observations=len(outputs),functions=len(functions),digest=hashlib.sha256(json.dumps(outputs).encode()).hexdigest())))
"""


GENERATORS = r"""import inspect, unittest,runpy
suite=unittest.TestSuite()
generated=0
for path in paths:
    for name,obj in runpy.run_path(path).items():
        if inspect.isclass(obj) and issubclass(obj,unittest.TestCase):
            suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(obj))
        elif name.startswith("test") and inspect.isfunction(obj):
            if not inspect.isgeneratorfunction(obj):
                suite.addTest(unittest.FunctionTestCase(obj))
                continue
            for case in obj():
                fn,*args=case
                suite.addTest(unittest.FunctionTestCase(lambda f=fn,a=args:f(*a)))
                generated+=1
print("generated",generated)
result=unittest.TextTestRunner().run(suite)
raise SystemExit(0 if result.wasSuccessful() and generated else 1)
"""


def validate(
    pool,
    case,
    assets,
    root,
    *,
    reference=False,
    expanded=False,
    legacy=False,
    generators=False,
    arm="scheduled",
    probes=False,
):
    root.mkdir()
    item = workshop.load(case / "input.json")
    r = item["release"]
    data = workshop.load(
        assets / ("legacy.json" if legacy else "expanded.json" if expanded else "assets.json")
    )
    require(r["sha256"] == data["archive"], "wrong package")

    def checked(row):
        require(re.fullmatch(r"[\w.+-]+", row["filename"]), "asset name")
        path = assets / row["filename"]
        require(checkpoint.checksum(path) == row["sha256"], "changed asset")
        return path.read_bytes()

    def encode(raw):
        return base64.b64encode(raw).decode()

    deps = {x["filename"]: encode(checked(x)) for x in data["dependencies"]}
    raw = (pool / (r["sha256"] + ".whl")).read_bytes()
    require(intake.sha(raw) == r["sha256"], "changed original")
    files = isolated_release.archive(raw)
    internal = [k for k in files if k.endswith("/tests.py") or re.search(r"(^|/)test_[^/]+\.py$", k)]
    with zipfile.ZipFile(io.BytesIO(intake.source_tests(checked(data["source"])))) as z:
        names = [k for k in z.namelist() if re.search(r"(^|/)test_[^/]+\.py$", k)]
        require(sum(z.getinfo(k).file_size for k in names) < 2000000, "test budget")
        tests = [encode(z.read(k)) for k in names if z.read(k) not in files.values()]
    modules = [
        e[0][:-3].replace("/", ".").removesuffix(".__init__") for e in item["diagnosis"]["examples"]
    ]
    require(arm in ("ordinary", "scheduled", "transfer", "tools"), "unknown arm")
    result = workshop.load(case / arm / "result.json")
    require(result["accepted"] and re.fullmatch(r"[\w.+-]+\.whl", result["wheel"]), "missing candidate")
    candidate = (case / arm / result["wheel"]).read_bytes()
    require(intake.sha(candidate) == result["sha256"], "changed candidate")
    save(
        root / "protocol.json",
        dict(
            image=workshop.LEGACY_IMAGE
            if legacy
            else workshop.REFERENCE_IMAGE
            if reference
            else workshop.IMAGE,
            generators=generators,
            source=data,
            original=r,
            modified=result["sha256"],
            arm=arm,
            probes=probes,
            modules=modules,
            internal=internal,
            external=names,
        ),
    )
    for label, filename, body in (
        ("before", r["filename"], raw),
        ("after", result["wheel"], candidate),
        ("restore", r["filename"], raw),
    ):
        require(
            not (root / "STOP").exists() and re.fullmatch(r"[\w.+-]+\.whl", filename),
            "stopped or invalid name",
        )
        value = dict(
            wheels={**deps, filename: encode(body)},
            tests=tests,
            internal=internal,
            modules=modules,
            generators=generators,
            runner=GENERATORS,
            probes=PROBES if probes else "",
        )
        outcome = workshop._execute(
            RUN, value, batch=False, install=True, reference=reference, legacy=legacy
        )
        save(root / (label + ".json"), outcome)
        print(
            label,
            [
                v.get("status") if isinstance(v, dict) else None
                for v in outcome.get("actual", {}).values()
            ],
            flush=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("pool", "case", "assets", "root"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--collect", nargs="+")
    parser.add_argument("--reference", action="store_true")
    parser.add_argument("--expanded", action="store_true")
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--generators", action="store_true")
    parser.add_argument("--arm", default="scheduled")
    parser.add_argument("--probes", action="store_true")
    args = parser.parse_args()
    if args.collect:
        collect(args.case, args.assets, args.collect)
    validate(
        args.pool,
        args.case,
        args.assets,
        args.root,
        reference=args.reference,
        expanded=args.expanded,
        legacy=args.legacy,
        generators=args.generators,
        arm=args.arm,
        probes=args.probes,
    )
