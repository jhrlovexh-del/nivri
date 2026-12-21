"""Reconcile provisional outputs against later observations without relying on row order."""

import hashlib
from collections import Counter

from . import records, transfer
from . import workshop as w


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS field_forecasts(
        lineage TEXT, headers TEXT, field TEXT, anchor TEXT, input TEXT, predicted TEXT,
        original TEXT, api TEXT, tool TEXT, PRIMARY KEY(lineage,headers,field,anchor,tool))""")
    db.execute("""CREATE TABLE IF NOT EXISTS field_observations(
        lineage TEXT, headers TEXT, field TEXT, anchor TEXT, tool TEXT, api TEXT,
        snapshot TEXT, observed TEXT, matched INTEGER,
        PRIMARY KEY(lineage,headers,field,anchor,tool,observed))""")


def key(row, index):
    return w.digest(row[:index] + row[index + 1 :])


def register(db, report, version, original, header, rows, suggestions):
    lineage = report.get("lineage")
    if not lineage:
        return
    schema(db)
    plan = report["plan"]
    target = plan["target"]
    index = header.index(target)
    counts = Counter(key(row, index) for row in rows)
    for proposal in suggestions:
        row = rows[proposal["record"] - 1]
        anchor = key(row, index)
        if counts[anchor] != 1 or row[index].strip():
            continue
        inputs = [row[header.index(f)] for f in plan["inputs"]]
        x = inputs[0] if len(inputs) == 1 else inputs
        db.execute(
            "INSERT OR IGNORE INTO field_forecasts VALUES(?,?,?,?,?,?,?,?,?)",
            (
                lineage,
                w.digest(header),
                target,
                anchor,
                w.digest(x),
                w.digest(proposal["value"]),
                original,
                report["transfer"]["api"],
                version,
            ),
        )


def disallowed(db, meta, version):
    schema(db)
    return (
        db.execute(
            "SELECT 1 FROM field_observations WHERE api=? AND tool=? AND matched=0 LIMIT 1",
            (meta["api"], version),
        ).fetchone()
        is not None
    )


def reconcile(root, work):
    if work.resolve().is_relative_to(root.resolve()) or root.resolve().is_relative_to(work.resolve()):
        raise ValueError("keep project and workspace separate")
    library = work / "tools.sqlite"
    if not library.is_file():
        return []
    decisions = []
    with transfer.lib.library(library) as db:
        transfer.identity(db)
        schema(db)
        for path, raw, header, rows in records.tables(root):
            lineage = w.digest(str(path.resolve()))
            current = hashlib.sha256(raw).hexdigest()
            columns = w.digest(header)
            pending = db.execute(
                """SELECT field,anchor,input,predicted,api,tool FROM field_forecasts
                WHERE lineage=? AND headers=? AND original<>?""",
                (lineage, columns, current),
            ).fetchall()
            for field in sorted({p[0] for p in pending}):
                index = header.index(field)
                unique = {}
                for row in rows:
                    anchor = key(row, index)
                    unique[anchor] = row[index] if anchor not in unique else None
                for name, anchor, x, predicted, api, tool in pending:
                    value = unique.get(anchor)
                    if field != name or not value or not value.strip():
                        continue
                    actual = w.digest(value)
                    matched = actual == predicted
                    if not db.execute(
                        "INSERT OR IGNORE INTO field_observations VALUES(?,?,?,?,?,?,?,?,?)",
                        (lineage, columns, field, anchor, tool, api, current, actual, matched),
                    ).rowcount:
                        continue
                    db.execute("INSERT OR IGNORE INTO inputs VALUES(?)", (x,))
                    if not matched:
                        db.execute("INSERT OR IGNORE INTO refuted_transfers VALUES(?,?)", (api, tool))
                    decisions.append(
                        dict(
                            source=path.name,
                            field=field,
                            tool=tool,
                            observed=current,
                            agreement=matched,
                            prior_conflict=disallowed(db, dict(api=api), tool),
                        )
                    )
    return decisions
