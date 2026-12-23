"""Freeze an ordered maintenance queue from compiler observations, before editing."""

import argparse
import time
from pathlib import Path

from . import checkpoint, field_checks, intake, lineage, workshop
from .field_intake import save
from .store import require


def freeze(pool, root):
    root.mkdir()
    history = lineage.load(pool / "history.json")
    source = workshop.load(pool / "collection.json")
    rows = workshop.load(pool / "pool.json")
    require(workshop.digest(history) == source["history"], "changed history")
    require(
        len(rows) == len(source["rows"])
        and all(
            a["project"] == b["project"]
            and a["topic"] == b["topic"]
            and (not b["repo"] or a["repo"] == b["repo"])
            for a, b in zip(rows, source["rows"], strict=True)
        ),
        "changed queue",
    )
    save(
        root / "protocol.json",
        dict(
            engine=checkpoint.engine(),
            index=workshop.digest(rows),
            history=source["history"],
            image=workshop.IMAGE,
            start=time.time(),
            criteria="Full pure wheel compiles under warnings-as-errors at all optimization levels, identical syntax trees, offline install and exact rollback. Never change tests. First eligible tasks in frozen order.",
            limitation="Strict compilation compatibility only. Not proof of full runtime behavior.",
        ),
    )
    queue = []
    for row in rows:
        if (root / "STOP").exists() or (root.parent / "STOP").exists():
            raise ValueError("stopped")
        if "sha256" not in row:
            continue
        key = row["sha256"]
        try:
            raw = (pool / (key + ".whl")).read_bytes()
            require(intake.sha(raw) == key, "wheel changed")
            lineage.check(history, row["project"], raw=raw, relatives=[row["repo"]])
            result = field_checks.inspect(raw)
            if result["failures"] and all(
                field_checks.implementation(e[0]) for e in result["examples"]
            ):
                queue.append(dict(release=row, diagnosis=result))
            save(root / (key + ".json"), result)
        except ValueError as exc:
            save(root / (key + ".json"), dict(blocked=str(exc)[:120]))
    save(root / "queue.json", queue)
    print("queued", len(queue))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pool", type=Path)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    freeze(args.pool, args.root)
