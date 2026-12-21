"""Discover migration opportunities between two approved releases without relying on row order."""

import csv
import hashlib
import io
from itertools import combinations

from . import records, transfer
from . import workshop as w


def unique_pairs(left, right, names):
    a, rows = left
    b, other = right

    def index(header, entries):
        cols = [header.index(k) for k in names]
        result = {}
        for i, r in enumerate(entries):
            key = tuple(r[j] for j in cols)
            if key in result or any(not v.strip() for v in key):
                return {}
            result[key] = i
        return result

    before = index(a, rows)
    if not before:
        return []
    after = index(b, other)
    pairs = [(i, after[key]) for key, i in before.items() if key in after]
    return pairs if len(pairs) >= max(24, 0.8 * max(len(rows), len(other))) else []


def align(left, right):
    """Prefer minimal keys. Disagreeing top matches give no defensible join."""
    shared = [k for k in left[0] if k in right[0]]
    for size in (1, 2):
        best = []
        winner = None
        ambiguous = False
        for names in combinations(shared if size == 1 else shared[:12], size):
            pairs = unique_pairs(left, right, names)
            if len(pairs) > len(best):
                best = pairs
                winner = names[0] if size == 1 else list(names)
                ambiguous = False
            elif len(pairs) == len(best) and pairs != best:
                ambiguous = True
        if best:
            return None if ambiguous else (winner, best)
    return None


def dependencies(header, rows, public):
    """Minimal determinants supported by repeated observations. A unique ID alone is weak evidence."""
    found = []
    for width in (1, 2):
        for cols in combinations(range(len(header) - 1), width):
            if any(set(old) <= set(cols) for old in found):
                continue
            groups = {}
            used = 0
            for i in public:
                row = rows[i]
                values = tuple(row[k] for k in cols)
                if not all(v.strip() for v in values):
                    continue
                if values in groups and groups[values] != row[-1]:
                    break
                groups[values] = row[-1]
                used += 1
            else:
                if len(groups) >= 12 and used - len(groups) >= 3 and len(set(groups.values())) >= 3:
                    found.append(cols)
    return [[header[k] for k in cols] for cols in found[:4]]


def options(header, rows):
    public, _ = records.split(rows)
    target = header[-1].removeprefix("current ")
    old = "prior " + target
    added = old not in header
    changed = sum(added or rows[i][header.index(old)] != rows[i][-1] for i in public)
    if changed < 8 or len({rows[i][-1] for i in public}) < 3:
        return []
    clues = dependencies(header, rows, public) if len(header) > 2 else []
    if len(header) == 2:
        try:
            known, _, _ = records.examine(header, rows, header[-1], [header[0]])
        except ValueError:
            return []
        if len(known) < 12:
            return []
    elif not clues and not added:
        return []
    return [
        dict(
            field=header[-1],
            added=added,
            repeated_dependencies=clues,
            signals=[],
            changed=changed,
            compared=len(public),
            priority=changed * changed / len(public) * (1.5 if clues else 1),
        )
    ]


def projections(left, right):
    joined = align(left, right)
    if not joined:
        return
    key, pairs = joined
    a, rows = left
    b, other = right
    for k, name in enumerate(b):
        if name == key or len(name) > 72:
            continue
        columns = ([a.index(name)] if name in a else []) + [
            j for j, n in enumerate(a) if n != name and len(n) <= 72
        ]
        columns = columns[:12]
        if not columns:
            continue
        if name in a and all(rows[i][columns[0]] == other[m][k] for i, m in pairs):
            continue
        selection = None
        for width in [1, len(columns)] if name in a and len(columns) > 1 else [len(columns)]:
            header = ["prior " + a[j] for j in columns[:width]] + ["current " + name]
            values = [
                [rows[i][j] if len(rows[i][j]) <= 180 else "" for j in columns[:width]] + [other[m][k]]
                for i, m in pairs
                if other[m][k].strip() and len(other[m][k]) <= 180
            ]
            selection = options(header, values)
            if selection:
                break
        if not selection:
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
    inputs = report["plan"]["inputs"]
    names = [name.removeprefix("prior ") for name in inputs]
    if any(name not in header for name in names):
        raise ValueError("column missing")

    def project(row, indices):
        parts = [row[j] for j in indices]
        return parts[0] if len(parts) == 1 else parts

    frozen, history = records.read_table(raw)
    positions = [frozen.index(k) for k in inputs]
    prior = {w.pack(project(row, positions)) for row in history}
    columns = [header.index(k) for k in names]
    pending = []
    unique = {}
    for i, row in enumerate(rows, 1):
        if any(not row[j].strip() for j in columns):
            continue
        if any(len(row[j]) > 180 for j in columns):
            raise ValueError("oversized field")
        x = project(row, columns)
        key = w.pack(x)
        if key not in prior:
            unique[key] = x
            pending.append((i, key))
    values = list(unique.values())
    if not values or len(values) > 256:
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
    lookup = dict(zip(unique, outputs, strict=True))
    return dict(
        column=field,
        tool=judgment["version"],
        unverified=True,
        source=hashlib.sha256(payload).hexdigest(),
        skipped=len(rows) - len(pending),
        proposals=[dict(record=i, value=lookup[v]) for i, v in pending],
    )
