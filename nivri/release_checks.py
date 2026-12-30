"""Compare published test trees and installed artifacts in separate offline containers."""

import argparse
import base64
import datetime
import re
import time
from pathlib import Path

from . import intake, isolated_release, upstream, workshop
from .field_intake import save
from .store import require

# The outer interpreter only unpacks checked inputs. The test process cannot change the next run.
RUN = r"""def solve(data):
    import base64, io, json, os, pathlib, subprocess, sys, zipfile
    root=pathlib.Path('/tmp')
    lib=root/'lib'
    suite=root/'suite'
    suite.mkdir()
    for data64 in data['harness']:
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(data64))) as z:
            z.extractall(lib)
    wheel=root/data["name"]
    wheel.write_bytes(base64.b64decode(data["content"]))
    result=subprocess.run([sys.executable,"-I","-B","-m","pip","--isolated","--disable-pip-version-check",
        "install","--no-compile","--no-index","--no-cache-dir","--no-deps","--target",str(lib),str(wheel)],
        capture_output=True,timeout=9)
    if result.returncode:
        return dict(blocked="install",detail=result.stderr.decode(errors='replace')[-200:])
    for name,value in data["tree"].items():
        dest=suite/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(base64.b64decode(value))
    proc=subprocess.run([sys.executable,"-I","-B","-S","-c",data["runner"]],cwd=suite,
        env=dict(os.environ,HOME='/tmp',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'),capture_output=True,timeout=7)
    if proc.returncode or not (root/'report').is_file():
        return dict(blocked="runner",detail=proc.stderr.decode(errors="replace")[-180:])
    return json.loads((root/'report').read_bytes())
"""

RUNNER = r"""
import sys, json, hashlib, pathlib
sys.path.insert(0,"/tmp/lib")
import pytest
failures=[]
counts=dict(passed=0,skipped=0,failed=0,errors=0)
ids=[]
passed=[]
class Evidence:
    def pytest_collection_finish(self,session):
        ids.extend(str(item.nodeid) for item in session.items)
    def pytest_collectreport(self,report):
        if report.failed:
            counts["errors"]+=1
            if len(failures)<3:
                failures.append(dict(node=report.nodeid[:180],detail=str(report.longrepr)[-310:]))
    def pytest_runtest_logreport(self,report):
        if report.skipped:
            counts["skipped"]+=1
        elif report.failed:
            counts["failed" if report.when=="call" else "errors"]+=1
            if len(failures)<3:
                failures.append(dict(node=report.nodeid[:240],detail=str(report.longrepr)[-560:]))
        elif report.when=="call" and report.passed:
            passed.append(report.nodeid)
            counts["passed"]+=1
code=pytest.main(["-q","-p","no:cacheprovider","--disable-warnings","--tb=short","."],plugins=[Evidence()])
digest=lambda seq:hashlib.sha256(json.dumps(sorted(seq)).encode()).hexdigest()
pathlib.Path("/tmp/report").write_text(json.dumps(dict(**counts,exit=int(code),tests=len(ids),
    selection=digest(ids),success=digest(passed),failures=failures)))
"""


def encoded(content):
    return base64.b64encode(content).decode("ascii")


# Content-pinned public test dependencies. They are unpacked inside the offline runner only.
TOOLS = [
    {
        "filename": "pytest-9.2.0-py3-none-any.whl",
        "sha256": "07acdcf88ec174f907dc01af70bf52d49b014bbab03faeeade31c96b18c2e588",
        "url": "https://files.pythonhosted.org/packages/51/39/1f5d8c8877a0fa327db959c19341d4be61660de1ab6b7391f9eb805bcd67/pytest-9.2.0-py3-none-any.whl",
    },
    {
        "filename": "packaging-26.4-py3-none-any.whl",
        "sha256": "81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2",
        "url": "https://files.pythonhosted.org/packages/ba/7b/5504f91c9c2733f693d7759e50ede5d27119d4da7e5836c46d3b5ff81d56/packaging-26.4-py3-none-any.whl",
    },
    {
        "filename": "pluggy-1.7.0-py3-none-any.whl",
        "sha256": "7dd7b0d8832ba3cb632c306926ded123429211b83641b35dc5c41ad2d34f9bec",
        "url": "https://files.pythonhosted.org/packages/40/9e/2b38731e0fc536806f16490e1a12d7f0dc2a1235aa8cc07bcc75416a7daa/pluggy-1.7.0-py3-none-any.whl",
    },
    {
        "filename": "iniconfig-2.3.1-py3-none-any.whl",
        "sha256": "9121e2c1fdb355232495be3194c8dfe87ccc2d5dee45947b78e68f499790d7a7",
        "url": "https://files.pythonhosted.org/packages/56/43/4ca9e49d27a1fcf6bece6f6aec0ea46bb9112489b93d4b688fb415457bdb/iniconfig-2.3.1-py3-none-any.whl",
    },
    {
        "filename": "pygments-2.21.0-py3-none-any.whl",
        "sha256": "2363c69b61c4a97c838da3b130dcd6468f4848992b21a82f2a63ec34377137d9",
        "url": "https://files.pythonhosted.org/packages/71/46/17f022dd3e953bf20a04a028a21ec746d942f8d2af30fa0f124fa0e6a684/pygments-2.21.0-py3-none-any.whl",
    },
]


def provision(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for row in TOOLS:
        path = folder / row["filename"]
        if not path.exists():
            content = intake.download(row["url"])
            require(intake.sha(content) == row["sha256"], "wrong testing tool")
            with path.open("xb") as output:
                output.write(content)
        require(intake.sha(path.read_bytes()) == row["sha256"], "changed testing tool")
    if not (folder / "assets.json").exists():
        save(folder / "assets.json", dict(dependencies=TOOLS))
    return dict(packages=len(harness(folder)))


def harness(folder):
    needs = {"pytest", "packaging", "pluggy", "iniconfig", "pygments"}
    selected = {}
    for row in workshop.load(folder / "assets.json")["dependencies"]:
        name = row["filename"]
        pkg = name.split("-")[0]
        if pkg not in needs:
            continue
        require(re.fullmatch(r"[\w.-]+\.whl", name) and pkg not in selected, "test dependency")
        require(
            any(row["sha256"] == tool["sha256"] and name == tool["filename"] for tool in TOOLS),
            "unrecognized testing tool",
        )
        content = (folder / name).read_bytes()
        require(intake.sha(content) == row["sha256"], "test dependency changed")
        isolated_release.archive(content)
        selected[pkg] = encoded(content)
    require(selected.keys() == needs, "need a local pytest bundle")
    return selected


def suite(row, objects, version):
    raw = upstream.read_asset(objects, row["files"][version + "_source"])
    return {name: encoded(data) for name, data in upstream.tests(raw).items()}


def wheel(row, objects, version):
    asset = row["files"][version + "_wheel"]
    return asset["filename"], upstream.read_asset(objects, asset)


def evaluate(package, tree, tools):
    name, content = package
    require(re.fullmatch(r"[\w.+-]+\.whl", name), "wheel name")
    isolated_release.archive(content)
    start = time.monotonic()
    inputs = dict(
        runner=RUNNER, name=name, content=encoded(content), tree=tree, harness=list(tools.values())
    )
    try:
        result = workshop._execute(RUN, inputs, batch=False, install=True, reference=True)
        observed = result.get("actual") or dict(
            blocked="execution", detail=str(result.get("error"))[:280]
        )
    except workshop.RuntimeInterrupted as error:
        observed = dict(blocked="runtime", receipt=error.receipt)
    return dict(
        run=observed,
        seconds=round(time.monotonic() - start, 4),
        suite=workshop.digest(tree),
        wheel=intake.sha(content),
        image=workshop.REFERENCE_IMAGE,
    )


def passed(report):
    r = report["run"]
    return r.get("exit") == 0 and r["passed"] > 0 and r["failed"] == r["errors"] == 0


def same_result(report, reference):
    return (
        passed(report)
        and passed(reference)
        and report["suite"] == reference["suite"]
        and all(
            report["run"][k] == reference["run"][k]
            for k in ("selection", "success", "passed", "skipped")
        )
    )


def diagnose(row, objects, tools, folder):
    folder.mkdir()
    original = wheel(row, objects, "old")
    updated = suite(row, objects, "new")

    def test(label, artifact, tree):
        require(not (folder.parent.parent / "STOP").exists(), "stopped")
        result = evaluate(artifact, tree, tools)
        save(folder / (label + ".json"), result)
        return result

    baseline = test("observed", original, updated)
    r = baseline["run"]
    if passed(baseline):
        return "compatible"
    if r.get("exit") != 1 or r["errors"] or not r["failed"] or not r["passed"]:
        return "blocked"
    if not any(x["node"].split("::")[0] in row["changed_tests"] for x in r["failures"]):
        return "unlinked"
    old = test("original", original, suite(row, objects, "old"))
    if not passed(old):
        return "old_environment"
    new = test("reference", wheel(row, objects, "new"), updated)
    if (
        not passed(new)
        or r["selection"] != new["run"]["selection"]
        or r["skipped"] != new["run"]["skipped"]
    ):
        return "reference_environment"
    return "reproduced"


def discover(snapshot, assets, *, budget=2):
    source = workshop.load(snapshot)
    root = snapshot.parent
    folder = root / snapshot.stem.replace("watch-", "check-")
    tools = harness(assets)
    folder.mkdir()
    save(
        folder / "protocol.json",
        dict(
            snapshot=workshop.digest(source),
            toolchain=workshop.digest(tools),
            validator=workshop.digest([RUN, RUNNER]),
            image=workshop.REFERENCE_IMAGE,
            at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        ),
    )
    results = []
    left = budget
    for row in source["results"]:
        if row["status"] != "candidate":
            continue
        name = row["project"]
        require(re.fullmatch(r"[a-zA-Z][a-zA-Z0-9._-]{1,62}", name), "project name")
        start = time.monotonic()
        old, new = row["versions"]
        if old.count(".") < 2 or old.rsplit(".", 1)[0] != new.rsplit(".", 1)[0]:
            results.append(dict(project=name, status="not a patch release"))
            continue
        if left <= 0:
            results.append(dict(project=name, status="outside budget"))
            continue
        left -= 1
        status = diagnose(row, root / "objects", tools, folder / name)
        result = dict(project=name, status=status, seconds=round(time.monotonic() - start, 4))
        save(folder / name / "result.json", result)
        results.append(result)
    save(folder / "summary.json", results)
    return folder


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--assets", required=True, type=Path)
    args = parser.parse_args(argv)
    print(discover(args.snapshot, args.assets))


if __name__ == "__main__":
    main()
