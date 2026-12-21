"""Opt-in public Python package acquisition and separate offline study/judgment."""

import argparse
import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from . import consumer_source, investigate
from . import workshop as w


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Nivri public package research"})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
        data = response.read(4000001)
    if len(data) > 4000000:
        raise ValueError("download exceeds limit")
    return data


def choose(index):
    releases = {}
    for version, files in index["releases"].items():
        if not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,8}){1,3}", version):
            continue
        available = [f for f in files if not f.get("yanked") and 0 < f["size"] <= 4000000]
        wheels = [
            f
            for f in available
            if f["packagetype"] == "bdist_wheel"
            and f["filename"].endswith(("-py3-none-any.whl", "-py2.py3-none-any.whl"))
        ]
        sources = [
            f
            for f in available
            if f["packagetype"] == "sdist" and f["filename"].endswith((".tar.gz", ".zip"))
        ]
        if wheels:
            releases[tuple(map(int, version.split(".")))] = (
                version,
                wheels[0],
                sources[0] if sources else None,
            )
    if len(releases) < 2:
        raise ValueError("need two stable pure Python releases")
    latest = max(releases)
    if not releases[latest][2]:
        raise ValueError("missing independent source archive")
    previous = max((k for k in releases if k[:2] != latest[:2]), default=sorted(releases)[-2])
    return releases[previous], releases[latest]


def source_tests(data):
    """Copy regular test sources only. Never extract archives to disk."""
    if data.startswith(b"PK"):
        return data
    with gzip.GzipFile(fileobj=io.BytesIO(data)) as zipped:
        raw = zipped.read(16000001)
    if len(raw) > 16000000:
        raise ValueError("source archive exceeds limit")
    output = io.BytesIO()
    with (
        tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tar,
        zipfile.ZipFile(output, "w") as target,
    ):
        for i, member in enumerate(tar):
            if i >= 3000:
                raise ValueError("too many archive entries")
            name = PurePosixPath(member.name)
            if (
                not member.isfile()
                or member.issparse()
                or not 0 < member.size <= 250000
                or not (name.match("test_*.py") or name.match("*_test.py"))
            ):
                continue
            with tar.extractfile(member) as stream:
                target.writestr(zipfile.ZipInfo(f"test_{i}.py"), stream.read(250001))
            if output.tell() > 3900000:
                raise ValueError("tests exceed limit")
    return output.getvalue()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def normalize(project):
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?", project):
        raise ValueError("provide a public package name")
    return re.sub(r"[-_.]+", "-", project).lower()


def proposal(project, *, historical=False):
    project = normalize(project)
    meta = download("https://pypi.org/pypi/" + project + "/json")
    index = json.loads(meta)
    if re.sub(r"[-_.]+", "-", index["info"]["name"]).lower() != project:
        raise ValueError("unexpected package")
    before, after = choose(index)
    plan = dict(project=project, metadata=sha(meta), versions=[before[0], after[0]], files={})
    assets = [("prior.whl", before[1]), ("current.whl", after[1]), ("source", after[2])]
    if historical:
        if not before[2]:
            raise ValueError("missing original test source")
        assets.append(("prior.source", before[2]))
    for name, asset in assets:
        if not re.fullmatch(
            r"https://files\.pythonhosted\.org/packages/[A-Za-z0-9./_+%-]+", asset["url"]
        ):
            raise ValueError("unexpected download location")
        plan["files"][name] = dict(
            url=asset["url"], size=asset["size"], sha256=asset["digests"]["sha256"]
        )
    return plan


def fetch(project, folder):
    plan = proposal(project)
    folder.mkdir()
    return materialize(plan, folder)


def materialize(plan, folder):
    with (folder / "plan.json").open("xb") as target:
        target.write(w.pack(plan).encode())
    for name, asset in plan["files"].items():
        data = download(asset["url"])
        if len(data) != asset["size"] or sha(data) != asset["sha256"]:
            raise ValueError("artifact changed")
        with (folder / name).open("xb") as target:
            target.write(data)
    tests = source_tests(investigate.wheel(folder / "source"))
    with (folder / "tests.zip").open("xb") as out:
        out.write(tests)
    if "prior.source" in plan["files"]:
        historical = source_tests(investigate.wheel(folder / "prior.source"))
        with (folder / "historical.zip").open("xb") as out:
            out.write(historical)
        return dict(
            versions=plan["versions"],
            evidence="historical",
            consumer=sha(historical),
            digest=w.digest([plan, sha(tests), sha(historical)]),
        )
    return dict(versions=plan["versions"], digest=w.digest([plan, sha(tests)]))


def run(folder, digest, library=None, preserve=None):
    plan = w.load(folder / "plan.json")
    checks = investigate.wheel(folder / "tests.zip")
    commitment = [plan, sha(checks)]
    if "prior.source" in plan["files"]:
        if preserve is not None:
            raise ValueError("historical evidence cannot be replaced")
        preserve = folder / "historical.zip"
        commitment.append(sha(investigate.wheel(preserve)))
        if sha(investigate.wheel(folder / "prior.source")) != plan["files"]["prior.source"]["sha256"]:
            raise ValueError("changed original test source")
    if w.digest(commitment) != digest:
        raise ValueError("changed study material")
    for name in ("prior.whl", "current.whl", "source"):
        if sha(investigate.wheel(folder / name)) != plan["files"][name]["sha256"]:
            raise ValueError("changed release")
    report = folder / "study.json"
    export = folder / "verified.json"
    if export.exists() or report.exists():
        raise ValueError("study already exists")
    args = [folder / "prior.whl", folder / "current.whl", report, "--checks", folder / "tests.zip"]

    expected = {"checks": sha(checks)}
    if preserve is not None:
        if preserve.is_dir():
            data = consumer_source.snapshot(preserve)
            preserve = folder / "consumer.zip"
            with preserve.open("xb") as out:
                out.write(data)
        expected = {"consumer": sha(investigate.wheel(preserve))}
        args = args[:3] + ["--preserve", preserve]
        if "prior.source" in plan["files"]:
            args.append("--historical")
            expected["historical"] = True
            if expected["consumer"] != commitment[-1]:
                raise ValueError("changed historical evidence")
    if library is not None:
        args.extend(["--library", library])

    def phase(action, *extra):
        runtime = "import runpy,sys;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('nivri.investigate',run_name='__main__')"
        return subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                "-c",
                runtime,
                Path(__file__).resolve().parents[1],
                action,
                *args,
                *extra,
            ],
            stdout=subprocess.PIPE,
        )

    first = phase("study")
    sys.stdout.buffer.write(first.stdout)
    sys.stdout.buffer.flush()
    if first.returncode:
        return first.returncode
    study = w.load(report)
    if study["packages"] != [
        plan["files"][name]["sha256"] for name in ("prior.whl", "current.whl")
    ] or any(study.get(k) != v for k, v in expected.items()):
        raise ValueError("inputs changed during study")
    second = phase("judge", "--digest", json.loads(first.stdout)["digest"], "--export", export)
    with (folder / "judgment.json").open("xb") as out:
        out.write(second.stdout)
    sys.stdout.buffer.write(second.stdout)
    return second.returncode


def watch(folder, projects, *, polls, interval, budget, preserve=None, historical=False):
    """One explicit sharing scope. Reserve each release before any acquisition or inference."""
    projects = list(dict.fromkeys(normalize(p) for p in projects))
    if not (
        1 <= len(projects) <= 12 and 1 <= budget <= 12 and 1 <= polls <= 24 and 900 <= interval <= 86400
    ):
        raise ValueError("invalid monitoring budget")
    if historical and preserve is not None:
        raise ValueError("choose only one evidence source")
    if preserve is not None and len(projects) != 1:
        raise ValueError("one consumer archive applies to one package")
    if not investigate.LocalModel.configured():
        raise ValueError("configure a local model first")
    folder.mkdir(exist_ok=True)
    stop = folder / "STOP"
    for turn in range(polls):
        if turn:
            for _ in range(interval):
                if stop.exists():
                    return
                time.sleep(1)
        for project in projects:
            if stop.exists() or not budget:
                return
            try:
                started = time.monotonic()
                plan = proposal(project, historical=True) if historical else proposal(project)
                current = plan["versions"][-1]
                consumer = None
                if preserve is not None:
                    consumer = (
                        consumer_source.snapshot(preserve)
                        if preserve.is_dir()
                        else investigate.wheel(preserve)
                    )
                scope = [project, current]
                if historical:
                    scope.extend(["historical", plan["versions"][0]])
                if consumer is not None:
                    scope.append(sha(consumer))
                location = folder / w.digest(scope)
                if stop.exists():
                    return
                try:
                    location.mkdir()
                except FileExistsError:
                    if not (location / "result.json").is_file():
                        yield dict(project=project, state="reserved", folder=location.name)
                        continue
                    prior = w.load(location / "plan.json")
                    changed = any(
                        prior["files"][key]["sha256"] != plan["files"][key]["sha256"]
                        for key in plan["files"]
                    )
                    yield dict(
                        project=project,
                        state="changed_artifact" if changed else "unchanged",
                        previous=w.load(location / "result.json")["state"],
                        folder=location.name,
                    )
                    continue
                budget -= 1
                frozen = materialize(plan, location)
                if stop.exists():
                    return
                if consumer is not None:
                    with (location / "consumer.zip").open("xb") as out:
                        out.write(consumer)
                    frozen["consumer"] = sha(consumer)
                    code = run(
                        location, frozen["digest"], folder / "tools.sqlite", location / "consumer.zip"
                    )
                else:
                    code = run(location, frozen["digest"], folder / "tools.sqlite")
                passed = not code and (location / "verified.json").is_file()
                receipt = dict(
                    project=project,
                    folder=location.name,
                    **frozen,
                    state="verified" if passed else "unverified",
                    seconds=round(time.monotonic() - started, 3),
                )
                with (location / "result.json").open("xb") as out:
                    out.write(w.pack(receipt).encode())
                yield receipt
                if not budget:
                    return
            except (
                ValueError,
                OSError,
                KeyError,
                TypeError,
                zipfile.BadZipFile,
                tarfile.TarError,
            ) as exc:
                yield dict(project=project, state="unavailable", error=type(exc).__name__)
                if not budget:
                    return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    get = actions.add_parser("fetch", help="Contact PyPI and download public releases")
    get.add_argument("project")
    get.add_argument("folder", type=Path)
    study = actions.add_parser("run", help="Local only. Requires Docker and configured local model.")
    study.add_argument("folder", type=Path)
    study.add_argument("--digest", required=True)
    study.add_argument("--library", type=Path)
    study.add_argument("--preserve", type=Path, help="Authorized local consumer test directory or ZIP")
    monitor = actions.add_parser(
        "watch",
        help="Poll only these public PyPI projects and share verified tools in the selected folder",
    )
    monitor.add_argument("folder", type=Path)
    monitor.add_argument("projects", nargs="+")
    monitor.add_argument("--budget", type=int, default=1)
    monitor.add_argument("--polls", type=int, default=1)
    monitor.add_argument("--interval", type=int, default=3600)
    monitor.add_argument(
        "--historical",
        action="store_true",
        help="Freeze and compare the prior release's published expectations",
    )
    monitor.add_argument(
        "--preserve", type=Path, help="Authorized local consumer test directory or ZIP"
    )
    args = parser.parse_args()
    if args.action == "watch":
        failed = False
        for outcome in watch(
            args.folder,
            args.projects,
            polls=args.polls,
            interval=args.interval,
            budget=args.budget,
            preserve=args.preserve,
            historical=args.historical,
        ):
            print(w.pack(outcome), flush=True)
            failed |= (
                outcome["state"] not in ("verified", "unchanged")
                or outcome.get("previous") == "unverified"
            )
        return int(failed)
    if args.action == "fetch":
        print(w.pack(fetch(args.project, args.folder)))
        return 0
    return run(args.folder, args.digest, args.library, args.preserve)


if __name__ == "__main__":
    raise SystemExit(main())
