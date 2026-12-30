"""Opt-in, bounded release monitoring. Only the directory supplies names, never file URLs."""

import argparse
import concurrent.futures
import datetime
import io
import json
import re
import tarfile
from pathlib import Path, PurePosixPath

from . import field_intake, intake, isolated_release, lineage, project_pool, workshop
from .field_intake import save
from .store import require

# Small developer utilities with a realistic chance of running in the offline interpreter.
TOPICS = re.compile(
    r"toml|slug|csv|html|markup|markdown|unicode|yaml|format|path|word|pretty|ordered|"
    r"iter|plural|version|pluralize|roman|sort|unit|math|matrix|colour|color|calendar|"
    r"excel|time|table|interval|tzdata|number|date|diff|graph|duration|text|parse|"
    r"normaliz|docstring|packaging|typing|shape|inflect|string|space|latex|split|"
    r"charset|wheel|semver|dict|natural|transliter|width|measure|human|quantity",
    re.I,
)
OMIT = re.compile(
    r"test|django|cloud|google|azure|aws|airflow|boto|spark|torch|fastapi|flask|http|"
    r"sql|auth|password|security|encrypt|crypto|token|jwt|scrap|scan|attack|pentest|"
    r"exploit|malware|biolog|gene|genom|medic|clinical|bio-|server|network|^types-",
    re.I,
)


def projects(data, history):
    seen = set(history["names"])
    for row in json.loads(data)["rows"]:
        name = row["project"]
        if (
            re.fullmatch("[a-zA-Z][a-zA-Z0-9._-]{1,62}", name)
            and TOPICS.search(name)
            and not OMIT.search(name)
            and not lineage.aliases(name) & seen
        ):
            seen.update(lineage.aliases(name))
            yield name


def stable_pair(meta, name, history):
    info = meta["info"]
    require(lineage.aliases(info["name"]) & lineage.aliases(name), "identity")
    require(
        any("OSI Approved" in s for s in info.get("classifiers", []))
        or info.get("license_expression")
        in ("MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause", "ISC"),
        "license",
    )
    repos = {
        m.lower().removesuffix(".git")
        for url in (info.get("project_urls") or {}).values()
        for m in re.findall(r"https://github\.com/([\w.-]+/[\w.-]+)", url)
    }
    require(len(repos) == 1, "origin")
    repo = repos.pop()
    lineage.check(history, name, relatives=[repo])
    require(not any("extra" not in dep for dep in info.get("requires_dist") or ()), "dependencies")
    versions = []
    for version, files in meta["releases"].items():
        if not re.fullmatch(r"\d{1,8}(?:\.\d{1,8}){1,3}", version):
            continue
        if any(not f["yanked"] for f in files):
            versions.append((tuple(map(int, version.split("."))), version))
    require(len(versions) >= 2, "versions")
    versions.sort()
    pair = [v for _, v in versions[-2:]]
    require(
        pair[-1] == info["version"] and pair[0].split(".")[0] == pair[1].split(".")[0],
        "major or prerelease",
    )
    files = {}
    for key, version in zip(("old", "new"), pair, strict=True):
        assets = [x for x in meta["releases"][version] if not x["yanked"] and 0 < x["size"] <= 900000]
        for suffix, endings in (
            ("wheel", ("-py3-none-any.whl", "-py2.py3-none-any.whl")),
            ("source", (".tar.gz",)),
        ):
            matches = [x for x in assets if x["filename"].endswith(endings)]
            require(len(matches) == 1, "no unique bounded asset")
            item = matches[0]
            require(
                re.fullmatch(
                    r"https://files\.pythonhosted\.org/packages/[a-zA-Z0-9./_+%-]+", item["url"]
                )
                and re.fullmatch(r"[\w.+-]+", item["filename"]),
                "asset URL",
            )
            files[key + "_" + suffix] = dict(
                url=item["url"],
                filename=item["filename"],
                size=item["size"],
                sha256=item["digests"]["sha256"],
                published=item["upload_time_iso_8601"],
            )
    return dict(
        project=name,
        repo=repo,
        versions=pair,
        files=files,
        license=info.get("license_expression")
        or [s for s in info["classifiers"] if "OSI Approved" in s],
    )


def tests(raw):
    """Preserve the test tree and its fixtures. Never extract an archive on the host."""
    result = {}
    size = 0
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r|gz") as package:
        for i, entry in enumerate(package):
            size += entry.size
            require(i < 3000 and size < 14_000_000, "archive budget")
            path = PurePosixPath(entry.name)
            parts = path.parts[1:]
            if (
                not parts
                or not entry.isfile()
                or path.is_absolute()
                or ".." in parts
                or not re.fullmatch(r"[A-Za-z0-9_./+ -]+", entry.name)
            ):
                continue
            if not (
                {"tests", "test"} & set(parts)
                or re.fullmatch(r"(test.*|.*_test|conftest)\.py", parts[-1])
            ):
                continue
            key = "/".join(parts)
            require(key not in result and entry.size < 800000, "ambiguous or large fixture")
            result[key] = package.extractfile(entry).read()
    require(sum(map(len, result.values())) < 2_000_000, "test budget")
    return result


def read_asset(folder, record):
    require(re.fullmatch("[a-f0-9]{64}", record["sha256"]), "asset digest")
    content = (folder / record["sha256"]).read_bytes()
    require(intake.sha(content) == record["sha256"] and len(content) == record["size"], "changed asset")
    return content


def inspect_project(name, root, history, known):
    url = f"https://pypi.org/pypi/{name}/json"
    record = dict(project=name, index=url)
    try:
        require(not (root / "STOP").exists(), "stopped")
        raw = intake.download(url)
        info = json.loads(raw)
        record.update(index_sha256=intake.sha(raw), current=info["info"]["version"])
        pair = stable_pair(info, name, history)
        stamp = workshop.digest(pair["files"])
        if known.get(name) == stamp:
            return dict(record, status="unchanged", stamp=stamp)
        record.update(pair)
        record["stamp"] = stamp
        folder = root / "objects"
        material = {}
        for tag in ("old_source", "new_source", "old_wheel", "new_wheel"):
            asset = pair["files"][tag]
            require(not (root / "STOP").exists(), "stopped")
            content = intake.download(asset["url"])
            require(intake.sha(content) == asset["sha256"] and len(content) == asset["size"], "digest")
            if tag.endswith("source"):
                tree = tests(content)
                require(any(k.endswith(".py") for k in tree), "no test tree")
                if tag == "old_source":
                    old = tree
                else:
                    changes = [k for k, v in tree.items() if k.endswith(".py") and old.get(k) != v]
                    require(changes, "unchanged tests")
                    record["changed_tests"] = sorted(changes)
            else:
                isolated_release.archive(content)
                lineage.check(history, name, content, relatives=[pair["repo"]])
            material[asset["sha256"]] = content
        for hash_id, data in material.items():
            try:
                with (folder / hash_id).open("xb") as fp:
                    fp.write(data)
            except FileExistsError:
                require(intake.sha((folder / hash_id).read_bytes()) == hash_id, "changed stored asset")
        return dict(record, status="candidate", stamp=stamp)
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        tarfile.TarError,
        EOFError,
        RecursionError,
    ) as error:
        if str(error) not in ("no test tree", "unchanged tests"):
            record.pop("stamp", None)
        return dict(
            record,
            status="excluded",
            why=str(error)[:118] if type(error) is ValueError else type(error).__name__,
        )


def watch(root, exclusions, limit):
    require(1 <= limit <= 160, "watch budget")
    root.mkdir(parents=True, exist_ok=True)
    (root / "objects").mkdir(exist_ok=True)
    history = (
        project_pool.merge(exclusions)
        if exclusions
        else dict(names=[], archives=[], shapes=[], small=[], unresolved=[])
    )
    clock = datetime.datetime.now(datetime.timezone.utc)
    prior = {}
    for file in sorted(root.glob("watch-*.json")):
        for row in workshop.load(file)["results"]:
            if row.get("stamp"):
                prior[row["project"]] = row["stamp"]
    data = intake.download(field_intake.POPULAR)
    # Already selected projects keep a slot even when directory popularity changes.
    tracked = []
    for file in sorted((root / "proposals").glob("*/report.json")):
        project = workshop.load(file)["project"]
        if (
            re.fullmatch(r"[a-zA-Z][a-zA-Z0-9._-]{1,62}", project)
            and TOPICS.search(project)
            and not OMIT.search(project)
            and not lineage.aliases(project).intersection(history["names"])
        ):
            tracked.append(project)
    names = list(dict.fromkeys([*tracked, *projects(data, history)]))[:limit]
    protocol = dict(
        at=clock.isoformat(),
        directory=field_intake.POPULAR,
        directory_sha256=intake.sha(data),
        history=workshop.digest(history),
        known=len(history["names"]),
        unresolved=len(history["unresolved"]),
        names=names,
        limit=limit,
    )
    stamp = clock.strftime("%Y%m%dT%H%M%S%fZ")
    save(root / f"scope-{stamp}.json", protocol)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda name: inspect_project(name, root, history, prior), names))
    seen = set()
    for row in rows:
        if row["status"] == "candidate":
            if row["repo"] in seen:
                row.update(status="excluded", why="same origin")
            seen.add(row["repo"])
    out = root / f"watch-{stamp}.json"
    save(out, dict(**protocol, results=rows))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--exclude", type=Path, action="append", default=[])
    parser.add_argument("--limit", type=int, default=25)
    args = parser.parse_args(argv)
    out = watch(args.folder, args.exclude, args.limit)
    rows = workshop.load(out)["results"]
    print(
        json.dumps(
            dict(snapshot=out.name, review=[x["project"] for x in rows if x["status"] == "candidate"])
        )
    )


if __name__ == "__main__":
    main()
