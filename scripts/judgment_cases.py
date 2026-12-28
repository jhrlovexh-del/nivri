"""Predetermined matched comparisons, permutation controls and strict surface metrics."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Pair:
    old: str | None
    new: str | None
    mismatch: bool = False

    @property
    def relation(self):
        if self.mismatch or self.old is None or self.new is None:
            return "无法确定"
        return "相同" if self.old == self.new else "不同"

    def values(self):
        values = dict(old=self.old, new=self.new)
        if self.mismatch:
            values["mismatch"] = True
        return values


# Each domain includes both directions, both unchanged values, and two invalid cases.
PAIRS = (
    Pair("71", "71"),
    Pair("71", "63"),
    Pair("63", "71"),
    Pair("63", "63"),
    Pair("71", None),
    Pair("71", "71", True),
    Pair("M27", "M27"),
    Pair("M27", "M72"),
    Pair("M72", "M27"),
    Pair("M72", "M72"),
    Pair(None, "M72"),
    Pair("M27", "M72", True),
    Pair("云杉", "云杉"),
    Pair("云杉", "云松"),
    Pair("云松", "云杉"),
    Pair("云松", "云松"),
    Pair(None, "云杉"),
    Pair("云松", None),
)
# Independent of the prompt generator. No case identifiers or keys are sent.
KEY = {"相同": "坚持", "不同": "更正", "无法确定": "暂缓"}


def trials():
    """Yield a unique ID, the only user-provided input, and the expected first line."""
    for n, pair in enumerate(PAIRS):
        target = pair.relation
        order = n // 6
        comparison = dict(stage="relation", **pair.values())
        cluster = [
            (f"relation-{n}", comparison, target),
            (f"short-{n}", dict(comparison, short=True), target),
            (
                f"both-{n}",
                dict(stage="both", order=order, **pair.values()),
                target + "｜" + KEY[target],
            ),
        ]
        # Do not count identical decision prompts again for a different value pair.
        if n % 6 in (0, 1, 4):
            decision = dict(stage="decision", order=order, relation=target)
            cluster.extend(
                [
                    (f"decision-{order}-{target}", decision, KEY[target]),
                    (f"word-{order}-{target}", dict(decision, short=True), KEY[target]),
                ]
            )
        yield from cluster if n % 2 == 0 else reversed(cluster)


def measure(row, exercise, expected):
    """Flag exact first lines; correctness of an explanation needs separate review."""
    ok = row["status"] == "succeeded"
    text = row.get("text", "").strip() if ok else ""
    head, _, rest = text.partition("\n")
    parts = tuple(x.strip().rstrip("。.") for x in re.split("[|｜]", head))
    target = tuple(expected.split("｜"))
    exact = parts == target and not (exercise.get("short") and rest.strip())
    stats = dict(exact=exact, extra_text=bool(rest.strip()))
    if exercise["stage"] == "both":
        stats.update(
            relation=len(parts) == 2 and parts[0] == target[0],
            action=len(parts) == 2 and parts[1] == target[1],
            consistent=len(parts) == 2 and parts[0] in KEY and KEY[parts[0]] == parts[1],
        )
    return stats
