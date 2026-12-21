"""Reconcile provisional outputs against later observations without relying on row order."""

import hashlib
import json
from collections import Counter

from . import records, transfer
from . import workshop as w


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS field_bindings(
        lineage TEXT, headers TEXT, field TEXT, features TEXT, api TEXT, tool TEXT,
        snapshot TEXT, PRIMARY KEY(api, tool))""")
    db.execute("""CREATE TABLE IF NOT EXISTS field_checked(
        api TEXT, tool TEXT, pair TEXT, PRIMARY KEY(api,tool,pair))""")
    db.execute("""CREATE TABLE IF NOT EXISTS field_retired(
        api TEXT, tool TEXT, snapshot TEXT, failure TEXT, PRIMARY KEY(api,tool))""")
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
    api = report["transfer"]["api"]
    db.execute(
        "INSERT OR REPLACE INTO field_bindings VALUES(?,?,?,?,?,?,?)",
        (lineage, w.digest(header), target, w.pack(plan["inputs"]), api, version, original),
    )
    db.executemany(
        "INSERT OR IGNORE INTO field_checked VALUES(?,?,?)",
        ((api, version, mark) for mark, _ in labeled(header, rows, target, plan["inputs"])),
    )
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
    if db.execute(
        "SELECT 1 FROM field_retired WHERE api=? AND tool=?", (meta["api"], version)
    ).fetchone():
        return True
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


def labeled(header, rows, target, features):
    indices = [header.index(k) for k in features]
    index = header.index(target)
    for row in rows:
        values = [row[j] for j in indices]
        if any(not v.strip() or len(v) > 180 for v in [*values, row[index]]):
            continue
        pair = [values[0] if len(values) == 1 else values, row[index]]
        yield w.digest(pair), pair


def audit(root, work):
    """One bounded, model-free check per adopted tool on a changed project."""
    if work.resolve().is_relative_to(root.resolve()) or root.resolve().is_relative_to(work.resolve()):
        raise ValueError("keep project and workspace separate")
    library = work / "tools.sqlite"
    if not library.is_file():
        return []
    outcomes = []
    for path, raw, header, rows in records.tables(root):
        snapshot = hashlib.sha256(raw).hexdigest()
        lineage = w.digest(str(path.resolve()))
        with transfer.lib.library(library) as db:
            schema(db)
            transfer.identity(db)
            bindings = db.execute(
                """SELECT field,features,api,tool,snapshot FROM field_bindings AS b
                WHERE lineage=? AND headers=? AND snapshot<>?
                AND NOT EXISTS (SELECT 1 FROM refuted_transfers r WHERE r.api=b.api AND r.tool=b.tool)
                ORDER BY rowid DESC""",
                (lineage, w.digest(header), snapshot),
            ).fetchall()
        for field, features, api, tool, old in bindings:
            if len(outcomes) >= 4:
                return outcomes
            with transfer.lib.library(library) as db:
                candidate = dict(transfer.lib.candidates(db)).get(tool)
                if not candidate or disallowed(db, dict(api=api), tool):
                    continue
                seen = {
                    p[0]
                    for p in db.execute(
                        "SELECT pair FROM field_checked WHERE api=? AND tool=?", (api, tool)
                    )
                }
            unseen = {
                k: p for k, p in labeled(header, rows, field, json.loads(features)) if k not in seen
            }
            if not unseen:
                continue
            checks = [unseen[k] for k in sorted(unseen)[:8]]
            code = transfer.lib.source(candidate)
            failures = list(w.discrepancies(code, checks))
            failure = failures[0] if failures else None
            stable = not failure or (
                "input" in failure
                and w.check(code, [[failure["input"], failure["expected"]]]) == failure
            )
            outcome = dict(
                source=path.name,
                field=field,
                tool=tool,
                snapshot=snapshot,
                cases=len(checks),
                state="inconclusive",
            )
            if not stable:
                outcomes.append(outcome)
                continue
            with transfer.lib.library(library) as db:
                if not db.execute(
                    "UPDATE field_bindings SET snapshot=? WHERE api=? AND tool=? AND snapshot=?",
                    (snapshot, api, tool, old),
                ).rowcount:
                    continue
                transfer.lib.remember(db, checks)
                transfer.lib.record(db, tool, checks, "later_records", not failure)
                db.executemany(
                    "INSERT OR IGNORE INTO field_checked VALUES(?,?,?)",
                    ((api, tool, w.digest(p)) for p in checks),
                )
                if failure:
                    db.execute(
                        "INSERT OR IGNORE INTO field_retired VALUES(?,?,?,?)",
                        (api, tool, snapshot, w.digest(failure)),
                    )
                    db.execute("INSERT OR IGNORE INTO refuted_transfers VALUES(?,?)", (api, tool))
                outcome["state"] = "suspended" if failure else "consistent"
                outcomes.append(outcome)
    return outcomes
