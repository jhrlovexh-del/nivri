"""Private, offline verification of delivered files across installations.

A receipt binds the origin snapshot and the expected *effects* of its decisions.
It is not a signature, credential, or permission to resume a stopped operation.
"""

import base64
import hashlib
import io
import sqlite3
import zipfile
from collections import Counter
from contextlib import closing, contextmanager
from pathlib import Path

from . import (
    __version__,
    brief_flow,
    experiment_numbers,
    group_flow,
    group_reuse,
    missions,
    selection_flow,
    table_direct,
    table_flow,
)
from .mission_flow import Halt
from .store import Store, database, digest, export_file, require, restore_file, utc

CONTRACT = "nivri/delivery-check/1"
MISMATCH = "此备份的任务、依据、复核或文件与原机核对值不一致。未启用任何成员。"
OFFLINE = "恢复副本仍有原安装的可用绑定或交接授权，不能采用。"
TYPES = ("text", "table", "calculation", "bpsk", "selection", "brief", group_flow.KIND)


@contextmanager
def snapshot(path):
    """A live SQLite file may have a WAL. Do not mark it immutable."""
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        require(conn.execute("PRAGMA user_version").fetchone() == (1,), MISMATCH)
        require(conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)], MISMATCH)
        yield Store(conn, utc())


def contents(kind, artifact):
    """Inflate only an archive produced here by the existing local verifier."""
    report = hashlib.sha256(artifact["text"].encode("utf8")).hexdigest()
    if kind == "brief":
        return {"brief.txt": report}
    if kind in ("text", "selection"):
        require(kind != "text" or report == artifact["sha256"], MISMATCH)
        return {"document.md": report}
    raw = base64.b64decode(artifact["archive"], validate=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        hashes = {
            item.filename: hashlib.sha256(archive.read(item)).hexdigest() for item in archive.infolist()
        }
        require(len(hashes) == len(archive.infolist()) and hashes.get("report.md") == report, MISMATCH)
        if "hashes" in artifact:
            require(hashes == artifact["hashes"], MISMATCH)
        return hashes


def _item(s, run, events, end):
    return inspect_item(s, run, events, end)[0]


def inspect_item(s, run, events, end):
    """Verify once. Return the live view only when that exact edition is deliverable."""
    key = run["key"]
    project = s.last("project", key)
    ref = s.by_id("project", run["project_id"])
    number = run["id"]
    kind = run.get("delivery", "text")
    require(kind in TYPES and ref and ref["key"] == key and ref["id"] < number, MISMATCH)
    require(all(e["id"] > number and (not end or e["id"] < end["id"]) for e in events), MISMATCH)
    calls = sum(e["action"] == "request" for e in events)
    require(type(run["limit"]) is int and 0 <= calls <= run["limit"], MISMATCH)
    item = dict(
        id=number, kind=kind, calls=calls, events=len(events), source=digest([run, events, end])
    )
    if end is None:
        return dict(item, state="unfinished"), None
    require(end["id"] > number, MISMATCH)
    if end["status"] == "blocked":
        require(not end.get("artifact") and end.get("reason"), MISMATCH)
        if kind == group_flow.KIND:
            group_flow.verify_result(s, run, end)
        return dict(item, state="blocked"), None
    require(end["status"] == "delivered" and not end.get("reason") and end.get("artifact"), MISMATCH)
    view = missions._view(s, run, None, project)
    state = view["status"]
    artifact = view.get("artifact")
    if state == "superseded":
        # The public view must withhold a stale conclusion. Still check the historical edition.
        require(
            not artifact and kind in ("table", "calculation", "selection", "brief", group_flow.KIND),
            MISMATCH,
        )
        verifier = {
            group_flow.KIND: group_flow,
            "table": table_flow,
            "calculation": table_direct,
            "selection": selection_flow,
            "brief": brief_flow,
        }[kind]
        artifact = verifier.verified(s, run, end)
    else:
        require(state == "delivered" and artifact, MISMATCH)
    return dict(
        item, state=state, files=contents(kind, artifact)
    ), view if state == "delivered" else None


def inventory(s):
    require(s.last("start", "team"), "请使用已初始化的私人工作区。")
    runs = list(s.get("mission"))
    keys = {str(r["id"]) for r in runs}
    groups, ends = {}, {}
    for row in s.get("mission_event"):
        require(row["key"] in keys, MISMATCH)
        groups.setdefault(row["key"], []).append(row)
    for row in s.get("mission_end"):
        require(row["key"] in keys and row["key"] not in ends, MISMATCH)
        ends[row["key"]] = row
    rows = []
    authorized = {
        str(r["id"])
        for r in runs
        if r.get("delivery") == "bpsk" and ends.get(str(r["id"]), {}).get("status") == "delivered"
    }
    require(all(item["key"] in authorized for item in s.get(experiment_numbers.KIND)), MISMATCH)
    for run in runs:
        key = str(run["id"])
        try:
            rows.append(_item(s, run, groups.get(key, []), ends.get(key)))
        except (
            Halt,
            KeyError,
            ValueError,
            TypeError,
            IndexError,
            ArithmeticError,
            AttributeError,
            RecursionError,
            zipfile.BadZipFile,
        ):
            hint = ""
            if key in authorized and not s.last(experiment_numbers.KIND, key):
                hint = "备份没有原机浮点样本。请在原机核实实验并用 export --deliveries 重新导出。"
            raise ValueError(f"任务 #{key} 的原始记录、依据或交付文件未通过离线复核。" + hint) from None
    return rows


def isolated(s):
    """A matching artifact must not carry an authorization."""
    for kind in ("app_target", "local_target", "binding"):
        latest = {v["key"]: v for v in s.get(kind)}
        for row in latest.values():
            require(
                (row["mode"] == "off" and row["target"] == {})
                if kind == "binding"
                else row.get("paused") is True,
                OFFLINE,
            )
    if any(s.get("handoff")):
        from .handoff import _state

        for row in {r["key"]: r for r in s.get("handoff")}.values():
            if not s.last("handoff_stop", str(row["id"])):
                require(
                    _state(s, row, {})["status"] not in ("ready", "claimed", "submitted", "pass"),
                    OFFLINE,
                )
    stopped = {(r["key"], r["receipt"]) for r in s.get("intent_stop")}
    require(all(s.last("check_revoked", str(g["id"])) for g in s.get("check_grant")), OFFLINE)
    require(all(s.last("tool_revoked", str(g["id"])) for g in s.get("tool_grant")), OFFLINE)
    for key in {r["key"] for r in s.get("blind_plan")}:
        require((s.last("check_mode", key) or {}).get("paused") is True, OFFLINE)
    require(all((r["key"], r["id"]) in stopped for r in s.get("intent_label")), OFFLINE)
    require(
        all(s.last("method_stop", str(r["id"])) for r in s.get("mission") if group_reuse.origin(r)),
        OFFLINE,
    )


def _report(rows, checksum, expected=None):
    proof = digest([CONTRACT, checksum, rows])
    if expected is not None:
        require(expected == proof, MISMATCH)
    return dict(
        contract=CONTRACT,
        version=__version__,
        proof=proof,
        private=True,
        states=dict(Counter(r["state"] for r in rows)),
        missions=rows,
        files=sum(len(r.get("files", {})) for r in rows),
    )


def export_checked(path, destination):
    with snapshot(path) as s:
        rows = inventory(s)
        labs = [row for row in rows if row["kind"] == "bpsk" and row["state"] == "delivered"]
        if labs:
            with database() as copy:
                copy.conn.executemany(
                    "insert into entries values(?,?,?,?,?)",
                    s.conn.execute("select * from entries order by id"),
                )
                for row in labs:
                    n = row["id"]
                    experiment_numbers.retain(
                        copy, copy.by_id("mission", n), copy.last("mission_end", str(n))
                    )
                require(inventory(copy) == rows, MISMATCH)
                saved = export_file(copy, destination)
        else:
            saved = export_file(s, destination)
    return dict(**saved, deliveries=_report(rows, saved["checksum"]))


def verify_store(s, checksum, expected):
    require(isinstance(expected, str) and len(expected) == 64, MISMATCH)
    chain = "nivri/1"
    for n, row in enumerate(s.conn.execute("select * from entries order by id"), 1):
        require(row[0] == n, MISMATCH)
        chain = digest([chain, row])
        if chain == checksum:
            break
    else:
        raise ValueError(MISMATCH)
    isolated(s)
    return _report(inventory(s), checksum, expected)


def inspect(source, expected):
    with database() as s:
        restored = restore_file(s, source)
        verified = verify_store(s, restored["verified"], expected)
    return dict(**restored, deliveries=verified, offline=True)
