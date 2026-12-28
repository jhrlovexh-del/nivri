"""Two opt-in in-memory trials on the stable public behavior of Nivri. Synthetic evidence only."""

import json
import sys
from pathlib import Path

if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri.boundary import evaluate, infer  # noqa: E402
from nivri.learning import balance, skill  # noqa: E402
from nivri.service import execute  # noqa: E402
from nivri.store import database  # noqa: E402
from nivri.team import setup  # noqa: E402


def allocation(pairs):
    (proofs,) = pairs
    with database() as s:
        setup(s, ["A"])
        for lane in ("core", "adjacent", "open"):
            for i in range(3):
                key = f"{lane}-{i}"
                row = execute(
                    s,
                    dict(
                        op="explore",
                        role=1,
                        lane=lane,
                        key=key,
                        source="release",
                        version="1",
                        observation="test",
                        impact="review",
                        check="repeat",
                    ),
                )
                proof = proofs[i] if lane == "open" and i < 2 else key
                execute(
                    s,
                    dict(
                        op="outcome",
                        role=1,
                        entry=row["id"],
                        key=key,
                        used=lane != "core",
                        spent=10 if lane == "open" else 20,
                        proof=proof,
                    ),
                )
        return balance(s)["changed"]


def declaration(pairs):
    tasks, evidence = pairs
    with database() as s:
        args = dict(
            version="1",
            proof="synthetic",
            method="compare",
            procedure="review",
            limits="local",
            tool="fixture",
            tests="sample",
            rollback="earlier",
            passed=True,
        )
        for stage in range(4):
            skill(s, 1, "sample", dict(args, stage=stage))
        claims = [
            dict(task=t, evidence=e, real=True, passed=True)
            for t, e in zip(tasks, evidence, strict=True)
        ]
        try:
            result = skill(s, 1, "sample", dict(args, stage=4, receipts=claims))
        except ValueError as e:
            if str(e) != "distinct field receipts required":
                raise
            return False
        if result["verified_stage"] is not None or result["reported_stage"] != 4:
            raise ValueError("申报状态异常")
        return True


def discover():
    out = {}
    for name, size, probe in [("budget", 1, allocation), ("claims", 2, declaration)]:
        model = infer(size, probe)
        report = evaluate(model, probe) if model["minimal"] else None
        out[name] = dict(model=model, report=report)
    return out


if __name__ == "__main__":
    result = discover()
    print(json.dumps(result, sort_keys=True))
    if any(not item["report"] or item["report"]["failures"] for item in result.values()):
        sys.exit(1)
