"""Inspect a sealed local campaign or export one checked patch. No model or package execution."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from . import checkpoint, portfolio
from . import workshop as w
from .store import require


def check(folder, item, state):
    receipt = w.load(folder / "outcome.json")
    require(
        receipt["index"] == item["index"]
        and receipt["digest"] == item["digest"]
        and receipt["state"] == state
        and receipt["artifact"] == portfolio.artifact(folder),
        "changed outcome",
    )
    if receipt.get("study_history"):
        require(
            checkpoint.checksum(folder / "study.jsonl") == receipt["study_history"], "changed history"
        )
    if state != "verified":
        return None
    report = w.load(folder / "study.json")
    judgment = w.load(folder / "judgment.json")
    tool = w.load(folder / "verified.json")
    require(judgment["passed"] is True and tool == report["tool"], "incomplete acceptance")
    if report.get("mode") in ("simplify", "backport", "regression"):
        original = {
            k: v for k, v in report.items() if k not in ("packages", "checks", "mode", "precedent")
        }
        require(judgment["study"] == w.digest(original), "changed study")
        plan = w.load(folder / "plan.json")
        require(
            report["packages"]
            == [plan["files"][name]["sha256"] for name in ("prior.whl", "current.whl")]
            and report["checks"] == checkpoint.checksum(folder / "tests.zip"),
            "changed sources",
        )
        return tool["diff"]
    require(
        judgment["report"] == w.digest(report) and judgment["tool"] == w.digest(tool), "changed study"
    )
    return None


def work_log(folder):
    # Only recorded successful calls. Failed calls and independent judgment are not estimated.
    totals = {}
    with (folder / "study.jsonl").open("rb") as stream:
        for line in stream:
            row = json.loads(line)
            usage = totals.setdefault(row["kind"], dict(calls=0, seconds=0))
            usage["calls"] += 1
            usage["seconds"] += row["elapsed"]
            if row["kind"] == "model":
                for name in ("prompt_tokens", "completion_tokens"):
                    if name not in row["result"] or usage.get(name, 0) is None:
                        usage[name] = None
                    else:
                        usage[name] = usage.get(name, 0) + row["result"][name]
    return totals


def inspect(root, seal, *, export=None):
    material = w.load(root / "materials.json")
    protocol = w.load(root / "protocol.json")
    require(material["protocol"] == protocol and w.digest(material) == seal, "changed portfolio")
    overview = dict(
        mode=protocol["mode"], budget=protocol["budget"], engine=protocol["engine"], studies=[]
    )
    lock = root / "execution.sqlite"
    if lock.is_file():
        try:
            with closing(
                sqlite3.connect(lock.resolve().as_uri() + "?mode=ro", uri=True, timeout=0)
            ) as db:
                db.execute("SELECT count(*) FROM sqlite_master").fetchone()
        except sqlite3.OperationalError:
            require(not export, "run busy or unavailable")
            overview["active_or_locked"] = True
            return overview
    trace = root / "runtime.jsonl"
    if trace.exists():
        with trace.open("rb") as stream:
            for line in stream:
                overview["runtime"] = json.loads(line)
    allocation = root / "allocation.json"
    patch = None
    if allocation.exists():
        plan = w.load(allocation)
        require(
            plan["seal"] == seal and len(plan["selected"]) <= protocol["budget"], "changed allocation"
        )
        for item in plan["selected"]:
            i = item["index"]
            folder = root / str(i)
            capture = material["captures"][i]
            require(capture["index"] == i and capture["digest"] == item["digest"], "changed selection")
            summary = dict(index=i, package=protocol["projects"][i], state="pending")
            if (folder / "outcome.json").exists():
                result = w.load(folder / "outcome.json")
                state = result["state"]
                require(state in ("verified", "unverified"), "invalid state")
                diff = check(folder, item, state)
                summary.update(state=state, seconds=result["seconds"], receipt=w.digest(result))
                if result.get("study_history"):
                    summary["completed_study_calls"] = work_log(folder)
                if "finished" in result:
                    summary["seconds_from_collection"] = result["finished"] - protocol["started"]
                if (folder / "study.json").exists():
                    report = w.load(folder / "study.json")
                    if diff and protocol.get("precedent"):
                        if "history" not in protocol:
                            summary["independence"] = "historical provenance unavailable"
                        else:
                            from . import investigate, lineage

                            history = lineage.pinned(root, protocol)
                            raw = investigate.wheel(folder / "current.whl")
                            api = report["observations"][-1]["change"]["api"]
                            _, _, node = lineage.target(raw, investigate.index(raw)[api])
                            lineage.check(history, summary["package"], raw, node)
                            summary["independence"] = "no indexed match"
                    summary["stop"] = report["stop"]
                    summary["attempts"] = len(report.get("attempts", []))
                if (folder / "provider-stop.json").exists():
                    summary["stop"] = w.load(folder / "provider-stop.json")["reason"]
                if diff and export and export[0] == i:
                    require(report["mode"] + "-v1" == protocol["mode"], "mode mismatch")
                    portfolio.inspect(folder, capture, summary["package"], patch=protocol["mode"])
                    patch = diff
            elif (folder / "interrupted.json").exists():
                summary["state"] = "interrupted"
            elif (folder / "started.json").exists():
                summary["state"] = "receipt unknown"
            overview["studies"].append(summary)
    if export:
        require(patch, "no checked patch")
        with export[1].open("xb") as output:
            output.write(patch.encode())
    return overview


def engineering_review(root, seal, patch_hash, history_path):
    """Read the current unrejected engineering proposal. Never silently fall back to an older one."""
    from . import investigate, lineage

    plan = w.load(root / "plan.json")
    history = lineage.load(history_path)
    raw = investigate.wheel(root / "current.whl")
    require(
        w.digest(plan) == seal
        and w.digest(history) == plan["history"]
        and checkpoint.checksum(root / "current.whl") == plan["release"]["asset"]["sha256"],
        "changed sources",
    )
    study = next(
        (
            root / d
            for d in ("contract-review", "format-recovery", ".")
            if (root / d / "freeze.json").is_file()
        ),
        None,
    )
    require(study is not None, "missing frozen discovery")
    discovery = w.load(study / "discovery.json")
    frozen = w.load(study / "freeze.json")
    require(w.digest(discovery) == frozen["discovery"] and frozen["plan"] == seal, "changed discovery")
    dep = study / "dependency"
    chosen = next(
        (
            p
            for p in (dep / "composition/revision", dep / "composition", dep, study)
            if (p / "project.patch").is_file()
        ),
        None,
    )
    require(chosen and not (chosen / "rejected.json").exists(), "withdrawn or missing patch")
    verdict = w.load(chosen / "judgment.json")
    patch = chosen / "project.patch"
    require(
        checkpoint.checksum(patch) == patch_hash == verdict["patch"]
        and verdict["passed"] is True
        and verdict["source"] == plan["release"]["asset"]["sha256"]
        and verdict["before"] == verdict["restored"]
        and verdict["expected"] == verdict["after"]
        and verdict["before"][0] == discovery["failure"]["before"]
        and verdict["after"][0] == dict(value=discovery["failure"]["expected"])
        and verdict["after"][0] != verdict["before"][0],
        "inconsistent acceptance",
    )
    if chosen.name == "revision":
        protocol = w.load(chosen / "protocol.json")
        require(
            protocol["parent"] == w.digest(frozen)
            and protocol["rejected"] == checkpoint.checksum(chosen.parent / "rejected.json"),
            "changed rejection",
        )
        reserved = w.load(chosen / "reserved.json")
        pin = protocol["reserved"]
    else:
        reserved = w.load(study / "reserved.json")
        pin = frozen["reserved"]
    n = len(reserved["values"])
    require(
        w.digest(reserved) == pin and n >= 20 and verdict["expected"][-n:] == reserved["expected"],
        "changed holdout",
    )
    draft = w.load(chosen / "draft.json")["attempts"][-1]
    require(patch.read_bytes() == draft["diff"].encode(), "changed draft")
    api = discovery["api"]
    _, _, fn = lineage.target(raw, investigate.index(raw)[api])
    lineage.check(history, plan["release"]["project"], raw, fn)
    if chosen != study:
        import ast

        edit = (
            w.load((chosen.parent if chosen.name == "revision" else chosen) / "public.json")
            if chosen != dep
            else w.load(dep / "search.json")[-1]
        )
        require(
            patch.read_bytes().startswith(("--- a/" + edit["path"] + "\n").encode()), "wrong target"
        )
        source = dict(lineage.sources(raw))[edit["path"]]
        target = next(
            node
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.FunctionDef)
            and node.name == edit["function"]
            and node.lineno <= edit["line"] <= node.end_lineno
        )
        lineage.check(history, plan["release"]["project"], raw, target)
    lesson = None
    if chosen.name == "revision":
        rollback = w.load(chosen.parent / "rejected.json")
        failures = [
            i
            for i, (before, after) in enumerate(zip(rollback["before"], rollback["after"]))
            if before != after
        ]
        require(
            failures
            and rollback["patch"] == checkpoint.checksum(chosen.parent / "project.patch")
            and rollback["before"] == protocol["normal"]
            and rollback["normal"] == protocol["public"],
            "missing counterexample",
        )
        lesson = dict(
            stage=0,
            method="Probe each removed fragment in a matched and an unmatched context before simplifying a filter.",
            scope="A transformation has a separate public match locator and a positive control.",
            counterexample="Unconditional deletion of predicate terms changed a positive control.",
            failures=len(failures),
            proof=protocol["rejected"],
            rollback=verdict["source"],
            enabled=not (root / "PAUSE").exists(),
        )
    usage = dict(calls=0, seconds=0.0)
    for journal in root.rglob("*.jsonl"):
        if journal.name not in ("discovery.jsonl", "repair.jsonl"):
            continue
        with journal.open("rb") as stream:
            for line in stream:
                row = json.loads(line)
                if row["kind"] == "model":
                    usage["calls"] += 1
                    usage["seconds"] += row["elapsed"]
    return dict(
        lesson=lesson,
        package=plan["release"]["project"],
        version=plan["release"]["version"],
        api=api,
        patch=patch_hash,
        artifact=patch.relative_to(root).as_posix(),
        plan=seal,
        failure=discovery["failure"],
        after=verdict["after"][0],
        unseen=n,
        model=usage,
        review="pending",
        sent=False,
        adopted=False,
        receipt=w.digest([plan, frozen, verdict, patch_hash]),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--seal", required=True)
    parser.add_argument("--export", nargs=2, metavar=("INDEX", "NEW_PATCH_FILE"))
    args = parser.parse_args()
    export = (int(args.export[0]), Path(args.export[1])) if args.export else None
    print(json.dumps(inspect(args.folder, args.seal, export=export), indent=2))


if __name__ == "__main__":
    main()
