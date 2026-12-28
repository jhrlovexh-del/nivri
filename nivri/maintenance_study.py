"""Run a frozen maintenance comparison on a public queue with explicitly allowed local models."""

import argparse
import ast
import difflib
import re
import time
import warnings
from pathlib import Path

from . import (
    checkpoint,
    field_checks,
    field_synthesis,
    field_team,
    intake,
    isolated_release,
    lineage,
    workshop,
)
from .field_intake import save
from .store import require

ARMS = ("ordinary", "scheduled", "tools", "transfer")


def scope(raw, item, history):
    row = item["release"]
    require(intake.sha(raw) == row["sha256"], "changed input")
    lineage.check(history, row["project"], raw=raw, relatives=[row["repo"]])
    files = isolated_release.archive(raw)
    observations = item["diagnosis"]
    require(0 < observations["failures"] == len(observations["examples"]) <= 4, "file budget")
    jobs = []
    for path, line, diagnostic in observations["examples"]:
        require(field_checks.implementation(path) and line, "not implementation")
        source = files[path].decode("utf8")
        require(len(source) <= 160000, "source limit")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(source)
            container = [
                n
                for n in ast.walk(tree)
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                and n.lineno <= line <= n.end_lineno
            ]
            if container:
                for node in container:
                    lineage.check(history, row["project"], node=node)
        text = source.splitlines()[line - 1]
        require(len(text) <= 640, "line budget")
        jobs.append(
            dict(
                path=path,
                line=line,
                issue=dict(diagnostic=diagnostic, source_line=text),
                unit=intake.sha(files[path]),
                scope="function" if container else "module",
            )
        )
    return jobs


def allowed(root):
    require(not (root / "STOP").exists() and not (root.parent / "STOP").exists(), "stopped")


def acceptable(before, after, restored):
    return (
        before["installed"]
        and after["installed"]
        and before == restored
        and before["failures"] > 0
        and after["failures"] == 0
        and before["files"] == after["files"] > 0
        and before["tree"] == after["tree"]
        and before["source"] != after["source"]
    )


def experiment(db, roster, root, folder, raw, row, jobs, arm, lesson, tools_first=False):
    files = isolated_release.archive(raw)
    learned = lesson.get("methods", {}) if arm == "transfer" else {}
    scores = lesson.get("seats", {}) if arm == "transfer" else {}
    assignments = field_team.assign(roster, scores)
    before = field_checks.inspect(raw, row["filename"])
    save(folder / "original.json", before)
    require(before["failures"] == len(jobs), "not reproduced")
    allowed(root)
    replies = (
        []
        if arm == "tools" or tools_first
        else field_team.dispatch(db, assignments, jobs[0]["issue"], folder, arm != "ordinary")
    )
    edits = {}
    programs = []
    diff = []
    for i, job in enumerate(jobs):
        allowed(root)
        path = job["path"]
        old = files[path].decode()
        new, plan = field_synthesis.synthesize(
            old, replies if not i else [], learned, 96 if tools_first and not replies else 128
        )
        if tools_first and not replies and plan.get("blocked"):
            save(folder / f"fallback-{i}.json", plan)
            allowed(root)
            replies = field_team.dispatch(db, assignments, job["issue"], folder, True)
            consumed = plan["trials"]
            new, plan = field_synthesis.synthesize(old, replies, {}, 128 - consumed)
            plan["trials"] += consumed
            plan["before_dispatch"] = consumed
        programs.append(plan)
        save(folder / f"search-{i}.json", plan)
        require(new != old and not plan.get("blocked"), "no accepted candidate")
        edits[path] = new.encode()
        diff.extend(
            difflib.unified_diff(old.splitlines(True), new.splitlines(True), "a/" + path, "b/" + path)
        )
    filename, wheel = isolated_release.build(raw, edits, row["version"])
    allowed(root)
    revised = field_checks.inspect(wheel, filename)
    save(folder / "candidate.json", revised)
    allowed(root)
    restored = field_checks.inspect(raw, row["filename"])
    save(folder / "rollback.json", restored)
    require(acceptable(before, revised, restored), "installation gate failed")
    (folder / filename).write_bytes(wheel)
    (folder / "change.diff").write_bytes("".join(diff).encode())
    steps = [step for plan in programs for step in plan["steps"]]
    receipts = [r["reply"] for r in replies]
    return dict(
        accepted=True,
        wheel=filename,
        sha256=intake.sha(wheel),
        steps=len(steps),
        trials=sum(x["trials"] for x in programs),
        methods=[s["method"] for s in steps],
        contributions=[a["key"] for a in assignments if any(s["seat"] == a["seat"] for s in steps)],
        requests=len(receipts),
        responses=sum("text" in r for r in receipts),
        completion_tokens=[r.get("completion_tokens") for r in receipts],
        duplicate_replies=len(receipts) == 2
        and "text" in receipts[0]
        and receipts[0]["text"] == receipts[1].get("text"),
    )


def learn(outcome, row, jobs):
    return dict(
        version=1,
        project=row["project"],
        repo=row["repo"],
        archive=row["sha256"],
        units=[j["unit"] for j in jobs],
        evidence=workshop.digest(outcome),
        methods={m: outcome["methods"].count(m) for m in set(outcome["methods"])},
        seats={k: 1 for k in outcome["contributions"]},
        diagnostic=jobs[0]["issue"]["diagnostic"].split(":")[0][:20],
        condition="same diagnostic family, rerun semantic and install checks",
    )


def verify_lesson(prior):
    item = workshop.load(prior / "input.json")
    source = workshop.load(prior / "scheduled" / "result.json")
    decision = workshop.load(prior / "decision.json")
    require(
        source["accepted"]
        and re.fullmatch(r"[\w.+-]+\.whl", source["wheel"])
        and checkpoint.checksum(prior / "scheduled" / source["wheel"]) == source["sha256"],
        "changed lesson artifact",
    )
    lesson = workshop.load(prior / "lesson.json")
    require(learn(source, item["release"], decision["jobs"]) == lesson, "changed lesson")
    return lesson


def study(pool, scan, root, db, keys, prior, limit, policy=None):
    root.mkdir()
    roster = field_team.select(db, keys)
    history = lineage.load(pool / "history.json")
    frozen = workshop.load(scan / "protocol.json")
    rows = workshop.load(pool / "pool.json")
    require(
        workshop.digest(history) == frozen["history"]
        and workshop.digest(rows) == frozen["index"]
        and frozen["image"] == workshop.IMAGE,
        "changed study inputs",
    )
    queue = workshop.load(scan / "queue.json")
    lesson = verify_lesson(prior) if prior else {}
    require(
        queue
        == [
            dict(release=r, diagnosis=obs)
            for r in rows
            if "sha256" in r
            and (obs := workshop.load(scan / (r["sha256"] + ".json"))).get("failures")
            and all(field_checks.implementation(e[0]) for e in obs["examples"])
        ],
        "queue mismatch",
    )
    save(
        root / "protocol.json",
        dict(
            engine=checkpoint.engine(),
            cohort=workshop.digest(queue),
            source=frozen,
            started=time.time(),
            roster=roster,
            prior=lesson,
            routing=policy,
            arms=ARMS,
            limit=limit,
            budget=dict(
                max_requests_per_arm=2, paid=0, external=0, trials_per_file=128, edits_per_file=24
            ),
            comparison="Elapsed to accepted installed artifact and clean reinstall; no credit for missing runs. One machine. Common discovery and human overhead separate.",
        ),
    )
    report = []
    seen = set()
    for index, item in enumerate(queue[:limit]):
        allowed(root)
        row = item["release"]
        require(
            row in rows and item["diagnosis"] == workshop.load(scan / (row["sha256"] + ".json")),
            "changed diagnosis",
        )
        require(re.fullmatch("[0-9a-f]{64}", row["sha256"]), "invalid hash")
        raw = (pool / (row["sha256"] + ".whl")).read_bytes()
        case = root / str(index)
        case.mkdir()
        save(case / "input.json", item)
        try:
            jobs = scope(raw, item, history)
            require(not lineage.identities(raw) & seen, "overlapping source")
            seen.update(lineage.identities(raw))
        except (ValueError, SyntaxError, RecursionError) as exc:
            report.append(dict(project=row["project"], blocked=str(exc)[:120]))
            save(case / "blocked.json", report[-1])
            continue
        use = bool(
            lesson
            and lesson["repo"] != row["repo"]
            and lesson["project"] != row["project"]
            and not set(lesson["units"]).intersection(j["unit"] for j in jobs)
            and jobs[0]["issue"]["diagnostic"].startswith(lesson["diagnostic"])
        )
        tools_first = bool(
            use
            and policy
            and policy["tools_first"]
            and row["sha256"] not in policy["archives"]
            and all(j["issue"]["diagnostic"].startswith(policy["family"]) for j in jobs)
        )
        arms = list(ARMS if use else ARMS[:3])
        shift = (index + int(row["sha256"][:8], 16)) % len(arms)
        arms = arms[shift:] + arms[:shift]
        save(
            case / "decision.json",
            dict(
                jobs=jobs, order=arms, use=use, lesson=workshop.digest(lesson), tools_first=tools_first
            ),
        )
        result = {}
        for arm in arms:
            allowed(root)
            folder = case / arm
            folder.mkdir()
            start = time.monotonic()
            try:
                outcome = experiment(
                    db,
                    roster,
                    root,
                    folder,
                    raw,
                    row,
                    jobs,
                    arm,
                    lesson,
                    tools_first and arm == "transfer",
                )
            except (ValueError, RuntimeError, TimeoutError) as exc:
                outcome = dict(accepted=False, why=str(exc)[:150])
            outcome["seconds"] = round(time.monotonic() - start, 3)
            save(folder / "result.json", outcome)
            result[arm] = outcome
            print(row["project"], arm, outcome["accepted"], outcome["seconds"], flush=True)
        report.append(dict(project=row["project"], arms=result))
        if result["scheduled"]["accepted"]:
            save(case / "lesson.json", learn(result["scheduled"], row, jobs))
    save(root / "report.json", report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pool", "scan", "root", "db"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--allow-public-model", action="append", required=True)
    parser.add_argument("--prior", type=Path)
    parser.add_argument("--limit", type=int, choices=range(1, 9), default=4)
    args = parser.parse_args()
    study(args.pool, args.scan, args.root, args.db, args.allow_public_model, args.prior, args.limit)
