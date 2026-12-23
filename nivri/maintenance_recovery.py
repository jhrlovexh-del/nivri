"""Recover a failed compiler task offline. Does not issue or score member requests."""

import argparse
from pathlib import Path

from . import checkpoint, lineage, maintenance_study, workshop
from .field_intake import save
from .store import require


def recover(pool, case, root):
    item = workshop.load(case / "input.json")
    failed = workshop.load(case / "tools" / "result.json")
    require(not failed["accepted"], "not a failed tools run")
    row = item["release"]
    require(row in workshop.load(pool / "pool.json"), "unknown archive")
    raw = (pool / (row["sha256"] + ".whl")).read_bytes()
    jobs = maintenance_study.scope(raw, item, lineage.load(pool / "history.json"))
    require(jobs == workshop.load(case / "decision.json")["jobs"], "changed task")
    root.mkdir()
    save(
        root / "protocol.json",
        dict(
            engine=checkpoint.engine(),
            scope="repair only, no new trial",
            previous=workshop.digest(failed),
            image=workshop.IMAGE,
            source=item,
        ),
    )
    result = maintenance_study.experiment(None, [], root, root, raw, row, jobs, "tools", {})
    save(root / "result.json", result)
    print(result["wheel"], result["methods"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pool", "case", "root"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    recover(args.pool, args.case, args.root)
