"""Prospective, local-only comparison of a tentative text-boundary lesson."""

import argparse
import ast
import json
import secrets
import subprocess
import sys
import time
from pathlib import Path

from . import backport, checkpoint, delivery, engineering, intake, investigate, lineage
from . import workshop as w
from .store import require


def freeze(root, history_file, seal, source, origin, patch, old_history):
    report = delivery.engineering_review(source, origin, patch, old_history)
    lesson = report["lesson"]
    require(lesson and lesson["enabled"], "no active evidence")
    plan = w.load(root / "plan.json")
    history = lineage.load(history_file)
    raw = investigate.wheel(root / "current.whl")
    require(
        w.digest(plan) == seal
        and w.digest(history) == plan["history"]
        and plan["release"]["asset"]["sha256"] == intake.sha(raw),
        "changed project",
    )
    require(
        checkpoint.checksum(source / "current.whl") in history["archives"], "missing source archive"
    )
    docs = engineering.catalogue(raw)
    entries = investigate.index(raw)
    suitable = []
    for api, doc in docs.items():
        if "replace" not in doc.lower():
            continue
        _, _, node = lineage.target(raw, entries[api])
        if not any(isinstance(x, ast.Constant) and x.value == "" for x in node.args.defaults):
            continue
        for other, description in docs.items():
            if other != api and "find" in description.lower() and "mapping" in description.lower():
                for key in (api, other):
                    lineage.check(
                        history, plan["release"]["project"], raw, lineage.target(raw, entries[key])[2]
                    )
                suitable.append((api, other))
    require(len(suitable) == 1, "ambiguous or unsupported contract pair")
    api, locator = suitable[0]
    policy = dict(
        engine=checkpoint.engine(),
        project=seal,
        archive=intake.sha(raw),
        api=api,
        locator=locator,
        docs=[docs[api], docs[locator]],
        max_inputs=24,
        containers=4,
        member_calls=0,
        model_calls=0,
        cost=0,
        metric="Mismatches surfaced, confirmed with a separate fresh panel. No team or speed inference.",
        stop="No exact independent matches or no unmatched losses: do not transfer. Ambiguous overlaps: abstain.",
        source_receipt=report["receipt"],
        lesson=w.digest(lesson),
        order=secrets.SystemRandom().sample(["baseline", "experience"], 2),
    )
    engineering.record(root, "trial.json", policy)
    return w.digest(policy)


def arm(data):
    # Each child receives only the target package, its public contract and optional method.
    raw = Path(data["file"]).read_bytes()
    require(intake.sha(raw) == data["archive"], "changed package")
    values = ["alpha", "", " A B ", "你好", "123", "🧭", "🚀", "👍", "☀️", "❤️", "x—y", "ä"]
    values += ["a" + c + "b" for c in ["\t", "\n", "\u200d", "\ufe0e", "\ufe0f", "\u0301"]]

    def measure(key, items):
        answers = backport.measure(raw, dict(api=key), items)
        require(
            len(answers) == len(items) and all("value" in a for a in answers),
            "unavailable observations",
        )
        return [a["value"] for a in answers]

    found = measure(data["locator"], values)
    actual = measure(data["api"], values)
    require(
        all(isinstance(x, dict) for x in found) and all(isinstance(x, str) for x in actual),
        "incompatible output",
    )
    positives = [x for x, m, y in zip(values, found, actual) if list(m) == [x] and y == ""]
    losses = [x for x, m, y in zip(values, found, actual) if not m and y != x]
    decision = "not offered"
    changed = False
    lesson = data.get("lesson")
    if lesson:
        if not positives:
            decision = "refuse: no confirmed match removed by the transformation"
        elif not losses:
            decision = "refuse: no loss outside detected matches in the public observations"
        else:
            decision = "compare deleted fragments beside matched text before broadening the rule"
            changed = True
    extra = ["alpha!", "🌊", "x☀️", "free 🌱", "☂", "🚀xx"]
    if changed:
        from difflib import SequenceMatcher

        fragments = [
            x[i:j]
            for x, y in zip(values, actual)
            if x in losses
            for op, i, j, _, _ in SequenceMatcher(None, x, y).get_opcodes()
            if op == "delete"
        ]
        if fragments:
            extra = [p + f for p in positives for f in fragments][:6]
            extra += ["text" + str(n) for n in range(6 - len(extra))]
        else:
            changed = False
            decision = "refuse: no deleted fragments"
    loc = measure(data["locator"], extra)
    out = measure(data["api"], extra)
    return dict(
        followup=dict(inputs=extra, locator=loc, observed=out),
        inputs=values,
        unmatched_loss=losses,
        positives=positives,
        locator=found,
        observed=actual,
        decision=decision,
        changed=changed,
        source=lesson and lesson["proof"],
    )


def run(root, pin, source, origin, patch, old_history):
    policy = w.load(root / "trial.json")
    require(w.digest(policy) == pin and checkpoint.engine() == policy["engine"], "changed experiment")
    report = delivery.engineering_review(source, origin, patch, old_history)
    require(
        report["receipt"] == policy["source_receipt"]
        and w.digest(report["lesson"]) == policy["lesson"],
        "lesson changed",
    )
    if (root / "comparison.json").exists():
        return w.load(root / "comparison.json")
    start = time.time()
    for name in policy["order"]:
        engineering.stop(root)
        folder = root / name
        folder.mkdir(exist_ok=True)
        if (folder / "result.json").exists():
            continue
        payload = {k: policy[k] for k in ("api", "locator", "docs", "archive")}
        payload["file"] = str((root / "current.whl").resolve())
        if name == "experience":
            payload["lesson"] = report["lesson"]
        clock = time.time()
        process = subprocess.run(
            [sys.executable, "-B", "-m", "nivri.paired_research", "--arm"],
            input=w.pack(payload).encode(),
            capture_output=True,
            timeout=90,
            check=True,
        )
        result = json.loads(process.stdout)
        engineering.record(
            folder,
            "result.json",
            dict(result=result, elapsed=time.time() - clock, request=w.digest(payload)),
        )
    baseline, treated = [
        w.load(root / arm / "result.json")["result"] for arm in ("baseline", "experience")
    ]
    matched = all(baseline[k] == treated[k] for k in ("inputs", "observed", "locator"))
    summary = dict(
        pin=pin,
        matched=matched,
        decision=treated["decision"],
        changed=treated["changed"],
        confirmed_gain=None,
        started=start,
        finished=time.time(),
        team_claim=False,
    )
    engineering.record(root, "comparison.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", action="store_true")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--history", type=Path)
    parser.add_argument("--seal")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--origin")
    parser.add_argument("--patch")
    parser.add_argument("--old-history", type=Path)
    parser.add_argument("--run")
    a = parser.parse_args()
    if a.arm:
        print(w.pack(arm(json.load(sys.stdin))))
        return
    evidence = (a.source, a.origin, a.patch, a.old_history)
    if a.run:
        print(w.pack(run(a.root, a.run, *evidence)))
    else:
        print(freeze(a.root, a.history, a.seal, *evidence))


if __name__ == "__main__":
    main()
