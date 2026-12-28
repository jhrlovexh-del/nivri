"""Public candidate discovery through isolated delivery. No platform accounts or publication."""

import argparse
import time
from pathlib import Path

from . import checkpoint, field_intake, field_scan, field_team, maintenance_study, workshop
from .field_intake import save
from .store import require


def start(root, history, db, keys, prior, limit, tasks, routing_study=None):
    from .maintenance_review import policy, recommend, summarize

    routing = policy(routing_study) if routing_study else None
    require(
        history.is_file() and db.is_file() and not root.exists(),
        "provide an index, local catalog and fresh output",
    )
    require(1 <= tasks <= 4 and 1 <= limit <= 160, "study budget")
    roster = field_team.select(db, keys)
    lesson = maintenance_study.verify_lesson(prior) if prior else {}
    root.mkdir()
    started = time.time()
    save(
        root / "plan.json",
        dict(
            engine=checkpoint.engine(),
            previous=checkpoint.checksum(history),
            roster=roster,
            routing=routing,
            prior=workshop.digest(lesson),
            projects=limit,
            tasks=tasks,
            start=started,
            max_loopback_calls=tasks * 6,
            external_agent_calls=0,
            paid=0,
            scope="public Python utilities, update to strict compilation; no deployment",
            source=field_intake.POPULAR,
            network="GET directory and public PyPI releases, local inference only",
        ),
    )
    pool = root / "pool"
    scan = root / "scan"
    field_intake.collect(pool, history, limit, field_intake.POPULAR)
    maintenance_study.allowed(pool)
    field_scan.freeze(pool, scan)
    plan = workshop.load(root / "plan.json")
    require(
        checkpoint.engine() == plan["engine"] and roster == field_team.select(db, keys),
        "engine or model changed",
    )
    require(not prior or maintenance_study.verify_lesson(prior) == lesson, "prior changed")
    maintenance_study.study(pool, scan, root / "study", db, keys, prior, tasks, routing)
    save(
        root / "completion.json",
        dict(
            seconds=time.time() - started,
            report=checkpoint.checksum(root / "study" / "report.json"),
            caveat="No automatic operational acceptance. Review runtime, upstream suite and independent behavior.",
        ),
    )

    records = summarize(root)
    save(root / "review.json", dict(rows=records, recommendation=recommend(records)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for label in ("root", "history", "db"):
        parser.add_argument(label, type=Path)
    parser.add_argument("--allow-public-model", action="append", required=True)
    parser.add_argument("--prior", type=Path)
    parser.add_argument("--routing-study", type=Path)
    parser.add_argument("--limit", type=int, default=40)
    parser.add_argument("--tasks", type=int, default=2)
    args = parser.parse_args()
    start(
        args.root,
        args.history,
        args.db,
        args.allow_public_model,
        args.prior,
        args.limit,
        args.tasks,
        args.routing_study,
    )
