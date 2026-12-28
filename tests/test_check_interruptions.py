"""Separate interrupted fitting, a failed sealed draw and ordinary wrong answers."""

import json
import subprocess

import pytest
from test_check_application import TASK, setup
from test_document_trace import modify

from nivri import check_search as search
from nivri.store import database, digest, encode


def test_interrupted_fit_remembers_the_latest_cause_and_only_resumes_on_request(tmp_path, monkeypatch):
    path, act, run, other, _, exam, call, bodies = setup(tmp_path)
    original = search.isolate
    attempts = []

    def broken(packet):
        attempts.append(packet["op"])
        try:
            if len(attempts) == 1:
                raise subprocess.TimeoutExpired("private-arguments", 4)
            raise OSError("private-directory")
        except (subprocess.SubprocessError, OSError) as error:
            try:
                raise ValueError("private-adapter") from error
            except ValueError as exc:
                raise ValueError("private-context") from exc

    monkeypatch.setattr(search, "isolate", broken)
    run()
    second = run()
    check = exam()["check"]
    assert check["state"] == "interrupted" and check["reason"] == "timeout"
    assert check["phase"] == "fit" and check["phase_ms"] >= 0
    assert "stamp" not in check and "private" not in encode(check)
    assert not act("preview", other, **TASK)["methods"] and attempts == ["fit"]
    # Retrying a local interruption is a separate owner decision.
    for _ in range(2):
        current = call("build", run=second["id"])
        assert current["state"] == "interrupted" and current["reason"] == "worker"
        assert current == exam()["check"]
    assert attempts == ["fit"] * 3
    with database(path) as s:
        waits = list(s.get("check_wait"))
        assert [item["reason"] for item in waits] == ["timeout", "worker"]
        assert "private" not in encode(waits)
        assert not list(s.get("check_seed")) and not list(s.get("check_lock"))
    monkeypatch.setattr(search, "isolate", original)
    resumed = call("build", run=second["id"])
    assert resumed["state"] == "ready" and resumed["stamp"] and "reason" not in resumed
    assert len(bodies) == 24 and exam()["current"] == second


@pytest.mark.parametrize("why", ["timeout", "worker", "invalid_output"])
def test_failed_sealed_check_has_a_typed_reason_no_stamp_and_no_second_draw(tmp_path, monkeypatch, why):
    path, act, run, other, _, exam, call, bodies = setup(tmp_path)
    original = subprocess.run
    draws = []

    def isolated(argv, **options):
        if argv[-1] != str(search.WORKER) or json.loads(options["input"])["op"] != "run":
            return original(argv, **options)
        draws.append(options["timeout"])
        if why == "timeout":
            raise subprocess.TimeoutExpired("private-arguments", 4, stderr=b"private-log")
        if why == "worker":
            raise subprocess.CalledProcessError(1, "private-arguments", stderr=b"private-log")
        return subprocess.CompletedProcess(argv, 0, b"private-non-json")

    monkeypatch.setattr(subprocess, "run", isolated)
    run()
    second = run()
    snapshot = exam()
    check = snapshot["check"]
    assert snapshot["current"] == second and check["state"] == "failed"
    assert check["reason"] == why and "private" not in encode(check)
    assert check["phase"] == "verify" and check["phase_ms"] >= 0
    assert not {"stamp", "program", "passed", "total"}.intersection(check)
    with database(path) as s:
        (lock,) = s.get("check_lock")
        (ticket,) = s.get("check_seed")
        (end,) = s.get("check_result")
        assert end["data"]["ticket"] == ticket["seal"]
        assert end["data"]["reason"] == why and "private" not in encode(end)
    with pytest.raises(ValueError):
        call("build", run=second["id"])
    with pytest.raises(ValueError):
        act("lend", project=other["id"], stamp=lock["seal"])
    assert not act("preview", **TASK)["methods"]
    assert not act("preview", other, **TASK)["methods"]
    assert draws == [4] and len(bodies) == 24

    if why != "timeout":
        return

    # Old failure receipts remain readable but do not imply a particular cause.
    def rewrite(row, value=None):
        data = row["data"]
        if value is None:
            data.pop("reason")
            data.pop("phase_ms")
        else:
            data["reason"] = value
        row["seal"] = digest(["check_result", str(second["id"]), data])

    modify(path, end["id"], rewrite)
    legacy = exam()["check"]
    assert legacy["state"] == "failed" and "reason" not in legacy and "stamp" not in legacy
    modify(path, end["id"], lambda row: rewrite(row, "private-free-text"))
    corrupt = exam()["check"]
    assert corrupt["state"] == "blocked" and "private" not in encode(corrupt)
    assert draws == [4] and len(bodies) == 24
