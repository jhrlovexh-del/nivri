"""Repack a pure-Python change, validate an offline install and restore without touching the host."""

import base64
import csv
import hashlib
import io
import re
import zipfile
from pathlib import PurePosixPath

from . import workshop as w
from .store import require


def digest(data):
    return "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")


def archive(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(
            len(z.namelist()) == len(set(z.namelist()))
            and sum(i.file_size for i in z.infolist()) <= 12_000_000,
            "invalid package",
        )
        files = {}
        for info in z.infolist():
            name = info.filename
            require(
                re.fullmatch(r"[A-Za-z0-9_.+/-]+", name)
                and not name.startswith("/")
                and ".." not in PurePosixPath(name).parts
                and not name.endswith(".pth"),
                "unsafe path",
            )
            if not info.is_dir():
                files[name] = z.read(info)
    return files


def build(raw, modified, version, *, modern=False):
    files = archive(raw)
    require(
        set(modified) <= files.keys()
        and all(name.endswith(".py") and "/tests/" not in name for name in modified),
        "implementation files only",
    )
    records = [p for p in files if p.endswith(".dist-info/RECORD")]
    require(len(records) == 1, "ambiguous record")
    folder = records[0].split("/")[0]
    base, original = folder.removesuffix(".dist-info").rsplit("-", 1)
    require(
        version == original and re.fullmatch(r"\d+(\.\d+)+", version) and re.fullmatch(r"\w+", base),
        "invalid version",
    )
    local = version + ("+nivri.3" if modern else "+nivri.1")
    renamed = f"{base}-{local}.dist-info"
    require(b"Root-Is-Purelib: true" in files[folder + "/WHEEL"], "pure Python required")
    checks = list(csv.reader(io.StringIO(files[records[0]].decode())))
    require({r[0] for r in checks} == set(files) and len(checks) == len(files), "incomplete record")
    for path, key, size in checks:
        if path != records[0]:
            require(key == digest(files[path]) and int(size) == len(files[path]), "invalid record")
    del files[records[0]]
    files.update(modified)
    metadata = folder + "/METADATA"
    old = b"Version: " + version.encode()
    require(files[metadata].splitlines().count(old) == 1, "ambiguous version")
    files[metadata] = files[metadata].replace(old, b"Version: " + local.encode(), 1)
    if modern:
        require(b"Requires-Python:" not in files[metadata], "existing Python requirement needs review")
        files[metadata] = files[metadata].replace(b"\n", b"\nRequires-Python: >=3.8\n", 1)
    buf = io.BytesIO()
    rows = io.StringIO()
    writer = csv.writer(rows, lineterminator="\n")
    with zipfile.ZipFile(buf, "w") as z:
        for path, data in files.items():
            name = path.replace(folder + "/", renamed + "/", 1)
            z.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
            writer.writerow([name, digest(data), len(data)])
        writer.writerow([renamed + "/RECORD", "", ""])
        z.writestr(zipfile.ZipInfo(renamed + "/RECORD"), rows.getvalue())
    return f"{base}-{local}-py3-none-any.whl", buf.getvalue()


RUNNER = """def solve(data):
    import sys,os,base64,subprocess,json,importlib,zipfile,io,unittest
    raw=base64.b64decode(data['wheel'])
    modules=[]
    for name in zipfile.ZipFile(io.BytesIO(raw)).namelist():
        if '/tests/test_' in name and name.endswith('.py'):
            modules.append(name[:-3].replace('/','.'))
    if data['install']:
        import pathlib
        work=pathlib.Path('/tmp')
        path=work/data['filename']
        path.write_bytes(raw)
        dest=str(work/'lib')
        cmd=[sys.executable,'-I','-m','pip','--isolated','--disable-pip-version-check','install','--no-index','--no-cache-dir','--no-compile','--no-deps','--target',dest,str(path)]
        result=subprocess.run(cmd,capture_output=True,timeout=14)
        if result.returncode:
            return dict(install_error=result.stderr.decode(errors='replace')[-250:])
    else:
        fd=os.memfd_create('wheel')
        with os.fdopen(fd,'wb',closefd=False) as f:f.write(raw)
        dest='/proc/self/fd/'+str(fd)
    sys.path.insert(0,dest)
    package=importlib.import_module(data['package'])
    assert package.__file__.startswith(dest+'/')
    if data['operation']=='tests':
        suite=unittest.defaultTestLoader.loadTestsFromNames(modules)
        runner=unittest.TextTestRunner(stream=io.StringIO(),verbosity=0)
        report=runner.run(suite)
        return dict(installed=data['install'],count=report.testsRun,skipped=len(report.skipped),ok=report.wasSuccessful(),
                    errors=[str(item[0])[:120] for item in (report.errors+report.failures)[:5]])
    output={}
    for key,values in data['cases'].items():
        mod,fn=key.rsplit('.',1)
        target=getattr(importlib.import_module(mod),fn)
        assert target.__code__.co_filename.startswith(dest+'/')
        outputs=[]
        for x in values:
            try:
                y=target(*x) if isinstance(x,list) else target(x)
                outputs.append([type(y).__name__,y.isoformat()])
            except Exception as e:
                outputs.append(['error',type(e).__name__])
        output[key]=outputs
    return output
"""


def run(raw, package, cases=None, *, install=None):
    require(not install or re.fullmatch(r"[\w.+-]+\.whl", install), "invalid wheel name")
    data = dict(
        wheel=base64.b64encode(raw).decode(),
        package=package,
        cases=cases,
        operation="tests" if cases is None else "observe",
        install=bool(install),
        filename=install,
    )
    if install:
        response = w._execute(RUNNER, data, batch=False, install=True)
    else:
        response = w.execute(RUNNER, data)
    require("actual" in response, "sandbox unavailable or over budget")
    return response["actual"]
