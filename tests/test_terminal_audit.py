"""Blind comparison of finalization paths, without exposing original messages to the new run."""

import hashlib
import json

import pytest
from test_document_trace import delivered, modify
from test_table_projects import launch

from nivri import cli, provider, terminal_audit, terminal_delivery
from nivri.store import database, encode


def test_copy_hides_old_approval_and_delivery_and_never_mutates_live_store(tmp_path, monkeypatch):
    path = tmp_path / "personal.sqlite3"
    body, seen, board, _ = launch(path)
    assert not board.active and body["status"] == "delivered"

    def forbidden(*args, **kwargs):
        pytest.fail("offline comparison requested a live provider")

    monkeypatch.setattr(provider, "Control", forbidden)
    original = terminal_delivery.attempt
    entered = []

    def isolated(s, run, reply, *args):
        assert not list(s.get("mission_end"))
        assert s.conn.execute("select max(id) from entries").fetchone() == (reply,)
        assert s.conn.execute("pragma database_list").fetchone()[-1] == ""
        assert not any(e["action"] == "inspection" for e in s.get("mission_event"))
        entered.append(reply)
        return original(s, run, reply, *args)

    monkeypatch.setattr(terminal_delivery, "attempt", isolated)
    before = path.read_bytes()
    report = cli.run(["audit-closure", str(path), str(body["id"])])
    assert report["offline"] and report["new_calls"] == 0
    row = report["results"][0]
    assert entered == [row["response"]] and row["kind"] == "table" and row["already_atomic"]
    assert row["original_calls"] == len(seen) and row["matched"] and row["events_rebuilt"] == 1
    assert row["files"]["report.md"] == hashlib.sha256(body["artifact"]["text"].encode()).hexdigest()
    assert body["goal"] not in encode(report) and "messages" not in encode(report)
    assert before == path.read_bytes()


def test_compare_text_rework_without_copying_later_decisions(tmp_path):
    _, _, log, run = delivered(tmp_path, separate=False)
    result = terminal_audit.audit(tmp_path / "personal.sqlite3", [run["id"]])["results"][0]
    assert result["matched"] and result["kind"] == "text" and result["original_calls"] == len(log)
    assert result["files"]["document.md"] == run["artifact"]["sha256"]


@pytest.mark.parametrize("alter", ["committed_review", "extra", "draft", "terminal", "task", "receipt"])
def test_no_fabricated_success_for_bad_or_extra_receipts(tmp_path, alter):
    path = tmp_path / "project.sqlite"
    run, *_ = launch(path)
    key = str(run["id"])
    with database(path) as s:
        end = s.last("mission_end", key)
        reply = end["committed_review"]
        last = s.last("mission_event", key)
        if alter == "extra":
            s.put("mission_end", key, status="delivered")
    if alter == "committed_review":
        modify(path, end["id"], lambda d: d.update(committed_review=reply - 1))
    if alter == "terminal":
        modify(path, last["id"], lambda d: d.update(review=reply - 1))
    if alter == "receipt":
        modify(path, reply, lambda d: d.update(text=json.dumps({"verdict": "返工", "target": "q1"})))
    if alter == "draft":
        modify(path, end["id"], lambda d: d["artifact"].update(draft=reply))
    if alter == "task":
        modify(path, run["id"], lambda d: d.update(goal="different"))
    before = path.read_bytes()
    with pytest.raises(ValueError):
        terminal_audit.audit(path, [run["id"]])
    assert before == path.read_bytes()


def test_lf_crlf_and_reissued_bytes_are_distinct_from_altered_words(tmp_path):
    _, _, _, run = delivered(tmp_path, separate=False)
    path = tmp_path / "personal.sqlite3"
    raw = run["artifact"]["text"].encode("utf8")
    assert b"\n" in raw
    given = tmp_path / "old.md"
    given.write_bytes(raw.replace(b"\n", b"\r\n"))
    fresh = tmp_path / "rebuilt.md"
    report = cli.run(
        ["audit-closure", str(path), str(run["id"]), "--downloads", str(given), "--save", str(fresh)]
    )
    result = report["results"][0]
    assert result["download"]["only_crlf"] and not result["download"]["bytes_equal"]
    assert result["download"]["rebuilt_sha256"] == result["export_sha256"]
    assert fresh.read_bytes() == raw and given.read_bytes() != raw
    with pytest.raises(ValueError):
        terminal_audit.audit(path, [run["id"]], save=fresh)
    exact = terminal_audit.audit(path, [run["id"]], [fresh])["results"][0]
    assert exact["download"]["bytes_equal"] and not exact["download"]["only_crlf"]
    given.write_bytes(raw + b"x")
    dest = tmp_path / "never.md"
    with pytest.raises(ValueError):
        terminal_audit.audit(path, [run["id"]], [given], save=dest)
    assert not dest.exists() and given.read_bytes() == raw + b"x"


@pytest.mark.parametrize(
    "raw",
    [b"x\r\ny\n", b"x\ny", b"x\ry\r", b"\xef\xbb\xbfx\ny\n", b"y\nx\n", b"x \ny\n", b"x\ny\n\x00"],
)
def test_no_silent_text_normalization(tmp_path, raw):
    path = tmp_path / "input.md"
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        terminal_audit.inspect_download(path, b"x\ny\n", "text")


def test_zip_equivalence_is_checked_on_bytes_without_opening_input_archive(tmp_path):
    import base64

    path = tmp_path / "project.sqlite"
    run, *_ = launch(path)
    raw = base64.b64decode(run["artifact"]["archive"])
    archive = tmp_path / "old.zip"
    archive.write_bytes(raw)
    result = terminal_audit.audit(path, [run["id"]], [archive], save=tmp_path / "copy.zip")
    assert result["results"][0]["download"]["bytes_equal"]
    assert (tmp_path / "copy.zip").read_bytes() == raw
    archive.write_bytes(raw + b"postscript")
    with pytest.raises(ValueError):
        terminal_audit.audit(path, [run["id"]], [archive])
    with pytest.raises(ValueError):
        terminal_audit.audit(path, [run["id"]], save=tmp_path / "wrong.md")
    with pytest.raises(ValueError):
        terminal_audit.audit(path, [run["id"]], [archive, archive])


@pytest.mark.parametrize("ids", [[], [1, 1], [0], [999]])
def test_missing_unissued_and_duplicate_numbers_fail_without_creating_a_workspace(tmp_path, ids):
    dest = tmp_path / "untouched.sqlite"
    with pytest.raises(ValueError):
        terminal_audit.audit(dest, ids)
    assert not dest.exists()
