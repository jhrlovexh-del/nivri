"""A cached answer alone does not prove which request the adapter completed."""

import json

import pytest
from test_handoff import confirm
from test_orca_handoff import Mail, ready

from nivri.handoff import live
from nivri.store import database, digest
from scripts.orca_handoff import relay


def delivered(tmp_path):
    db, job = ready(tmp_path)
    mail = Mail()
    preview = relay(db, 1, job, "one", call=mail)
    relay(db, 1, job, "one", preview["confirm"], call=mail, attempts=1)
    assert len(mail.sent) == 1
    return db, job


@pytest.mark.parametrize(
    "table,field",
    [
        ("handoff_transport", "request"),
        ("handoff_transport", "recipient"),
        ("handoff_sent", "request_hash"),
        ("handoff_sent", "claim"),
        ("handoff_transport", "session"),
        ("handoff_transport", "envelope"),
    ],
)
def test_invalid_source_cannot_be_reviewed_or_reissued(tmp_path, table, field):
    db, job = delivered(tmp_path)
    with database(db) as s:
        change = "bad" if field in ("session", "envelope") else digest("other")
        s.conn.execute(
            "update entries set payload=json_patch(payload,?) where kind=?",
            (json.dumps({field: change}), table),
        )
        row = live(s, job)
        assert row["status"] == "disputed" and not row["matched"] and row["reply"]
        with pytest.raises(ValueError):
            confirm(s, dict(op="handoff_review", job=job, reviewer=3))
        with pytest.raises(ValueError):
            confirm(
                s,
                dict(
                    op="handoff",
                    key=row["project"],
                    expected=row["project_id"],
                    note=row["note"],
                    memory_ids=[],
                ),
            )


@pytest.mark.parametrize(
    "kind", ["handoff_sent", "handoff_transport", "handoff_reply", "handoff_claim"]
)
def test_ambiguous_chain_is_disputed(tmp_path, kind):
    db, job = delivered(tmp_path)
    with database(db) as s:
        s.conn.execute(
            "insert into entries(stamp,kind,ref,payload) select stamp,kind,ref,payload from entries where kind=?",
            (kind,),
        )
        assert not live(s, job)["matched"]


def test_unique_original_receipt(tmp_path):
    db, job = delivered(tmp_path)
    with database(db) as s:
        assert live(s, job)["matched"]


def test_duplicate_session_from_another_job_blocks_cached_proof(tmp_path):
    db, job = delivered(tmp_path)
    with database(db) as s:
        t = s.last("handoff_transport", str(job))
        s.put("handoff_transport", "other", session=t["session"], request=digest("new"))
        assert live(s, job)["status"] == "disputed"


def sample(folder, arm, marker, method, prompt=None):
    from test_model import fixture

    from nivri.service import execute

    folder.mkdir()
    db, opts = fixture(folder)
    text = prompt or f"Inspect {marker}. {method} Keep evidence."
    with database(db) as s:
        note = execute(
            s,
            dict(
                op="note", role=1, key="demo", expected=opts["expected"], kind="request", message=text
            ),
        )
        job = confirm(
            s, dict(op="handoff", key="demo", expected=opts["expected"], note=note["id"], memory_ids=[])
        )["id"]
    mail = Mail()
    req = "message_" + marker
    sender = "orca_session_id:" + ("d" if arm == "baseline" else "e") * 36

    def respond(*args, body=None):
        r = mail(*args, body=body)
        if "messageId" in r:
            r["messageId"] = req
        for msg in r.get("messages", []):
            msg["from"] = sender
            msg["payload"]["requestId"] = req
        if r.get("entries"):
            r["orcaSessionId"] = sender.split(":")[1]
            r["entries"][0]["text"] = req + "\n" + text
        return r

    fp = relay(db, 1, job, "one", call=respond)["confirm"]
    relay(db, 1, job, "one", fp, call=respond, attempts=1)
    with database(db) as s:
        assert live(s, job)["matched"]
    original = dict(
        thread_id=req,
        from_handle=sender,
        to_handle="terminal",
        body="sample reply",
        type="status",
        payload=json.dumps({"requestId": req, "botAnswer": {"from": "X"}}),
        created_at="2026-01-01T00:00:10Z",
    )
    return dict(
        db=str(db),
        arm=arm,
        job=job,
        prompt=text,
        ref=marker,
        mail=original,
        started="2026-01-01T00:00:00Z",
        ack="2026-01-01T00:00:01Z",
        criteria=[1] * 6,
        errors=0,
    )


@pytest.fixture
def manifest(tmp_path, monkeypatch):
    monkeypatch.setenv("ORCA_TERMINAL_HANDLE", "terminal")
    return dict(
        methods={"baseline": "usual", "candidate": "alternate"},
        entries=[
            sample(tmp_path / "left", "baseline", "m001", "usual"),
            sample(tmp_path / "right", "candidate", "m002", "alternate"),
        ],
    )


def test_private_comparison_is_read_only_and_cannot_adopt(manifest):
    from pathlib import Path

    from scripts.review_receipts import compare

    a, b = manifest["entries"]
    db = Path(b["db"])
    original = db.read_bytes()
    b["mail"]["created_at"] = "2026-01-01T00:00:08Z"
    report = compare(manifest)
    assert report["elapsed_ms"] == [10000, 8000] and report["ack_ms"] == [1000, 1000]
    assert report["decision"] == "review" and not report["adopted"]
    b["criteria"][-1] = 0
    manifest["entries"].append(dict(arm="candidate", missing=True))
    failed = compare(manifest)
    assert failed["decision"] == "retain" and failed["quality"] == [6, 5]
    assert failed["issued"] == 3 and failed["verified"] == 2 and failed["missing"] == [0, 1]
    assert failed["fees"] is None and failed["rework_ms"] is None
    assert all(x not in json.dumps(failed) for x in (a["ref"], b["db"], b["prompt"], "sample reply"))
    assert db.read_bytes() == original


def test_ungraded_receipts_can_only_report_verified_times(manifest):
    import subprocess
    import sys
    from pathlib import Path

    from scripts import review_receipts as review

    a, b = manifest["entries"]
    b["mail"]["created_at"] = "2026-01-01T00:00:08.000000001Z"
    db = Path(b["db"])
    original = db.read_bytes()
    for item in (a, b):
        del item["criteria"], item["errors"]
    with pytest.raises((KeyError, ValueError)):
        review.compare(manifest)
    cmd = [sys.executable, "-I", "-B", "-X", "utf8", review.__file__, "--timing-only"]
    raw = subprocess.check_output(cmd, input=json.dumps(manifest).encode())
    r = json.loads(raw)
    assert r["timing_only"] and not r["adopted"] and r["decision"] == "insufficient"
    assert r["pairs"] == r["segmented_pairs"] == 1
    assert r["elapsed_ms"] == [10000, 8000.000001]
    assert r["ack_ms"] == [1000, 1000] and r["after_ack_ms"] == [9000, 7000.000001]
    for field in ("criteria", "errors", "quality", "regressions", "sensitivity"):
        assert r[field] is None
    assert all(
        value.encode() not in raw for value in (a["ref"], b["db"], b["prompt"], b["mail"]["body"])
    )
    assert db.read_bytes() == original


def test_unknown_ack_preserves_totals_and_never_weakens_receipt_checks(manifest):
    from scripts.review_receipts import compare

    a, b = manifest["entries"]
    del b["ack"]
    manifest["entries"].append(dict(arm="baseline", missing=True))
    r = compare(manifest, timing_only=True)
    assert r["pairs"] == 1 and r["segmented_pairs"] == 0 and r["missing"] == [1, 0]
    assert r["elapsed_ms"] == [10000, 10000] and r["ack_ms"] is r["after_ack_ms"] is None
    assert r["quality"] is r["regressions"] is None
    with pytest.raises((KeyError, ValueError)):
        compare(manifest)
    for invalid in ("", "2026-01-01T00:00:11Z", "2026-01-01T00:00:00+00:60"):
        b["ack"] = invalid
        with pytest.raises(ValueError):
            compare(manifest, timing_only=True)
    b["ack"] = None
    manifest["entries"].append(a)
    with pytest.raises(ValueError, match="reused record"):
        compare(manifest, timing_only=True)
    manifest["entries"].pop()
    b["mail"]["body"] += " "
    with pytest.raises(ValueError, match="mail mismatch"):
        compare(manifest, timing_only=True)


@pytest.mark.parametrize(
    "key,value",
    [
        ("thread_id", "unrelated"),
        ("from_handle", "other"),
        ("to_handle", "another"),
        ("body", "sample reply "),
        ("created_at", "2025-01-01T00:00:00Z"),
    ],
)
def test_mail_mismatch_is_not_a_valid_pair(manifest, key, value):
    from scripts.review_receipts import compare

    manifest["entries"][0]["mail"][key] = value
    with pytest.raises(ValueError):
        compare(manifest)


def test_changed_method_reused_receipt_and_material_mismatch(manifest):
    from scripts.review_receipts import compare

    a, b = manifest["entries"]
    with pytest.raises(ValueError):
        compare({**manifest, "entries": [a, a]})
    with pytest.raises(ValueError):
        compare({**manifest, "methods": dict(baseline="wrong", candidate="alternate")})
    b["prompt"] += " extra material"
    with pytest.raises(ValueError):
        compare(manifest)


def test_different_scope_unpaired(tmp_path, manifest):
    from scripts.review_receipts import compare

    manifest["entries"][1] = sample(
        tmp_path / "more", "candidate", "m003", "alternate", "m003 alternate another task"
    )
    report = compare(manifest)
    assert report["pairs"] == 0 and report["unpaired"] == 2 and report["decision"] == "insufficient"


def test_missing_envelope_only_preserves_explicit_worker_failure(tmp_path):
    from nivri.connect import agent

    db, job = ready(tmp_path)
    with database(db) as s:
        key = str(job)
        packet = agent(s, 1, dict(op="handoff_claim", job=job))
        s.put(
            "handoff_sent",
            key,
            request=digest("synthetic"),
            terminal=digest("local"),
            claim=s.last("handoff_claim", key)["id"],
            request_hash=digest(packet["message"]),
            recipient=digest("recipient"),
            provider=digest("worker"),
            name=digest("fixture"),
        )
        assert live(s, job)["awaiting_mail"]
        agent(
            s,
            1,
            dict(op="handoff_reply", job=job, claim=packet["claim"], text="stopped", result="failed"),
        )
        row = live(s, job)
        assert row["status"] == "failed" and not row["matched"]
        s.conn.execute(
            "update entries set payload=json_set(payload,'$.result','done') where kind='handoff_reply'"
        )
        assert live(s, job)["status"] == "disputed"


def test_local_explanation_uses_verified_totals_only(manifest):
    from scripts.review_receipts import compare, explain

    left, right = manifest["entries"]
    left["mail"]["created_at"] = "2026-01-01T00:00:08Z"
    right["criteria"][-1] = 0
    right["errors"] = 1
    text = explain(compare(manifest))
    assert "保留通常流程" in text and "8.000 → 10.000" in text
    assert "适用范围少满足 1 次" in text and "受理后 +2.000" in text and "新增错误 1 个" in text
    assert "只有一种材料" in text and "未投递" in text
    assert all(v not in text for v in (left["ref"], right["db"], left["prompt"], "sample reply"))
    manifest["entries"].pop()
    assert "缺少可比较" in explain(compare(manifest))


@pytest.mark.parametrize(
    "ack,expected",
    [
        ("00", "仅优化受理前，即使降至零仍差 2.250 秒"),
        ("01", "仅优化受理前，即使降至零仍差 1.250 秒"),
        ("11", "仅优化受理后，即使降至零仍差 1.000 秒"),
        ("05", "仅优化受理前，需削减该段约 45.00%"),
    ],
)
def test_break_even_is_relative_to_candidate(manifest, ack, expected):
    from scripts.review_receipts import compare, explain

    _, right = manifest["entries"]
    right["mail"]["created_at"] = "2026-01-01T00:00:12.250Z"
    right["ack"] = f"2026-01-01T00:00:{ack}Z"
    report = compare(manifest)
    assert report["decision"] == "retain"
    message = explain(report)
    assert "2.250 秒（候选总耗时的约 18.37%）" in message
    assert expected in message
    right["ack"] = "2026-01-01T00:00:01Z"
    right["mail"]["created_at"] = "2026-01-01T00:00:10Z"
    assert "仅优化" not in explain(compare(manifest))


def test_submillisecond_receipts_keep_their_order_and_split(manifest):
    from scripts.review_receipts import compare, explain

    left, right = manifest["entries"]
    for entry in (left, right):
        entry["ack"] = "2026-01-01T00:00:00.000151Z"
    left["mail"]["created_at"] = "2026-01-01T00:00:00.000352Z"
    right["mail"]["created_at"] = "2026-01-01T00:00:00.000410Z"
    report = compare(manifest)
    assert report["elapsed_ms"] == [0.352, 0.410]
    assert report["after_ack_ms"] == [0.201, 0.259]
    assert report["sensitivity"]["all_pairs"]["elapsed_ms"] == 0.058
    assert report["slower_pairs"] == 1 and report["decision"] == "retain"
    assert "0.000352 → 0.000410" in explain(report)
    assert "0.000058 秒" in explain(report)
    assert json.loads(json.dumps(report)) == report


def test_rounding_each_entry_can_reverse_the_total(monkeypatch, manifest):
    from copy import deepcopy

    from scripts import review_receipts as review

    originals = manifest["entries"]
    # Verify timestamps using the same original fixtures, isolate the grouping
    # check with synthetic unique material and transport ids below.
    entries = []
    for group, times in enumerate(((503, 497), (503, 497), (87, 410))):
        for i, microseconds in enumerate(times):
            fixture = deepcopy(originals[i])
            fixture["ack"] = fixture["started"]
            fixture["mail"]["created_at"] = f"2026-01-01T00:00:00.{microseconds:06d}Z"
            row = review._read(fixture, manifest["methods"][fixture["arm"]])
            unique = str(len(entries))
            entries.append(
                dict(
                    row, arm=fixture["arm"], scope=(group,), ref=unique, request=unique, session=unique
                )
            )
    monkeypatch.setattr(review, "_read", lambda entry, method: entry)
    report = review.compare(dict(manifest, entries=entries))
    assert report["decision"] == "retain"
    assert report["elapsed_ms"] == [1.093, 1.404]
    assert report["sensitivity"]["time_direction_stable"] is False
    assert not report["adopted"]


def test_one_microsecond_gap_is_not_printed_as_zero(manifest):
    from scripts.review_receipts import compare, explain

    manifest["entries"][1]["mail"]["created_at"] = "2026-01-01T00:00:10.000001Z"
    report = compare(manifest)
    summary = explain(report)
    assert "0.000001 秒" in summary and "不足 0.01%" in summary
    assert "0.00%" not in summary and "不能证明时钟准确" in summary
    assert report["decision"] == "retain"


def test_precise_cli_report_is_read_only_and_aggregate_only(manifest):
    import subprocess
    import sys
    from pathlib import Path

    from scripts import review_receipts

    first, second = manifest["entries"]
    second["mail"]["created_at"] = "2026-01-01T00:00:10.000001Z"
    db = Path(second["db"])
    original = db.read_bytes()
    cmd = [sys.executable, "-I", "-B", "-X", "utf8", review_receipts.__file__]
    raw = json.dumps(manifest).encode()
    output = subprocess.check_output(cmd, input=raw)
    prose = subprocess.check_output([*cmd, "--explain"], input=raw)
    assert json.loads(output)["elapsed_ms"] == [10000, 10000.001]
    assert b"10.000001" in prose
    for private in (first["ref"], second["prompt"], second["db"], "sample reply"):
        assert private.encode() not in output + prose
    assert db.read_bytes() == original


def test_parallel_waits_do_not_imply_faster_completion(monkeypatch):
    from datetime import datetime, timedelta, timezone

    from scripts import review_receipts as review

    entries = []
    for i in range(2):
        for arm, start, elapsed in (("baseline", 0, 10000), ("candidate", 20 + 8 * i, 8000)):
            key = str(i) + arm
            entries.append(
                dict(
                    arm=arm,
                    ref=key,
                    session=key,
                    request=key,
                    scope=(i,),
                    quality=6,
                    start=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=start),
                    elapsed_ms=elapsed,
                    ack_ms=100,
                    flags=[1] * 6,
                    errors=0,
                )
            )
    monkeypatch.setattr(review, "_read", lambda row, method: row)
    report = review.compare(dict(methods=dict(baseline="left", candidate="right"), entries=entries))
    assert report["elapsed_ms"] == [20000, 16000]
    assert report["covered_ms"] == [10000, 16000]
    assert report["shared_ms"] == 0
    assert report["decision"] == "insufficient" and not report["adopted"]
    assert "逐件累计与去重后的方向不一致" in review.explain(report)
    for entry in entries:
        entry["arm"] = "candidate" if entry["arm"] == "baseline" else "baseline"
    reverse = review.compare(dict(methods=dict(baseline="left", candidate="right"), entries=entries))
    assert reverse["direction_conflict"] and reverse["decision"] == "retain"
    assert "逐件累计持平需节省 4.000 秒" in review.explain(reverse)


def test_same_instant_different_offsets_and_duplicate_wait(manifest):
    from scripts.review_receipts import compare, explain

    a, b = manifest["entries"]
    b["started"] = "2026-01-01T08:00:00.000001+08:00"
    report = compare(manifest)
    assert report["covered_ms"] == [10000, 9999.999]
    assert report["shared_ms"] == 9999.999
    assert "两流程同时有任务在途 9.999999 秒" in explain(report)
    assert "2026-" not in json.dumps(report)
    a["mail"]["created_at"] = a["ack"]
    assert compare(manifest)["decision"] == "retain"


def test_partial_live_checks_cover_one_window():
    from scripts.review_receipts import _covered

    # Snapshot in 10 ms ticks. The first two checks started together.
    windows = [(2692, 3689), (0, 3689), (0, 3689)]
    assert sum(end - start for start, end in windows) == 8375
    assert _covered(windows) == 3689
    assert _covered([(6, 8), (1, 4), (3, 5), (8, 9), (14, 14)]) == 7


def test_covered_matches_counting_active_ticks():
    from itertools import combinations_with_replacement, product

    from scripts.review_receipts import _covered

    windows = list(combinations_with_replacement(range(5), 2))
    for group in product(windows, repeat=3):
        active = {tick for start, end in group for tick in range(start, end)}
        assert _covered(group) == len(active)


def test_real_clock_difference_survives_iso_roundtrip():
    from decimal import Decimal

    from scripts.review_receipts import _milliseconds, _time

    a, b = map(_time, ["2026-12-19T12:45:20.528799169Z", "2026-12-19T12:45:20.528799920Z"])
    assert _milliseconds(b - a) == Decimal("0.000751")
    assert b == _time("2026-12-19T20:45:20,528799920+08:00")


def test_nanosecond_order_reversal_and_overlap(manifest):
    from scripts.review_receipts import compare, explain

    a, b = manifest["entries"]
    a["started"] = "2026-01-01T00:00:00.000000900Z"
    a["ack"] = "2026-01-01T00:00:00.000000920Z"
    a["mail"]["created_at"] = "2026-01-01T00:00:00.000001100Z"
    b["started"] = "2026-01-01T00:00:00.000000100Z"
    b["ack"] = "2026-01-01T00:00:00.000000120Z"
    b["mail"]["created_at"] = "2026-01-01T00:00:00.000000950Z"
    report = compare(manifest)
    assert report["decision"] == "retain" and report["slower_pairs"] == 1
    assert report["candidate_first"] == 1
    assert report["elapsed_ms"] == report["covered_ms"] == [0.0002, 0.00085]
    assert report["shared_ms"] == 0.00005
    assert report["after_ack_ms"] == [0.00018, 0.00083]
    assert report["sensitivity"]["all_pairs"]["elapsed_ms"] == 0.00065
    assert "0.000000650 秒" in explain(report)


def test_submicrosecond_negative_wait_is_not_zero(manifest):
    from scripts.review_receipts import compare

    item = manifest["entries"][0]
    item["started"] = "2026-01-01T00:00:01.000000001Z"
    with pytest.raises(ValueError, match="invalid time order"):
        compare(manifest)


@pytest.mark.parametrize(
    "stamp",
    [
        "2026-01-01T00:00:00.0000000001Z",
        "2026-01-01T00:00:00.001234567",
        "2026-01-01T00:00:00.123456789+00:00:00.000000001",
    ],
)
def test_unsupported_precision_or_zone_is_never_silently_truncated(stamp):
    from scripts.review_receipts import _time

    with pytest.raises(ValueError):
        _time(stamp)


def test_large_interval_cannot_lose_one_nanosecond_in_public_report(manifest):
    from scripts.review_receipts import compare

    manifest["entries"][1]["mail"]["created_at"] = "2027-01-01T00:00:00.000000001Z"
    with pytest.raises(ValueError, match="report precision"):
        compare(manifest)


def test_one_nanosecond_is_visible_without_publishing_raw_times(manifest):
    import subprocess
    import sys

    from scripts import review_receipts

    stamp = "2026-01-01T00:00:10.000000001Z"
    manifest["entries"][1]["mail"]["created_at"] = stamp
    cmd = [sys.executable, "-I", "-B", "-X", "utf8", review_receipts.__file__]
    raw = json.dumps(manifest).encode()
    output = subprocess.check_output(cmd, input=raw)
    prose = subprocess.check_output([*cmd, "--explain"], input=raw)
    assert json.loads(output)["elapsed_ms"] == [10000, 10000.000001]
    assert b"10.000000001" in prose and b"0.000000001" in prose
    assert stamp.encode() not in output + prose


@pytest.mark.parametrize("zone", ["Z", "+00:00", "+0800", "-03:30"])
def test_fractional_stamp_matches_independent_integer_count_across_epoch(zone):
    from scripts.review_receipts import _time

    before, after = {
        "Z": ("1969-12-31T23:59:59", "1970-01-01T00:00:00"),
        "+00:00": ("1969-12-31 23:59:59", "1970-01-01 00:00:00"),
        "+0800": ("19700101T075959", "19700101T080000"),
        "-03:30": ("1969-12-31T20:29:59", "1969-12-31T20:30:00"),
    }[zone]
    for width in range(1, 10):
        digits = "987654321"[:width]
        ns = int(digits) * 10 ** (9 - width)
        assert _time(before + "." + digits + zone) == ns - 10**9
        assert _time(after + "," + digits + zone) == ns


def test_kathmandu_gap():
    from scripts.review_receipts import _time

    before = _time("1985-12-31T23:59:59+05:30")
    after = _time("1986-01-01T00:15:00+05:45")
    assert after - before == 10**9
    assert before == _time("1985-12-31T18:29:59Z")
    assert after == _time("1985-12-31T18:30:00Z")


@pytest.mark.parametrize(
    "zone", ["+04:90", "-00:60", "+0560", "-12:99", "+00:00:60", "+01:61:01", "-005960"]
)
@pytest.mark.parametrize("fraction", ["", ".001"])
def test_invalid_zone_fields(zone, fraction):
    from scripts.review_receipts import _time

    with pytest.raises(ValueError):
        _time("2026-01-01T05:30:08" + fraction + zone)


def test_invalid_offset_must_not_qualify_for_review(manifest):
    from scripts.review_receipts import compare

    candidate = manifest["entries"][1]
    candidate["mail"]["created_at"] = "2026-01-01T05:30:08+04:90"
    with pytest.raises(ValueError):
        compare(manifest)


def test_zone_fields_match_independent_integer_arithmetic():
    from scripts.review_receipts import _time

    for sign, direction in (("+", 1), ("-", -1)):
        for h in range(25):
            for m in range(100):
                for sep in (":", ""):
                    raw = f"1970-01-01T00:00:00.000000001{sign}{h:02d}{sep}{m:02d}"
                    if h < 24 and m < 60:
                        assert _time(raw) == 1 - direction * (h * 3600 + m * 60) * 10**9
                    else:
                        with pytest.raises(ValueError):
                            _time(raw)


@pytest.mark.parametrize("key", ["started", "ack", "created_at"])
def test_invalid_offset_cli_does_not_expose_original(manifest, key):
    import subprocess
    import sys

    from scripts import review_receipts

    row = manifest["entries"][1]
    stamp = "2026-01-01T05:30:08+04:90"
    (row["mail"] if key == "created_at" else row)[key] = stamp
    proc = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", review_receipts.__file__, "--explain"],
        input=json.dumps(manifest).encode(),
        capture_output=True,
    )
    assert proc.returncode != 0 and not proc.stdout
    assert "时区偏移".encode() in proc.stderr
    assert all(
        value.encode() not in proc.stderr for value in (stamp, row["ref"], row["prompt"], row["db"])
    )


@pytest.mark.parametrize("zone", ["+05", "+0500", "+05:00", "+050000", "+05:00:00"])
def test_historical_offset_forms_keep_same_instant(zone):
    from scripts.review_receipts import _time

    assert _time("1970-01-01T05:00:00" + zone) == 0


def test_integer_second_zone_preserves_historical_local_mean_time():
    from scripts.review_receipts import _time

    # Last second before Kathmandu moved from local mean time to +05:30.
    assert _time("1919-12-31T23:59:59+05:41:16") == _time("1919-12-31T18:18:43Z")
