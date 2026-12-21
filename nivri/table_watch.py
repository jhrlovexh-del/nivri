"""Research one new opportunity in a directory of reviewed public CSV files."""

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

from . import checkpoint, field_feedback, field_study, intake, records
from . import workshop as w


def save(path, data):
    with path.open("xb") as out:
        out.write(data if isinstance(data, bytes) else w.pack(data).encode())


def freeze(root, work, reference=None, *, preflight=False):
    if work.resolve().is_relative_to(root.resolve()) or root.resolve().is_relative_to(work.resolve()):
        raise ValueError("keep project and workspace separate")
    notes = ""
    if reference:
        if (
            reference.is_symlink()
            or reference.is_junction()
            or reference.suffix.lower() not in (".md", ".txt")
        ):
            raise ValueError("expected a reviewed text reference")
        with reference.open("rb") as stream:
            notes = stream.read(96001).decode("utf-8-sig")
        if len(notes.encode()) > 96000:
            raise ValueError("reference too large")
    work.mkdir(parents=True, exist_ok=True)
    best = None
    for path, raw, options in records.sources(root):
        identity = field_study.fingerprint(raw, notes)
        folder = work / w.digest(identity)
        if folder.exists():
            continue
        if best is None or best[0] < options[0]["priority"]:
            best = options[0]["priority"], path, raw, identity, folder
    if best is None:
        return None
    if preflight and (not w.LocalModel.configured() or not intake.check_runtime()["ready"]):
        raise ValueError("local model and sandbox required")
    priority, path, raw, identity, folder = best
    training = records.training(raw)
    folder.mkdir()
    manifest = dict(
        **identity,
        engine=checkpoint.engine(),
        source=path.name,
        lineage=w.digest(str(path.resolve())),
        priority=priority,
        training=hashlib.sha256(training).hexdigest(),
        holdout="content-v1",
        max_drafts=5,
    )
    save(folder / "original.csv", raw)
    save(folder / "visible.csv", training)
    save(folder / "reference.txt", notes.encode())
    save(folder / "freeze.json", manifest)
    return folder, w.digest(manifest)


def verify(folder, seal, *, judge):
    manifest = w.load(folder / "freeze.json")
    if w.digest(manifest) != seal or manifest["engine"] != checkpoint.engine():
        raise ValueError("study or engine changed")
    notes = (folder / "reference.txt").read_bytes().decode()
    visible = (folder / "visible.csv").read_bytes()
    if (
        w.digest(notes) != manifest["notes"]
        or hashlib.sha256(visible).hexdigest() != manifest["training"]
    ):
        raise ValueError("training material changed")
    if not judge:
        return visible, notes
    raw = (folder / "original.csv").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["table"] or records.training(raw) != visible:
        raise ValueError("changed holdout")
    return raw, notes


def journal(folder, step):
    return folder / ("repair.jsonl" if step and ":" in step else "study.jsonl")


def phase(folder, seal, study_digest=None, previous=None):
    step = study_digest or ""
    correcting = step.startswith("repair:")
    revised = step.startswith("rejudge:")
    judging = bool(step) and not correcting
    raw, notes = verify(folder, seal, judge=judging)
    library = folder.parent / "tools.sqlite"
    if judging:
        report = w.load(folder / ("revision.json" if revised else "study.json"))
        if w.digest(report) != step.split(":")[-1]:
            raise ValueError("study changed")
        verdict = field_study.judge(raw, notes, report, library)
        if "counterexample" in verdict and not revised:
            save(folder / "refutation.json", verdict)
            return dict(state="refuted", next_step="repair:" + w.digest(verdict))
        save(folder / "judgment.json", verdict)
        if verdict["passed"]:
            save(folder / "verified.json", report["tool"])
        return dict(
            state="verified" if verdict["passed"] else "unverified",
            suggestions=len(verdict.get("suggestions", [])),
        )
    model = w.LocalModel.configured()
    if model is None:
        raise ValueError("configure a local model")
    with checkpoint.study(journal(folder, step), previous):
        if correcting:
            verdict = w.load(folder / "refutation.json")
            if w.digest(verdict) != step.split(":")[-1]:
                raise ValueError("changed failure")
            report = field_study.repair_candidate(
                raw, notes, model, w.load(folder / "study.json"), verdict
            )
        else:
            report = field_study.study(
                raw, notes, model, library, lineage=w.load(folder / "freeze.json")["lineage"]
            )
    save(folder / ("revision.json" if correcting else "study.json"), report)
    if report.get("tool", {}).get("selected") is None:
        return dict(state="stopped", reason=report["stop"])
    return dict(state="candidate", next_step=("rejudge:" if correcting else "") + w.digest(report))


def invoke(folder, seal, study_digest, previous):
    entry = (
        "import sys;sys.path.insert(0,sys.argv.pop(1));from nivri.table_watch import worker;worker()"
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-c",
            entry,
            str(Path(__file__).resolve().parents[1]),
            folder,
            seal,
            study_digest or "",
            previous or "",
        ],
        stdout=subprocess.PIPE,
    )
    if completed.returncode not in (0, 75):
        raise RuntimeError("worker failed; retain original folder")
    return json.loads(completed.stdout)


def worker():
    folder, seal, study_digest, previous = sys.argv[1:]
    try:
        print(w.pack(phase(Path(folder), seal, study_digest or None, previous or None)))
    except w.RuntimeInterrupted as exc:
        print(w.pack(dict(state="interrupted", interrupted=exc.receipt)))
        raise SystemExit(75) from None


def run(folder, seal, resume=False):
    started = time.monotonic()
    model = w.LocalModel.configured()
    if not model:
        raise ValueError("configure a local model")
    binding = w.digest([model.info(), seal, str(folder.resolve())])
    interrupted = folder / "interrupted.json"
    digest = previous = None
    attempt = 0
    if resume:
        record = w.load(interrupted)
        if record["binding"] != binding or record["journal"] != checkpoint.checksum(
            journal(folder, record["study"])
        ):
            raise ValueError("changed study")
        digest = record["study"]
        previous = record["journal"]
        attempt = record["attempt"] + 1
        if not intake.check_runtime(folder)["ready"]:
            raise ValueError("sandbox is not ready")
    if (folder / "result.json").exists() or (folder / "judgment.json").exists():
        raise ValueError("already assessed")
    verify(folder, seal, judge=True)
    save(folder / f"attempt-{attempt}.json", dict(binding=binding))
    for _ in range(4):
        result = invoke(folder, seal, digest, previous)
        if "next_step" not in result:
            break
        digest = result["next_step"]
        previous = None
    else:
        raise ValueError("unexpected extra phase")
    result.update(folder=folder.name, attempt=attempt, seconds=time.monotonic() - started)
    if result["state"] == "interrupted":
        temp = folder / f"event-{attempt}.tmp"
        save(
            temp,
            dict(
                **result,
                binding=binding,
                journal=checkpoint.checksum(journal(folder, digest)),
                study=digest,
            ),
        )
        temp.replace(interrupted)
    else:
        save(folder / "result.json", result)
    return result


def observe(root, work, reference=None, *, polls=1, interval=3600, budget=1):
    if not (1 <= polls <= 24 and 900 <= interval <= 86400 and 1 <= budget <= 8):
        raise ValueError("invalid observation limits")
    stop = work / "STOP"
    for tick in range(polls):
        if tick:
            for _ in range(interval):
                if stop.exists():
                    return
                time.sleep(1)
        if stop.exists():
            return
        feedback = field_feedback.reconcile(root, work)
        if feedback:
            yield dict(state="reconciled", feedback=feedback)
        while budget and not stop.exists():
            snapshot = freeze(root, work, reference, preflight=True)
            if not snapshot:
                yield dict(state="no new opportunity")
                break
            budget -= 1
            result = run(*snapshot)
            yield result
            if result["state"] == "interrupted":
                return
        if not budget:
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--observe", type=Path)
    actions.add_argument("--resume")
    actions.add_argument(
        "--reconcile", type=Path, help="Check later observations only, without inference"
    )
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--budget", type=int, default=1)
    parser.add_argument("--polls", type=int, default=1)
    parser.add_argument("--interval", type=int, default=3600)
    args = parser.parse_args()
    if args.reconcile:
        print(w.pack(dict(feedback=field_feedback.reconcile(args.reconcile, args.work))))
        return 0
    if args.resume:
        if (
            args.reference
            or len(args.resume) != 64
            or any(c not in "abcdef0123456789" for c in args.resume)
        ):
            parser.error("use the original run identifier")
        folder = args.work / args.resume
        result = run(folder, w.digest(w.load(folder / "freeze.json")), True)
    else:
        failed = False
        for result in observe(
            args.observe,
            args.work,
            args.reference,
            budget=args.budget,
            polls=args.polls,
            interval=args.interval,
        ):
            print(w.pack(result), flush=True)
            failed |= result["state"] not in ("verified", "no new opportunity", "reconciled")
        return int(failed)
    print(w.pack(result))
    return int(result["state"] not in ("verified", "no new opportunity"))


if __name__ == "__main__":
    raise SystemExit(main())
