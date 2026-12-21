"""Freeze explicitly authorized public package releases before allocating local research."""

import argparse
import tarfile
import time
import zipfile
from pathlib import Path

from . import checkpoint, intake, investigate, published
from . import workshop as w


def save(path, data):
    with path.open("xb") as stream:
        stream.write(w.pack(data).encode())


def collect(root, projects, budget):
    names = list(dict.fromkeys(intake.normalize(p) for p in projects))
    if not 1 <= budget <= min(4, len(names)) or len(names) > 12:
        raise ValueError("choose 1 to 12 public projects and at most four studies")
    root.mkdir()
    protocol = dict(
        engine=checkpoint.engine(),
        projects=names,
        budget=budget,
        started=time.time(),
        mode="published-v1",
    )
    save(root / "protocol.json", protocol)
    captures = []
    for i, name in enumerate(names):
        if (root / "STOP").exists():
            raise ValueError("collection stopped")
        try:
            receipt = intake.fetch(name, root / str(i))
            captures.append(dict(index=i, **receipt))
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, tarfile.TarError) as exc:
            captures.append(dict(index=i, unavailable=type(exc).__name__))
    material = dict(protocol=protocol, captures=captures)
    save(root / "materials.json", material)
    return w.digest(material)


def inspect(folder, receipt, name):
    """Only metadata and static syntax. Never import a package from the host."""
    plan = w.load(folder / "plan.json")
    checks = investigate.wheel(folder / "tests.zip")
    if plan["project"] != name or w.digest([plan, intake.sha(checks)]) != receipt["digest"]:
        raise ValueError("changed study material")
    raw = []
    for asset in ("prior.whl", "current.whl", "source"):
        blob = investigate.wheel(folder / asset)
        if intake.sha(blob) != plan["files"][asset]["sha256"]:
            raise ValueError("changed release")
        raw.append(blob)
    try:
        before, after = map(investigate.index, raw[:2])
        suite = published.link(published.collect(checks), raw[1], after)
        queue = investigate.rank(before, after, suite)[:12]
    except (ValueError, RecursionError, zipfile.BadZipFile, NotImplementedError) as exc:
        return dict(opportunities=0, unsupported=type(exc).__name__)
    coverage = [item["checks"] for item in queue]
    # Prefer enough independent examples for a blind panel and a separate revision.
    # Count only the bounded search horizon of the actual research worker.
    score = (
        sum(n > 8 for n in coverage[:3]),
        sum(min(16, n) for n in coverage[:3]),
        min(6, len(queue)),
        -sum(map(len, raw)),
    )
    return dict(opportunities=len(queue), score=score)


def select(root, seal, excluded=None):
    material = w.load(root / "materials.json")
    protocol = material["protocol"]
    if (
        w.digest(material) != seal
        or protocol != w.load(root / "protocol.json")
        or protocol["engine"] != checkpoint.engine()
        or protocol["mode"] != "published-v1"
    ):
        raise ValueError("changed portfolio")
    candidates = []
    for i, capture in enumerate(material["captures"]):
        if capture["index"] != i:
            raise ValueError("changed portfolio order")
        if "unavailable" in capture:
            if excluded is not None:
                excluded.append(dict(index=i, reason=capture["unavailable"]))
            continue
        stats = inspect(root / str(i), capture, protocol["projects"][i])
        if stats["opportunities"]:
            candidates.append(dict(**capture, **stats))
        elif excluded is not None:
            excluded.append(dict(index=i, reason=stats.get("unsupported", "no supported change")))
    return sorted(candidates, key=lambda item: item["score"], reverse=True)[: protocol["budget"]]


def run(root, seal, prepare=None):
    if (root / "STOP").exists():
        return
    excluded = []
    plan = select(root, seal, excluded)
    if not plan:
        yield dict(state="no supported opportunity", excluded=excluded)
        return
    if (root / "allocation.json").exists():
        raise ValueError("already allocated; resume interrupted research by original digest")
    if not w.LocalModel.configured() or not intake.check_runtime()["ready"]:
        raise ValueError("local model and sandbox required")
    if prepare:
        prepare()
    save(
        root / "allocation.json", dict(seal=seal, selected=plan, excluded=excluded, started=time.time())
    )
    for item in plan:
        if (root / "STOP").exists():
            return
        folder = root / str(item["index"])
        start = time.time()
        status = intake.run(folder, item["digest"], root / "tools.sqlite")
        result = dict(
            index=item["index"],
            digest=item["digest"],
            seconds=time.time() - start,
            state="interrupted"
            if status == 75
            else "verified"
            if not status and (folder / "verified.json").is_file()
            else "unverified",
        )
        save(folder / "outcome.json", result)
        yield result
        if status == 75:
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("projects", nargs="+", help="Public PyPI package names to download")
    parser.add_argument("--budget", type=int, default=1)
    args = parser.parse_args()
    print(w.pack(dict(seal=collect(args.folder, args.projects, args.budget))))


if __name__ == "__main__":
    main()
