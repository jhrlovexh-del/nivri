"""Compare the post-review path with an actual delivery, using an in-memory prefix only."""

import base64
from hashlib import sha256
from math import isfinite
from pathlib import Path

from . import document_trace, missions, portable, terminal_delivery
from .store import database, digest, integer, require

BAD = "这份记录无法从末次复核独立重建相同的交付。未改工作区或派工。"
FORMAT = "nivri/terminal-audit/1"


def payload(row, exclude):
    return {k: v for k, v in row.items() if k not in exclude}


def render(s, run, end, kind):
    if kind == "text":
        artifact = document_trace.verified(s, run, end, missions.choose)
    else:
        artifact = terminal_delivery.FLOWS[kind].verified(s, run, end)
    if kind in ("table", "bpsk"):
        return base64.b64decode(artifact["archive"], validate=True)
    return artifact["text"].encode("utf8")


def inspect_download(path, expected, kind):
    path = Path(path)
    require(not str(path).startswith(("//", "\\\\")) and path.is_file() and not path.is_symlink(), BAD)
    with path.open("rb") as stream:
        raw = stream.read(2 * len(expected) + 1)
    exact = raw == expected
    # Never trim text, ignore BOMs, reinterpret mixed line endings or unpack an untrusted ZIP.
    crlf = (
        not exact
        and kind in ("text", "brief", "selection")
        and b"\r" not in expected
        and raw == expected.replace(b"\n", b"\r\n")
    )
    require(exact or crlf, BAD)
    return dict(
        bytes_equal=exact,
        only_crlf=crlf,
        provided_sha256=sha256(raw).hexdigest(),
        rebuilt_sha256=sha256(expected).hexdigest(),
    )


def compare(source, number, download=None, *, export=False):
    run = source.by_id("mission", integer(number, 1))
    key = str(number)
    require(run and run.get("delivery", "text") in terminal_delivery.STAGES, BAD)
    events = list(source.get("mission_event", key))
    ends = list(source.get("mission_end", key))
    require(len(ends) == 1 and ends[0]["status"] == "delivered", BAD)
    end = ends[0]
    require(
        type(end["seconds"]) in (float, int) and 0 <= end["seconds"] and isfinite(end["seconds"]), BAD
    )
    require(events and not document_trace.unresolved(events), BAD)
    reply = next((e for e in reversed(events) if e["action"] == "response"), None)
    require(reply and end.get("committed_review", reply["id"]) == reply["id"], BAD)
    require(run["id"] < reply["id"] < end["id"], BAD)
    # The experimental copy never receives the old verdict, final events or delivery.
    with database() as scratch:
        scratch.conn.executemany(
            "insert into entries values(?,?,?,?,?)",
            source.conn.execute(
                "select id,stamp,kind,ref,payload from entries where id<=? order by id", (reply["id"],)
            ),
        )
        independent = scratch.by_id("mission", number)
        require(
            terminal_delivery.attempt(scratch, independent, reply["id"], missions.choose, lambda: 0.0),
            BAD,
        )
        new = scratch.last("mission_end", key)
        require(new and new["status"] == "delivered" and new["committed_review"] == reply["id"], BAD)
        after = list(scratch.get("mission_event", key))
        recovered = portable._item(scratch, independent, after, new)
        data = render(scratch, independent, new, recovered["kind"]) if download or export else None
    # Verify both time-bound chains separately. Never supply the old timestamp to the new run.
    original = portable._item(source, run, events, end)
    require(original["calls"] == recovered["calls"] and original["files"] == recovered["files"], BAD)
    require(
        digest(payload(end["artifact"], {"trace"})) == digest(payload(new["artifact"], {"trace"})), BAD
    )

    def trace(rows):
        return [payload(e, {"at"}) for e in rows if e["id"] > reply["id"]]

    require(trace(events) and digest(trace(events)) == digest(trace(after)), BAD)
    result = dict(
        run=number,
        kind=original["kind"],
        state=original["state"],
        original_calls=original["calls"],
        response=reply["id"],
        events_rebuilt=len(trace(events)),
        files=original["files"],
        source=original["source"],
        already_atomic="committed_review" in end,
        matched=True,
    )
    if download is not None:
        result["download"] = inspect_download(download, data, result["kind"])
    if export:
        require(result["state"] == "delivered", BAD)
        result["export_sha256"] = sha256(data).hexdigest()
    return result, data if export else None


def audit(path, numbers, downloads=None, *, save=None):
    require(numbers and len(set(numbers)) == len(numbers), "请逐项指定不同的已交付任务编号。")
    require(downloads is None or len(downloads) == len(numbers), "下载文件请按任务顺序逐一指定。")
    require(save is None or len(numbers) == 1, "另存时一次只选一个当前有效任务。")
    require(
        not str(path).startswith(("//", "\\\\"))
        and Path(path).is_file()
        and not Path(path).is_symlink(),
        BAD,
    )
    try:
        with portable.snapshot(path) as source:
            pairs = [
                compare(source, n, downloads[i] if downloads else None, export=save is not None)
                for i, n in enumerate(numbers)
            ]
    except (document_trace.Gap, *document_trace.ERRORS, AttributeError, RecursionError):
        raise ValueError(BAD) from None
    if save is not None:
        row, data = pairs[0]
        path = Path(save)
        suffix = {"table": ".zip", "bpsk": ".zip", "brief": ".txt"}.get(row["kind"], ".md")
        require(
            not str(path).startswith(("//", "\\\\"))
            and path.suffix.lower() == suffix
            and not path.exists()
            and not path.is_symlink(),
            "请指定未使用的本机文件名，扩展名为 " + suffix,
        )
        with path.open("xb") as out:
            out.write(data)
    record = dict(format=FORMAT, offline=True, new_calls=0, results=[row for row, _ in pairs])
    return dict(record, proof=digest(record))
