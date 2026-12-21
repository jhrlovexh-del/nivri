"""Allocate a small investigation budget using only open observations."""

import math
from collections import Counter
from functools import lru_cache


def fragments(value):
    text = value.casefold()
    return frozenset(text[i : i + n] for n in (2, 3) for i in range(len(text) - n + 1))


def variation(left, right):
    """Excess shared fragments over random pairing / all explainable target variation.

    A shared constant and an independent variable both have zero expected contribution.
    A source that carries every occurrence of a variable target fragment, and never
    carries it elsewhere, earns its entire contribution. No transformation is inferred.
    """
    n = len(right)
    if not n:
        return 0.0
    src = Counter()
    dst = Counter()
    hits = Counter()
    for x, y in zip(left, right, strict=True):
        src.update(x)
        dst.update(y)
        hits.update(x & y)
    possible = sum(count * (n - count) for count in dst.values())
    shared = sum(n * hits[t] - count * src[t] for t, count in dst.items())
    return max(0.0, shared / max(1, possible))


def overlap(a, b):
    return 2 * len(a & b) / max(1, len(a) + len(b))


def agenda(names, rows, choices, *, seeds=None, limit=3):
    """Yield a diverse shortlist. Feedback from a skipped study frees its slot."""
    if not choices:
        return
    seeds = seeds or {}
    sample = rows[:: max(1, math.ceil(len(rows) / 96))]

    @lru_cache(maxsize=48)
    def column(name):
        idx = names.index(name)
        return tuple(fragments(row[idx]) if 0 < len(row[idx]) <= 96 else None for row in sample)

    @lru_cache(maxsize=2304)
    def similarity(a, b):
        if a == b:
            return 1.0
        scores = [
            overlap(x, y)
            for x, y in zip(column(a), column(b), strict=True)
            if x is not None and y is not None
        ]
        return sum(scores) / max(1, len(scores))

    def redundant(pair, previous):
        a, b = pair
        c, d = previous
        return max(similarity(a, c) * similarity(b, d), similarity(a, d) * similarity(b, c))

    pool = {}
    ceiling = max(1.0, max(c["score"] for c in choices))
    for choice in choices:
        pair = (choice["input"], choice["output"])
        aligned = [
            (x, y)
            for x, y in zip(column(pair[0]), column(pair[1]), strict=True)
            if x is not None and y is not None
        ]
        gain = variation([x for x, _ in aligned], [y for _, y in aligned])
        # Retain evidence from repeated observations even when strings share no fragments.
        support = choice["repeated"] / (choice["distinct"] + choice["repeated"])
        value = (choice["score"] / ceiling + gain + support) / 3
        pool[pair] = (choice, value, gain)
    used = []
    considered = []
    while pool and len(used) < limit and len(considered) < 32:

        def score(pair):
            penalty = max((redundant(pair, other) for other in considered), default=0.0)
            return seeds.get(pair, 0), pool[pair][1] * (1 - penalty)

        best = max(pool, key=score)
        _, marginal = score(best)
        choice, value, gain = pool.pop(best)
        pool.pop(best[::-1], None)
        considered.append(best)
        evidence = dict(variation=round(gain, 5), value=round(value, 5), marginal=round(marginal, 5))
        yield choice, evidence
        if not evidence.get("skipped"):
            used.append(best)
