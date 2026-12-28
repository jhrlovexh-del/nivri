"""A copied row is neither a verified result nor an active authorization."""

import hashlib
import json
import sqlite3
from unittest.mock import patch

import pytest
from test_document_trace import delivered, modify, truncated
from test_goal_routing import MEASURE, RAW, propose, source
from test_selection_direct import room
from test_source_revisions import revise, sample

from nivri import cli, portable, staging
from nivri.store import database, digest, encode, restore_file


def test_cli_checked_round_trip_keeps_the_original_review_but_no_live_bindings(tmp_path, monkeypatch):
    _, _, _, run = delivered(tmp_path)
    db = tmp_path / "personal.sqlite3"
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    backup = tmp_path / "本人备份.jsonl"
    home = tmp_path / "new"
    monkeypatch.setenv("NIVRI_HOME", str(tmp_path))
    with (
        patch("nivri.connections.infer", side_effect=AssertionError),
        patch("socket.socket.connect", side_effect=AssertionError),
    ):
        origin = cli.run(["export", str(backup), "--deliveries"])
        report = origin["deliveries"]
        proof = report["proof"]
        assert len(proof) == 64 and report["states"] == {"delivered": 1} and report["files"] == 1
        (item,) = report["missions"]
        assert item["id"] == run["id"] and item["files"]["document.md"] == run["artifact"]["sha256"]
        assert run["artifact"]["text"] not in encode(report) and run["goal"] not in encode(report)
        assert before == hashlib.sha256(db.read_bytes()).hexdigest()
        monkeypatch.setenv("NIVRI_HOME", str(tmp_path / "unused"))
        checked = cli.run(["check-backup", str(backup), "--expect", proof])
        assert checked["offline"] and checked["deliveries"] == report
        assert not (tmp_path / "unused").exists()
        staged = cli.run(["stage", str(backup), str(home), "--expect", proof])
        assert staged["deliveries"] == report
        assert (home / "rollback.jsonl").read_bytes() == backup.read_bytes()
        with portable.snapshot(home / "personal.sqlite3") as s:
            assert portable.inventory(s) == report["missions"]
            portable.isolated(s)
            assert all(s.last("binding", r["key"])["mode"] == "off" for r in s.get("binding"))
            with pytest.raises(sqlite3.OperationalError):
                s.put("preview", "probe", never=True)
        with pytest.raises(FileExistsError):
            staging.stage(backup, home, expected=proof)
        with pytest.raises(FileExistsError):
            portable.export_checked(db, backup)


def test_wrong_receipt_or_reserialized_backup_fails_before_creating_the_destination(tmp_path):
    delivered(tmp_path)
    db = tmp_path / "personal.sqlite3"
    backup = tmp_path / "archive"
    proof = portable.export_checked(db, backup)["deliveries"]["proof"]
    path = tmp_path / "no"
    for bad in ("", "0" * 64, proof + "0"):
        with pytest.raises(ValueError):
            staging.stage(backup, path, expected=bad)
        assert not path.exists()
    # A new footer can be produced, but it cannot replace the original separately pinned receipt.
    rows = [json.loads(r) for r in backup.read_text(encoding="utf8").splitlines()][:-1]
    rows[0][4] = rows[0][4] + " "
    chain = "nivri/1"
    for row in rows:
        chain = digest([chain, row])
    altered = tmp_path / "changed"
    altered.write_text(
        "".join(encode(r) + "\n" for r in [*rows, dict(format="nivri/1", checksum=chain)]),
        encoding="utf8",
    )
    with database() as memory:
        assert restore_file(memory, altered)["verified"] == chain
    with pytest.raises(ValueError):
        staging.stage(altered, path, expected=proof)
    assert not path.exists()


def test_invalid_receipt_never_receives_a_new_verified_export(tmp_path):
    _, _, _, run = delivered(tmp_path)
    path = tmp_path / "personal.sqlite3"
    modify(path, run["artifact"]["draft"], lambda d: d.update(text="改过的内容不能再用原复核。"))
    with pytest.raises(ValueError, match="离线复核"):
        portable.export_checked(path, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()


def test_correction_remains_historical_even_when_the_original_archive_is_valid(tmp_path):
    path = tmp_path / "personal.sqlite3"
    run, _, _, ref, _ = sample(path)
    revise(path, ref, run["citation"]["id"])
    backup = tmp_path / "old.backup"
    report = portable.export_checked(path, backup)["deliveries"]
    assert report["states"] == {"superseded": 1}
    assert report["missions"][0]["files"] == run["artifact"]["hashes"]
    assert portable.inspect(backup, report["proof"])["deliveries"] == report
    modify(path, run["artifact"]["review"], lambda obj: obj.update(text="wrong"))
    with pytest.raises(ValueError):
        portable.export_checked(path, tmp_path / "other")


def test_unanswered_request_is_kept_as_history_without_starting_work(tmp_path):
    _, _, log, _, path = truncated(tmp_path, lambda e: e["kind"] == "request")
    old = list(log)
    backup = tmp_path / "unfinished"
    report = portable.export_checked(path, backup)["deliveries"]
    assert report["states"] == {"unfinished": 1} and not report["files"]
    assert portable.inspect(backup, report["proof"])["deliveries"] == report
    assert old == log


def test_no_inference_calculation_and_nonexistent_live_home(tmp_path):
    path, _, ref, call, _ = room(tmp_path)
    source(path, ref, RAW)
    _, cmd = propose(call, MEASURE)
    call("start", **cmd)
    backup = tmp_path / "calc"
    report = portable.export_checked(path, backup)["deliveries"]
    assert report["states"] == {"delivered": 1} and report["missions"][0]["calls"] == 0
    assert portable.inspect(backup, report["proof"])["deliveries"] == report
    missing = tmp_path / "not-found"
    with pytest.raises(sqlite3.OperationalError):
        portable.export_checked(missing, tmp_path / "unused")
    assert not missing.exists()


def test_migration_also_revokes_trials_and_checks_the_whole_saved_prefix(tmp_path):
    delivered(tmp_path)
    db = tmp_path / "personal.sqlite3"
    with database(db) as source_db:
        grant = source_db.put("check_grant", "team", stamp="trial")
        source_db.put("blind_plan", "team", description="private")
        source_db.put("intent_label", "team", receipt=7)
    backup = tmp_path / "move"
    receipt = portable.export_checked(db, backup)
    dest = tmp_path / "dest"
    proof = receipt["deliveries"]["proof"]
    staging.stage(backup, dest, expected=proof)
    with database(dest / "personal.sqlite3") as restored:
        assert restored.last("check_revoked", str(grant["id"]))
        assert restored.last("check_mode", "team")["paused"]
        assert restored.last("intent_stop", "team")
        portable.verify_store(restored, receipt["checksum"], proof)
        restored.conn.execute("update entries set payload=payload||' ' where id=1")
        with pytest.raises(ValueError, match="原机"):
            portable.verify_store(restored, receipt["checksum"], proof)
        restored.put("check_grant", "team", stamp="reactivated")
        with pytest.raises(ValueError, match="授权"):
            portable.isolated(restored)
