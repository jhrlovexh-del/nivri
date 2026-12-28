"""Run with python -m scripts.locator_trial. No database or network access."""

import argparse
import json
from pathlib import Path

from nivri.locator_trial import evaluate, example, freeze
from nivri.store import encode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", type=Path)
    parser.add_argument("--plan", type=Path)
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--max-passes", type=int, choices=(0, 1, 2))
    args = parser.parse_args()
    if bool(args.train) != bool(args.plan) or (args.verify and not args.plan):
        parser.error("use --train with --plan")
    if args.verify and args.max_passes is not None:
        parser.error("the original plan fixes the budget")

    def load(path):
        return json.loads(path.read_text(encoding="utf-8-sig"))

    if args.train:
        learn = load(args.train)
        if args.verify:
            print(encode(evaluate(learn, load(args.verify), load(args.plan))))
            return
    else:
        learn, unseen = example()
    plan = freeze(learn, max_passes=1 if args.max_passes is None else args.max_passes)
    if args.plan:
        with args.plan.open("x", encoding="utf-8") as f:
            f.write(encode(plan) + "\n")
        print(encode(plan))
    else:
        print(encode(dict(proposal=plan, report=evaluate(learn, unseen, plan))))


if __name__ == "__main__":
    main()
