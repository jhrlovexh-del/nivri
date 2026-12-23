"""Opt-in transfer between projects sharing an owner-selected tool library."""

import uuid

from . import checkpoint
from . import tool_library as lib
from . import workshop as w


def identity(db):
    db.execute("CREATE TABLE IF NOT EXISTS research_scope(id TEXT PRIMARY KEY)")
    db.execute("""CREATE TABLE IF NOT EXISTS refuted_transfers(
        api TEXT,tool TEXT,primary key(api,tool))""")
    owner = db.execute("SELECT id FROM research_scope").fetchone()
    if owner:
        return owner[0]
    key = uuid.uuid4().hex
    db.execute("INSERT INTO research_scope VALUES(?)", (key,))
    return key


def choose(path, observed, goal, api):
    def select():
        return _choose(path, observed, goal, api)

    result = checkpoint.perform("transfer", [str(path), observed, goal, api], select)
    with lib.library(path) as db:
        validate(db, result[0])
    return result


def _choose(path, observed, goal, api):
    """An old success gives no credit until the program runs on this project's inputs."""
    with lib.library(path) as db:
        meta = dict(
            scope=identity(db), api=api, mode="new", compared=[], observations=w.digest(observed)
        )
        lib.remember(db, observed)
        best = None
        for mark, prior in lib.candidates(db):
            if db.execute(
                "SELECT 1 FROM refuted_transfers WHERE api=? AND tool=?", (api, mark)
            ).fetchone():
                continue
            source = lib.source(prior)
            errors = list(w.discrepancies(source, observed))
            if any("input" not in e for e in errors):
                continue
            correct = len(observed) - len(errors)
            meta["compared"].append(dict(tool=mark, matched=correct, total=len(observed)))
            lib.record(db, mark, observed, "transfer_probe", not errors)
            if not errors:
                if w.check(source, observed) is not None:
                    continue
                meta.update(mode="reuse", parent=mark)
                return (
                    meta,
                    dict(
                        selected=0,
                        history=[dict(source=source, failure=None)],
                        reused_from=mark,
                        model=prior.get("model"),
                        calls=0,
                        image=w.IMAGE,
                        goal=goal,
                        examples=observed,
                        conjectures=[],
                        reuse_inputs=[],
                    ),
                    None,
                )
            if 2 * correct < len(observed) or correct < 2 or best and correct <= best["matched"]:
                continue
            case = [errors[0]["input"], errors[0]["expected"]]
            best = dict(parent=mark, source=source, case=case, matched=correct)
        if best:
            meta.update(mode="adapt", parent=best["parent"])
        return meta, None, best


def validate(db, meta):
    if identity(db) != meta["scope"]:
        raise ValueError("different research library")
    if "parent" in meta:
        if db.execute(
            "SELECT 1 FROM refuted_transfers WHERE api=? AND tool=?", (meta["api"], meta["parent"])
        ).fetchone():
            raise ValueError("parent refuted on this interface")
        for mark, prior in lib.candidates(db):
            if mark == meta["parent"]:
                return lib.source(prior)
        raise ValueError("parent disabled or unavailable")


def fresh(db, rows):
    return [
        (x, y)
        for x, y in rows
        if not db.execute("SELECT 1 FROM inputs WHERE key=?", (w.digest(x),)).fetchone()
    ]


def register(db, meta, tool, rows, passed, *, refuted=False):
    """Record blind trials atomically. Failure outside the old project is local to this trial."""
    parent = validate(db, meta)
    source = lib.source(tool)
    mark = w.digest(source)
    if meta["mode"] == "reuse" and parent != source:
        raise ValueError("different reuse source")
    if meta["mode"] == "adapt" and (
        parent != tool["history"][0]["source"] or tool["history"][0].get("parent") != meta["parent"]
    ):
        raise ValueError("unconfirmed predecessor")
    if len(fresh(db, rows)) != len(rows):
        raise ValueError("assessment already used")
    lib.remember(db, rows)
    lib.remember(db, tool["examples"] + tool["conjectures"])
    db.executemany(
        "INSERT OR IGNORE INTO inputs VALUES(?)", [(key,) for key in tool.get("reuse_inputs", [])]
    )
    result = dict(version=mark, mode=meta["mode"], registered=False)
    lib.record(db, mark, rows, "project_check", passed)
    if not passed:
        if refuted and meta["mode"] == "reuse":
            db.execute("INSERT OR IGNORE INTO refuted_transfers VALUES(?,?)", (meta["api"], mark))
            result["skipped_on"] = meta["api"]
        return result
    if meta["mode"] == "adapt":
        misses = [failure for case in rows if (failure := w.check(parent, [case]))]
        comparable = all("actual" in m for m in misses)
        result["parent_errors"] = len(misses) if comparable else None
        if comparable:
            lib.record(db, meta["parent"], rows, "parent_check", not misses)
        if not comparable or not misses:
            return dict(result, reason="no confirmed improvement")
    db.execute("DELETE FROM refuted_transfers WHERE api=? AND tool=?", (meta["api"], mark))
    existing = db.execute("SELECT state FROM versions WHERE tool=?", (mark,)).fetchone()
    if existing:
        return dict(result, registered=existing[0] == "ready", reason="known version")
    if db.execute("SELECT count(*) FROM versions WHERE state='ready'").fetchone()[0] >= 4:
        return dict(result, reason="library full")
    db.execute("INSERT INTO versions(tool,report,state) VALUES(?,?,'ready')", (mark, w.pack(tool)))
    return dict(result, registered=True)
