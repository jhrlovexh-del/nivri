"""Reproducible BPSK / AWGN experiment. Standard library only. Run in an empty folder."""

import csv
import io
import math
import random
from pathlib import Path


def samples(spec):
    rng = random.Random(spec["seed"])
    for db in spec["db"]:
        sigma = 1 / math.sqrt(2 * 10 ** (db / 10))
        for i in range(spec["n"]):
            bit = rng.randrange(2)
            yield db, i, bit, 2 * bit - 1 + sigma * rng.gauss(0, 1)


def theory(db):
    return math.erfc(math.sqrt(10 ** (db / 10))) / 2


def tables(spec, raw, bits):
    data = io.StringIO()
    counts = io.StringIO()
    writer = csv.writer(data, lineterminator="\n")
    results = csv.writer(counts, lineterminator="\n")
    writer.writerow(("eb_n0_db", "index", "sent", "received", "decoded", "error"))
    results.writerow(("eb_n0_db", "bits", "errors", "ber", "theory"))
    rows = []
    n = spec["n"]
    for db in spec["db"]:
        errors = 0
        for i in range(n):
            point, index, bit, x = raw[len(rows) * n + i]
            actual = bits[len(rows) * n + i]
            if point != db or index != i or actual not in (0, 1):
                raise ValueError("invalid sample")
            errors += bit ^ actual
            writer.writerow((db, i, bit, repr(x), actual, bit ^ actual))
        row = (db, n, errors, errors / n, theory(db))
        results.writerow(row)
        rows.append(row)
    return rows, {"raw.csv": data.getvalue(), "counts.csv": counts.getvalue()}


def reproduce(spec, solve):
    raw = list(samples(spec))
    bits = solve([x for _, _, _, x in raw])
    if len(bits) != len(raw) or any(y != int(x >= 0) for y, (*_, x) in zip(bits, raw, strict=True)):
        raise ValueError("decision mismatch")
    _, files = tables(spec, raw, bits)
    for name, text in files.items():
        with Path(name).open("x", encoding="utf-8", newline="") as out:
            out.write(text)
    print("Created raw.csv and counts.csv")
