"""Run an opt-in, synthetic six-lens smoke test. No personal workspace or platform credentials."""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def answers(reply):
    parts = reply.strip().replace("，", ",").split(",")
    if len(parts) != 2:
        return None
    return [x.strip() for x in parts]


def score_pair(reply, expected):
    parts = answers(reply)
    hits = sum(a == b for a, b in zip(parts, expected)) if parts else 0
    return dict(
        hits=hits,
        whole=hits == 2,
        parsed=bool(parts),
        negative_hits=sum(a == b == "不能" for a, b in zip(parts, expected)) if parts else 0,
        fixed_negative=int(expected[1] == "不能"),
    )


def replay(path):
    import sqlite3
    from contextlib import closing

    samples = []
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True)) as c:
        c.execute("pragma trusted_schema=off")
        c.execute("pragma query_only=on")
        query = """select a.payload, b.payload from entries a join entries b
            on a.kind='run' and b.kind='pilot' and cast(a.id as text)=b.ref order by a.id"""
        for request, answer in c.execute(query):
            item = json.loads(request)
            key = json.loads(answer)
            if (
                item["project"] != "field"
                or item["role"] != len(samples) % 6 + 1
                or key["role"] != item["role"]
                or item["evidence"]
            ):
                raise ValueError("not a six-lens pilot")
            samples.append((item["message"], key["expected"]))
        if not 0 < len(samples) <= 30 or len(samples) % 6:
            raise ValueError("incomplete pilot")
    return samples


def pilot(db, config, rounds, samples=None):
    from nivri.demo import seed
    from nivri.engine import Runtime, runs
    from nivri.exams import NAMES, make
    from nivri.store import database

    engine = Runtime(config)
    with database(db) as s:
        seed(s)
        project = s.last("project", "field")
    records = []
    for _ in range(rounds):
        for i, category in enumerate(NAMES, 1):
            if samples:
                prompt, expected = samples[len(records)]
            else:
                question, expected = make(i)
                prompt = (
                    question
                    + "只写两个短答案，用英文逗号分隔，不解释。数字用阿拉伯数字，否定回答用“不能”，人物只填甲或乙。"
                )
            request = dict(
                op="model_preview", key="field", role=i, expected=project["id"], message=prompt
            )
            view = engine.action(db, "demo", request)
            started = engine.action(db, "demo", dict(request, op="model_run", permit=view["permit"]))
            while True:
                with database(db) as s:
                    result = runs(s)[-1]
                if result["status"] != "running":
                    break
                time.sleep(0.12)
            predicted = answers(result["text"]) if result["status"] == "succeeded" else None
            scores = score_pair(result["text"] if result["status"] == "succeeded" else "", expected)
            with database(db) as s:
                s.put(
                    "pilot",
                    str(started["id"]),
                    role=i,
                    expected=expected,
                    parsed=predicted,
                    hits=scores["hits"],
                )
            records.append(
                dict(
                    lens=category,
                    **scores,
                    status=result["status"],
                    ms=result.get("elapsed_ms"),
                    tokens=result.get("completion_tokens"),
                )
            )
            # The next question always starts a fresh request.
            if result["status"] == "interrupted":
                return records
            time.sleep(0.05)
    return records


def main():
    from nivri.provider import LocalModel
    from scripts.local_model import launch, stop

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--alias", default="nivri-local")
    parser.add_argument("--model-port", type=int, default=17318)
    batch = parser.add_mutually_exclusive_group()
    batch.add_argument("--replay", type=Path, help="Trusted pilot.sqlite3 from a previous run")
    batch.add_argument("--rounds", type=int, choices=range(1, 6), default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = LocalModel(args.alias, args.model_port, tokens=64)
    samples = replay(args.replay) if args.replay else None
    rounds = len(samples) // 6 if samples else args.rounds
    args.output.mkdir(parents=True, exist_ok=False)
    process = launch(args.server, args.weights, config.port, config.model, 4)
    try:
        results = pilot(args.output / "pilot.sqlite3", config, rounds, samples)
    finally:
        stop(process)
    durations = [r["ms"] for r in results if r["ms"] is not None]
    summary = dict(
        model=config.model,
        attempts=len(results),
        finished=sum(r["status"] == "succeeded" for r in results),
        valid_format=sum(r["parsed"] for r in results),
        exact_items=sum(r["hits"] for r in results),
        both_correct=sum(r["whole"] for r in results),
        negative_hits=sum(r["negative_hits"] for r in results),
        fixed_negative_baseline=sum(r["fixed_negative"] for r in results),
        items=len(results) * 2,
        median_ms=statistics.median(durations) if durations else None,
    )
    (args.output / "summary.json").write_text(
        json.dumps(dict(summary=summary, results=results), ensure_ascii=False, indent=2),
        encoding="utf8",
    )
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
