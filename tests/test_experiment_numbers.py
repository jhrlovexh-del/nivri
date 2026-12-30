"""Cross-libm replay is an extra witness and must preserve the original CSV and approvals exactly."""

import math
from dataclasses import replace
from unittest.mock import patch

import pytest
from test_lab_delivery import models, start
from test_lab_delivery import simulated_container as simulated_container
from test_lab_lessons import lab as lab
from test_lab_lessons import next_run

from nivri import bpsk, lab_flow, portable, staging
from nivri import experiment_numbers as numbers
from nivri.store import database


@pytest.fixture
def sealed(tmp_path, simulated_container):
    path = tmp_path / "source"
    backup = tmp_path / "backup"
    _, _, run = start(path, models([]))
    assert run["status"] == "delivered"
    receipt = portable.export_checked(path, backup)
    with database(path) as s:
        assert not list(s.get(numbers.KIND))
    stage = tmp_path / "test"
    staging.stage(backup, stage, expected=receipt["deliveries"]["proof"])
    with database(stage / "personal.sqlite3") as s:
        saved = s.by_id("mission", run["id"])
        end = s.last("mission_end", str(run["id"]))
        yield s, saved, end, receipt, stage, backup


def test_native_last_bit_drift_does_not_change_decisions_or_edition(sealed, monkeypatch, tmp_path):
    s, run, end, receipt, stage, backup = sealed
    original = lab_flow.verified(s, run, end)
    reference = bpsk.replay.samples
    theory = bpsk.replay.theory

    def moved(spec):
        for d, i, b, x in reference(spec):
            yield d, i, b, math.nextafter(x, math.inf) if i == 3 else x

    monkeypatch.setattr(bpsk.replay, "samples", moved)
    with portable.snapshot(tmp_path / "source") as original_store:
        with pytest.raises(ValueError, match="export --deliveries"):
            portable.inventory(original_store)
    monkeypatch.setattr(bpsk.replay, "theory", lambda d: math.nextafter(theory(d), math.inf))
    with (
        patch("nivri.workshop.execute", side_effect=AssertionError),
        patch("nivri.connections.infer", side_effect=AssertionError),
    ):
        assert lab_flow.verified(s, run, end) == original
        assert (
            portable.inspect(backup, receipt["deliveries"]["proof"])["deliveries"]
            == receipt["deliveries"]
        )
        another = tmp_path / "another"
        exported = portable.export_checked(stage / "personal.sqlite3", another)
        assert exported["deliveries"]["missions"] == receipt["deliveries"]["missions"]
        portable.inspect(another, exported["deliveries"]["proof"])


def test_later_correction_still_proves_the_same_original_comparison(lab, tmp_path, monkeypatch):
    _, _, db, _, _ = lab
    latest, _ = next_run(lab)
    assert latest["status"] == "delivered"
    file = tmp_path / "two.jsonl"
    report = portable.export_checked(db, file)["deliveries"]
    reference = bpsk.replay.samples

    def moved(spec):
        for d, i, b, x in reference(spec):
            yield d, i, b, math.nextafter(x, math.inf) if i == 3 else x

    monkeypatch.setattr(bpsk.replay, "samples", moved)
    probe = portable.inspect(file, report["proof"])
    assert probe["deliveries"] == report and report["states"] == {"delivered": 2}


def test_smallest_change_to_a_stored_value_still_breaks_original_file_hash(sealed):
    s, run, end, _, _, _ = sealed
    obs = numbers.read(s, run, end)
    spec = run["protocol"]
    bits = next(
        x["bits"]
        for x in s.get("mission_event", str(run["id"]))
        if x.get("action") == "measurement" and "bits" in x
    )
    rows, _ = bpsk.verify(spec, bits)
    for field in ("values", "theory"):
        seq = getattr(obs, field)
        smaller = (math.nextafter(seq[0], -math.inf), *seq[1:])
        with pytest.raises(ValueError, match="迁移数值"):
            replace(obs, **{field: smaller}).rebuild(spec, bits, rows)


@pytest.mark.parametrize("fault", ["cut", "different", "swapped", "origin", "format", "extra"])
def test_split_frames_have_a_fixed_order_and_owner(sealed, fault):
    s, run, end, *_ = sealed
    a, b, *_ = list(s.get(numbers.KIND, str(run["id"])))
    if fault == "extra":
        s.put(
            numbers.KIND,
            str(run["id"]),
            version=numbers.FORMAT,
            origin=a["origin"],
            numbers=a["numbers"],
            part=99,
        )
    else:
        import json

        row = json.loads(
            s.conn.execute("select payload from entries where id=?", (a["id"],)).fetchone()[0]
        )
        if fault == "cut":
            row["numbers"] = row["numbers"][:-4]
        if fault == "different":
            row["numbers"] = b["numbers"]
        if fault == "swapped":
            row["part"] = 1
        if fault == "origin":
            row["origin"] = "0" * 64
        if fault == "format":
            row["version"] = "future"
        s.conn.execute("update entries set payload=? where id=?", (json.dumps(row), a["id"]))
    with pytest.raises(ValueError):
        portable.inventory(s)


def test_native_change_is_not_hidden_by_a_perfect_snapshot(sealed, monkeypatch):
    s, run, _, *_ = sealed
    reference = bpsk.replay.samples

    def moved(spec):
        for d, i, b, x in reference(spec):
            yield d, i, b, x + math.copysign(0.001, x) if i == 0 else x

    monkeypatch.setattr(bpsk.replay, "samples", moved)
    with pytest.raises(ValueError):
        portable.inventory(s)
