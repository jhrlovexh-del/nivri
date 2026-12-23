"""Explicit public collection for isolated maintenance studies. Never import a target."""

import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import intake, isolated_release, lineage, workshop
from .store import require

DIRECTORY = "https://raw.githubusercontent.com/vinta/awesome-python/master/README.md"
TOPICS = {
    "Files",
    "Command-line Interface Development",
    "Command-line Tools",
    "Configuration",
    "Internationalization",
    "Job Scheduler",
    "Text Processing",
    "Specific Formats Processing",
    "General-Purpose Machine Learning",
    "HTML Manipulation",
    "File Format Processing",
    "File Manipulation",
    "Built-in Classes Enhancement",
    "Functional Programming",
    "Date and Time",
    "Configuration Files",
    "Logging",
    "Documentation",
    "Testing",
    "Template Engines",
    "Serialization",
    "Geolocation",
    "Data Validation",
    "Algorithms and Design Patterns",
    "Static Site Generators",
    "Job Schedulers",
    "Natural Language Processing",
    "Data Visualization",
    "Image Processing",
}


def save(path, data):
    with path.open("x", encoding="utf-8") as handle:
        handle.write(workshop.pack(data))


def candidates(text, history):
    topic = ""
    seen = set(history["names"])
    for line in text.splitlines():
        if line.startswith(("## ", "### ")):
            topic = line.lstrip("# ").strip()
        if topic not in TOPICS:
            continue
        match = re.search(r"\[([a-zA-Z0-9_.-]+)\]\(https://github.com/([\w.-]+/[\w.-]+)/?\)", line)
        if not match:
            continue
        name, repo = match.groups()
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{1,48}", name):
            continue
        names = lineage.aliases(repo) | lineage.aliases(name)
        if names & seen:
            continue
        seen.update(names)
        yield dict(project=name, repo=repo, topic=topic)


POPULAR = "https://hugovk.dev/top-pypi-packages/top-pypi-packages-30-days.min.json"


def listings(data, history):
    seen = set(history["names"])
    for item in json.loads(data)["rows"]:
        name = item["project"]
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{1,48}", name):
            continue
        if not re.search(
            "text|format|slug|table|doc|html|yaml|json|csv|toml|markdown|color|console|terminal|unicode|emoji|word|template|print|typeset|roman|plural|inflect|translit|humanize|translat|typograph|pretty|ascii|latex|wrap|config|calendar|datetime|font|sphinx|render|rst-|click-|rich-",
            name,
            re.I,
        ):
            continue
        if re.search(
            "password|crypto|jwt|auth|token|secure|attack|exploit|pentest|malware|medic|genome|bio-|clinical|django|cloud|aws-|azure|google-|alibaba|tencent",
            name,
            re.I,
        ):
            continue
        if lineage.aliases(name) & seen:
            continue
        seen.update(lineage.aliases(name))
        yield dict(project=name, repo="", topic="public Python utilities")


def fetch(row, history, root):
    try:
        require(not (root / "STOP").exists() and not (root.parent / "STOP").exists(), "stopped")
        url = "https://pypi.org/pypi/" + row["project"] + "/json"
        meta = json.loads(intake.download(url))
        info = meta["info"]
        if not row["repo"]:
            repos = {
                match.lower().removesuffix(".git")
                for v in (info.get("project_urls") or {}).values()
                for match in re.findall(r"https://github.com/([a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+)", v)
            }
            require(len(repos) == 1, "ambiguous upstream")
            row = dict(row, repo=repos.pop())
        version = info["version"]
        require(re.fullmatch(r"\d+(\.\d+){1,3}", version), "unsupported version")
        require(
            any("OSI Approved" in v for v in info["classifiers"])
            or re.fullmatch(
                r"(MIT|Apache-2.0|BSD-[23]-Clause|ISC)", info.get("license_expression") or ""
            ),
            "license review",
        )
        assets = [
            a
            for a in meta["urls"]
            if a["filename"].endswith(("-py3-none-any.whl", "-py2.py3-none-any.whl"))
            and not a["yanked"]
            and 0 < a["size"] <= 480000
        ]
        require(len(assets) == 1, "no single bounded pure wheel")
        a = assets[0]
        require(
            re.fullmatch(r"[\w.+-]+\.whl", a["filename"])
            and re.fullmatch(r"https://files\.pythonhosted\.org/packages/[A-Za-z0-9./_+%-]+", a["url"]),
            "unsupported asset",
        )
        if (root / "STOP").exists() or (root.parent / "STOP").exists():
            raise ValueError("stopped")
        data = intake.download(a["url"])
        key = intake.sha(data)
        require(len(data) == a["size"] and key == a["digests"]["sha256"], "digest mismatch")
        isolated_release.archive(data)
        lineage.check(history, row["project"], raw=data, relatives=[row["repo"]])
        require(row["repo"].lower() in lineage.identities(data), "origin mismatch")
        with (root / (key + ".whl")).open("xb") as f:
            f.write(data)
        return dict(
            row,
            sha256=key,
            version=version,
            filename=a["filename"],
            url=a["url"],
            metadata=url,
            requires=bool([r for r in info.get("requires_dist") or [] if "extra ==" not in r]),
        )
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RecursionError,
        isolated_release.zipfile.BadZipFile,
    ) as exc:
        return dict(row, skip=str(exc)[:80] if type(exc) is ValueError else type(exc).__name__)


def collect(root, previous, limit, directory=DIRECTORY):
    require(1 <= limit <= 160, "collection budget")
    root.mkdir()
    if previous.is_file():
        history = lineage.load(previous)
        prior = set(history["names"])
        for row in workshop.load(previous.with_name("pool.json")):
            prior.update(lineage.aliases(row["repo"]) | lineage.aliases(row["project"]))
        extra = lineage.build(previous.parent)
        for name in ("archives", "shapes", "small", "unresolved"):
            history[name] = sorted(set(history[name]) | set(extra[name]))
        history["names"] = sorted(prior | set(extra["names"]))
    else:
        history = lineage.build(previous)
    save(root / "history.json", history)
    index = intake.download(directory)
    stream = listings(index, history) if directory == POPULAR else candidates(index.decode(), history)
    rows = sorted(stream, key=workshop.digest)[:limit]
    save(
        root / "collection.json",
        dict(url=directory, sha256=intake.sha(index), rows=rows, history=workshop.digest(history)),
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        reports = list(pool.map(lambda r: fetch(r, history, root), rows))
    save(root / "pool.json", reports)
    print("considered", len(rows), "eligible", sum("sha256" in r for r in reports))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--revision")
    opts = parser.parse_args()
    if opts.revision:
        require(re.fullmatch("[a-f0-9]{40}", opts.revision), "full directory commit")
    collect(
        opts.root, opts.previous, opts.limit, DIRECTORY.replace("master", opts.revision or "master")
    )
