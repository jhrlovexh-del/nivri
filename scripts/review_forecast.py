"""Preview a single audited local batch from explicit earlier reports. Never install a policy."""

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri.forecast import derive, propose  # noqa: E402
from nivri.opportunities import TASKS, inspect  # noqa: E402
from nivri.relation_plan import need, stamp  # noqa: E402
from scripts import review_experiment as audit  # noqa: E402
from scripts.inspect_relations import ROOT, git  # noqa: E402


def read_history(task, paths):
    need(1 <= len(paths) <= 32)
    rows = []
    for source in paths:
        path = Path(source)
        need(not path.drive.startswith("\\\\") and not path.is_symlink() and path.is_file())
        need(path.suffix == ".json" and path.stat().st_size <= 256000)
        raw = json.loads(path.read_text("utf-8-sig"))
        need(raw["task"] == task)
        item = inspect(raw)
        item["at"] = datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat()
        rows.append(item)
    need(all(a["at"] <= b["at"] for a, b in zip(rows, rows[1:])))
    return rows


def evaluate(task, paths, compare=False):
    need(ROOT == Path.cwd().resolve() and not git("status", "--porcelain")[0])
    start = time.perf_counter_ns()
    rows = read_history(task, paths)
    token = audit.implementation()
    info = derive(rows, datetime.now(UTC))
    fit = time.perf_counter_ns() - start
    # The evaluator alone sees the current answers. Only the count and identity go into the plan.
    truth = audit.run(task, "oracle")
    frozen = stamp([truth["queries"], truth["answers"]])
    rev = truth["revision"]
    count = len(truth["queries"])
    method = propose(info, TASKS[task], token, count, rev, frozen, datetime.now(UTC))
    out = dict(
        task=task,
        implementation=token,
        revision=rev,
        questions=count,
        frozen=frozen,
        fit_ns=fit,
        reason=method,
        estimate=info,
        compare=compare,
    )
    if compare:
        report = audit.measure(task)
        need(
            report["revision"] == rev
            and report["frozen"] == frozen
            and report["implementation"] == token
        )
        out["report"] = report
    need(token == audit.implementation() and not git("status", "--porcelain")[0])
    need(git("rev-parse", "HEAD")[0] == rev)
    out["wall_ns"] = time.perf_counter_ns() - start
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=["integration", "rollback", "imports"])
    parser.add_argument("earlier", nargs="+")
    parser.add_argument(
        "--compare", action="store_true", help="Run both arms in full regardless of forecast"
    )
    args = parser.parse_args()
    print(json.dumps(evaluate(args.task, args.earlier, args.compare), ensure_ascii=True))
