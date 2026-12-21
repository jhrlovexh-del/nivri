"""Discover migration opportunities between two approved releases without relying on row order."""

import csv
import hashlib
import io

from . import records, transfer
from . import workshop as w


def align(left, right):
    """Refuse a join when the best shared unique keys disagree about row identity."""
    a, rows = left
    b, other = right
    best = []
    for j, name in enumerate(a):
        if name not in b:
            continue
        k = b.index(name)
        before = {r[j]: i for i, r in enumerate(rows) if r[j].strip()}
        after = {r[k]: i for i, r in enumerate(other) if r[k].strip()}
        if len(before) != len(rows) or len(after) != len(other):
            continue
        pairs = sorted((i, after[key]) for key, i in before.items() if key in after)
        if len(pairs) < max(24, 0.8 * max(len(rows), len(other))):
            continue
        if not best or len(pairs) > len(best[0][1]):
            best = [(name, pairs)]
        elif len(pairs) == len(best[0][1]):
            best.append((name, pairs))
    if not best or any(pairs != best[0][1] for _, pairs in best):
        return None
    return best[0]


def options(header, rows):
    public, _ = records.split(rows)
    changed = sum(rows[i][0] != rows[i][1] for i in public)
    if changed < 8 or len({rows[i][0] for i in public}) < 12:
        return []
    try:
        records.examine(header, rows, header[1], [header[0]])
    except ValueError:
        return []
    return [
        dict(
            field=header[1],
            signals=[],
            changed=changed,
            compared=len(public),
            priority=changed * changed / len(public),
        )
    ]


def projections(left, right):
    joined = align(left, right)
    if not joined:
        return
    key, pairs = joined
    a, rows = left
    b, other = right
    for j, name in enumerate(a):
        if name == key or name not in b or len(name) > 72:
            continue
        k = b.index(name)
        header = ["prior " + name, "current " + name]
        values = [[rows[i][j], other[m][k]] for i, m in pairs]
        values = [p for p in values if all(t.strip() and len(t) <= 180 for t in p)]
        if not (selection := options(header, values)):
            continue
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(values)
        converted = stream.getvalue().encode()
        if len(converted) <= 2000000:
            yield dict(key=key, field=name), converted, selection


def sources(root, previous, rejected):
    for path, new, header, rows in records.tables(root, rejected):
        oldpath = previous / path.name
        if not oldpath.exists():
            continue
        try:
            old = records.read_regular(oldpath)
            left = records.read_table(old)
        except (ValueError, csv.Error):
            if rejected is not None:
                rejected.append(dict(source=path.name, reason="invalid previous table"))
            continue
        if old == new:
            continue
        for binding, raw, selection in projections(left, (header, rows)):
            binding.update(
                prior=hashlib.sha256(old).hexdigest(), current=hashlib.sha256(new).hexdigest()
            )
            yield path, raw, selection, (binding, old, new)


def verify(folder, binding, raw):
    old = (folder / "prior.csv").read_bytes()
    new = (folder / "current.csv").read_bytes()
    if (
        hashlib.sha256(old).hexdigest() != binding["prior"]
        or hashlib.sha256(new).hexdigest() != binding["current"]
    ):
        raise ValueError("changed releases")
    for match, projection, _ in projections(records.read_table(old), records.read_table(new)):
        if match["field"] == binding["field"] and match["key"] == binding["key"] and projection == raw:
            return
    raise ValueError("changed projection")


def batch(code, values):
    converted = []
    for i in range(0, len(values), 8):
        block = values[i : i + 8]
        results = w.execute(code, block, batch=True).get("actual")
        if not isinstance(results, list) or len(results) != len(block):
            raise ValueError("incomplete conversion")
        for item in results:
            if not isinstance(item, dict) or set(item) != {"actual"}:
                raise ValueError("conversion failed")
            value = item["actual"]
            if not isinstance(value, str) or not value.strip() or len(value) > 180:
                raise ValueError("invalid converted value")
            converted.append(value)
    return converted


def convert(folder, raw, path):
    """Apply a registered conversion to new inputs only, retaining all source records."""
    judgment = w.load(folder / "judgment.json")
    tool = w.load(folder / "verified.json")
    report = w.load(folder / ("revision.json" if (folder / "revision.json").exists() else "study.json"))
    code = transfer.lib.source(tool)
    binding = w.load(folder / "freeze.json").get("alignment")
    if (
        not binding
        or not judgment["passed"]
        or judgment.get("unchanged_errors", 0) < 3
        or judgment["report"] != w.digest(report)
        or report["tool"] != tool
        or judgment["version"] != w.digest(code)
    ):
        raise ValueError("expected an independently verified conversion")
    if path.suffix.lower() != ".csv":
        raise ValueError("expected a public CSV")
    payload = records.read_regular(path)
    header, rows = records.read_table(payload)
    field = binding["field"]
    if field not in header:
        raise ValueError("column missing")
    column = header.index(field)
    prior = {x for x, _ in records.read_table(raw)[1]}
    pending = [
        (i, r[column]) for i, r in enumerate(rows, 1) if r[column].strip() and r[column] not in prior
    ]
    values = list(dict.fromkeys(v for _, v in pending))
    if not values or len(values) > 256 or any(len(x) > 180 for x in values):
        raise ValueError("need 1 to 256 distinct new inputs of at most 180 characters")
    library = folder.parent / "tools.sqlite"

    def check(db):
        if (
            transfer.identity(db) != report["transfer"]["scope"]
            or judgment["version"] not in dict(transfer.lib.candidates(db))
            or db.execute(
                "SELECT 1 FROM refuted_transfers WHERE api=? AND tool=?",
                (report["transfer"]["api"], judgment["version"]),
            ).fetchone()
        ):
            raise ValueError("inactive conversion")

    if not library.is_file():
        raise ValueError("missing tool library")
    with transfer.lib.library(library) as db:
        check(db)
    outputs = batch(code, values)
    if outputs != batch(code, values[::-1])[::-1]:
        raise ValueError("unstable conversion")
    with transfer.lib.library(library) as db:
        check(db)
        transfer.lib.remember(db, zip(values, outputs, strict=True))
    lookup = dict(zip(values, outputs, strict=True))
    return dict(
        column=field,
        tool=judgment["version"],
        unverified=True,
        source=hashlib.sha256(payload).hexdigest(),
        skipped=len(rows) - len(pending),
        proposals=[dict(record=i, value=lookup[v]) for i, v in pending],
    )
