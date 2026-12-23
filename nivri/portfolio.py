"""Freeze explicitly authorized public package releases before allocating local research."""

import argparse
import sqlite3
import tarfile
import time
import zipfile
from contextlib import closing
from pathlib import Path

from . import checkpoint, intake, investigate, published, readiness
from . import workshop as w


def save(path, data):
    with path.open("xb") as stream:
        stream.write(w.pack(data).encode())


def collect(
    root,
    projects,
    budget,
    *,
    backport=False,
    simplify=False,
    regression=False,
    project_binding=None,
    github=False,
    precedent=None,
    history=None,
):
    fetch = intake.fetch
    if github:
        from . import public_source

        if not regression or backport or simplify:
            raise ValueError("single revisions support regression tests only")
        names = list(dict.fromkeys(projects))
        repos = [public_source.scope(p)[0].lower() for p in names]
        if len(set(repos)) != len(repos) or len(repos) > 4:
            raise ValueError("one directory per repository, up to four repositories")
        fetch = public_source.fetch
    else:
        names = list(dict.fromkeys(intake.normalize(p) for p in projects))
    if not 1 <= budget <= min(4, len(names)) or len(names) > 12:
        raise ValueError("choose 1 to 12 public projects and at most four studies")
    protocol = dict(
        engine=checkpoint.engine(),
        projects=names,
        budget=budget,
        started=time.time(),
        mode="regression-v1"
        if regression
        else "simplify-v1"
        if simplify
        else "backport-v1"
        if backport
        else "published-v1",
    )
    if github:
        protocol["source"] = "github"
    if project_binding:
        protocol["project_binding"] = project_binding
    if precedent:
        from .patch_lessons import transfer

        if not regression or github:
            raise ValueError("transfer requires release regression mode")
        source, seal, index, receipt = precedent
        if not history or not history.get("archives"):
            raise ValueError("transfer requires local provenance")
        protocol["history"] = w.digest(history)
        protocol["precedent"] = transfer(
            Path(source), seal, int(index), receipt, names, history=history
        )
    root.mkdir()
    if precedent:
        save(root / "history.json", history)
    save(root / "protocol.json", protocol)
    captures = []
    for i, name in enumerate(names):
        if (root / "STOP").exists():
            raise ValueError("collection stopped")
        try:
            receipt = fetch(name, root / str(i))
            captures.append(dict(index=i, **receipt))
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile, tarfile.TarError) as exc:
            captures.append(dict(index=i, unavailable=type(exc).__name__))
    material = dict(protocol=protocol, captures=captures)
    save(root / "materials.json", material)
    return w.digest(material)


def inspect(folder, receipt, name, *, patch="published-v1"):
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
        if patch == "regression-v1":
            from . import regression_study

            options = regression_study.targets(raw[1], checks, raw[0])
            return dict(opportunities=len(options), score=[len(options), -len(raw[1])])
        if patch != "published-v1":
            from itertools import islice

            from . import backport

            options = list(
                islice(backport.targets(raw[:2], checks, simplify=patch == "simplify-v1"), 6)
            )
            return dict(
                opportunities=len(options),
                score=[max((len(t[4]) for t in options), default=0), len(options)],
            )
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
    return dict(opportunities=len(queue), score=list(score))


def select(root, seal, excluded=None):
    material = w.load(root / "materials.json")
    protocol = material["protocol"]
    if (
        w.digest(material) != seal
        or protocol != w.load(root / "protocol.json")
        or protocol["engine"] != checkpoint.engine()
        or protocol["mode"] not in ("published-v1", "backport-v1", "simplify-v1", "regression-v1")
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
        if protocol.get("precedent"):
            from . import lineage

            history = lineage.pinned(root, protocol)
            try:
                for asset in ("prior.whl", "current.whl"):
                    lineage.check(
                        history, protocol["projects"][i], investigate.wheel(root / str(i) / asset)
                    )
            except ValueError as exc:
                if excluded is not None:
                    excluded.append(dict(index=i, reason=str(exc)))
                continue
        stats = inspect(root / str(i), capture, protocol["projects"][i], patch=protocol["mode"])
        if stats["opportunities"]:
            candidates.append(dict(**capture, **stats))
        elif excluded is not None:
            excluded.append(dict(index=i, reason=stats.get("unsupported", "no supported change")))
    return sorted(candidates, key=lambda item: item["score"], reverse=True)[: protocol["budget"]]


def run(root, seal, prepare=None, *, inspect_runtime=None, resume=False, identity=None, project=None):
    # A process-owned lock is released even when the launcher is killed.
    with closing(sqlite3.connect(root / "execution.sqlite", timeout=0)) as db:
        try:
            db.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            raise ValueError("portfolio busy or unavailable") from exc
        from . import project_research

        bound = w.load(root / "protocol.json").get("project_binding")
        if bound != (project_research.binding(*project) if project else None):
            raise ValueError("different project or owner")
        for result in _run(root, seal, prepare, inspect_runtime, resume, identity):
            if project and result["state"] in ("verified", "unverified"):
                result = dict(result, project=project_research.attach(*project, root, seal, result))
            yield result


def _run(root, seal, prepare, inspect_runtime, resume, identity):
    if (root / "STOP").exists():
        yield dict(state="stopped")
        return
    excluded = []
    patch = w.load(root / "protocol.json")["mode"]
    plan = select(root, seal, excluded)
    if not plan:
        yield dict(state="no supported opportunity", excluded=excluded)
        return
    allocation = root / "allocation.json"
    allocated = allocation.exists()
    if allocated and not resume:
        raise ValueError("already allocated; use --resume")
    expected = dict(seal=seal, selected=plan, excluded=excluded)
    if allocated:
        original = w.load(allocation)
        if any(original[k] != v for k, v in expected.items()):
            raise ValueError("changed allocation")

    from .delivery import check

    pending = []
    for item in plan:
        folder = root / str(item["index"])
        claimed = folder / "started.json"
        if claimed.exists():
            claim = w.load(claimed)
            if (
                not allocated
                or claim.get("seal") != seal
                or claim.get("digest") != item["digest"]
                or claim.get("allocation") != w.digest(original)
            ):
                raise ValueError("changed claim")
        finished = folder / "outcome.json"
        if finished.exists():
            result = w.load(finished)
            if not claimed.exists() or result["state"] not in ("verified", "unverified"):
                raise ValueError("changed outcome")
            check(folder, item, result["state"])
            yield result
            continue
        incident = folder / "interrupted.json"
        if incident.exists():
            if not allocated or not claimed.exists():
                raise ValueError("missing original claim")
            previous = w.load(incident)
            if previous["journal"] != checkpoint.checksum(folder / "study.jsonl"):
                raise ValueError("changed checkpoint")
            if (folder / f"resume-{previous['attempt'] + 1}.json").exists():
                yield dict(state="receipt unknown", index=item["index"])
                return
        elif claimed.exists() or any(
            (folder / name).exists()
            for name in ("study.jsonl", "study.json", "judgment.json", "verified.json")
        ):
            yield dict(state="receipt unknown", index=item["index"])
            return
        pending.append((item, folder, incident.exists()))
    if not pending:
        return
    binding = None

    def bind():
        nonlocal binding
        binding = identity() if identity else None
        return not allocated or original["runtime"] == binding

    result = readiness.probe(root, prepare, inspect_runtime, bind)
    if result["state"] != "ready":
        yield result
        return
    if not allocated:
        original = dict(**expected, runtime=binding, started=time.time())
        save(allocation, original)
    for item, folder, recover in pending:
        if (root / "STOP").exists():
            yield dict(state="stopped")
            return
        start = time.time()
        if not recover:
            save(
                folder / "started.json",
                dict(seal=seal, digest=item["digest"], started=start, allocation=w.digest(original)),
            )
        if patch != "published-v1":
            from . import patch_lessons

            previous = [t["index"] for t in plan[: plan.index(item)]]
            lesson = patch_lessons.prepare(root, folder, previous, patch.removesuffix("-v1"), recover)
            status = intake.run(
                folder,
                item["digest"],
                resume=recover,
                backport=patch == "backport-v1",
                simplify=patch == "simplify-v1",
                regression=patch == "regression-v1",
                lesson=lesson,
            )
        else:
            status = intake.run(folder, item["digest"], root / "tools.sqlite", resume=recover)
        result = dict(
            index=item["index"],
            digest=item["digest"],
            seconds=time.time() - start,
            finished=time.time(),
            study_history=checkpoint.checksum(folder / "study.jsonl")
            if (folder / "study.jsonl").is_file()
            else None,
            state="interrupted"
            if status == 75
            else "verified"
            if not status and (folder / "verified.json").is_file()
            else "unverified",
        )
        if status == 75:
            readiness.record(root, **result)
            yield result
            return
        save(folder / "outcome.json", dict(**result, artifact=artifact(folder)))
        check(folder, item, result["state"])
        yield result


def artifact(folder):
    return {
        name: checkpoint.checksum(folder / name)
        for name in (
            "study.json",
            "judgment.json",
            "verified.json",
            "provider-stop.json",
            "lesson.json",
        )
        if (folder / name).is_file()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("projects", nargs="+", help="Public PyPI package names to download")
    parser.add_argument(
        "--github", action="store_true", help="Public owner/repo@commit:directory with --regression"
    )
    parser.add_argument("--budget", type=int, default=1)
    edits = parser.add_mutually_exclusive_group()
    edits.add_argument("--regression", action="store_true")
    edits.add_argument(
        "--simplify", action="store_true", help="Reduce branching while preserving current behavior"
    )
    edits.add_argument(
        "--backport",
        action="store_true",
        help="Draft an offline compatibility patch for the earlier release",
    )
    parser.add_argument("--project", help="Bind to an existing local workbench project")
    parser.add_argument("--history", type=Path)
    parser.add_argument("--precedent", nargs=4, metavar=("SOURCE", "SEAL", "INDEX", "RECEIPT"))
    args = parser.parse_args()
    from . import lineage

    binding = None
    if args.project:
        from .cli import home
        from .project_research import binding as bind_project

        binding = bind_project(home() / "personal.sqlite3", args.project)
    print(
        w.pack(
            dict(
                seal=collect(
                    args.folder,
                    args.projects,
                    args.budget,
                    backport=args.backport,
                    simplify=args.simplify,
                    regression=args.regression,
                    github=args.github,
                    precedent=args.precedent,
                    history=lineage.load(args.history) if args.history else None,
                    project_binding=binding,
                )
            )
        )
    )


if __name__ == "__main__":
    main()
