"""A shipped restore function and its unguarded predecessor on disposable SQLite databases."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def command(home, *args):
    return subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", "nivri.py", "recovery-trial", *args],
        cwd=ROOT,
        env={**os.environ, "NIVRI_HOME": str(home)},
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )


def test_plan_then_replay_never_touches_personal_data_or_accepts_a_file(tmp_path):
    home = tmp_path / "unavailable"
    prep = command(home, "--seed", "73")
    assert prep.returncode == 0, prep.stderr
    plan = json.loads(prep.stdout)
    assert "runs" not in plan and plan["fixture"] == "synthetic"
    assert len(plan["fingerprint"]) == 64 and plan["source"] == "70d1920"
    assert command(home, "--seed", "74", "--expect", plan["fingerprint"]).returncode != 0
    assert command(home, "--seed", "73", "--expect", "0" * 64).returncode != 0
    assert command(home, "--file", str(home)).returncode != 0
    live = command(home, "--seed", "73", "--expect", plan["fingerprint"])
    assert live.returncode == 0, live.stderr
    result = json.loads(live.stdout)
    assert result["plan"] == plan and result["decision"] == "review"
    assert result["rule"] == ["response", "unchanged"]
    assert not result["adopted"] and result["regressions"] == []
    assert result["misses_before"] > 0 and result["misses_after"] == 0
    assert result["held_out_misses_before"] > 0 and not result["held_out_misses_after"]
    assert result["reproducible"] and not home.exists()


def test_run_alternates_order_and_checks_actual_retry_after_reopen():
    from nivri import recovery_trial as trial

    frozen = trial.prepare(315)
    report = trial.replay(315, frozen["fingerprint"])
    cases = frozen["cases"]
    assert (
        len(cases) >= 8
        and len({c["digest"] for c in cases if c["name"] != "occupied"}) == len(cases) - 1
    )
    assert len(report["runs"]) == 4 * len(cases)
    assert report["runs"][0]["implementation"] != report["runs"][2]["implementation"]
    for case in cases:
        key = case["name"]
        runs = [r for r in report["runs"] if r["case"] == key]
        assert len(runs) == 4
        assert {r["implementation"] for r in runs} == {"original", "current"}
        for result in runs:
            assert result["elapsed_ns"] > 0 and result["integrity"]
            if key == "checksum" and result["implementation"] == "original":
                assert result["response"] and not result["unchanged"] and not result["retry"]
            if result["implementation"] == "current":
                assert result["oracle"] and result["reopened"]
    assert trial.prepare(315) == frozen and trial.prepare(316) != frozen


def test_unseen_regression_suspends_instead_of_retraining_on_the_holdout():
    from nivri import recovery_trial as trial

    frozen = trial.prepare(5)
    out = trial.replay(5, frozen["fingerprint"])
    runs = out["runs"]
    # Perturb only the held-out retry observations. A decision cannot silently refit itself.
    for r in runs:
        if r["case"] == "trailing" and r["implementation"] == "current":
            r["retry"] = False
    changed = trial.score(frozen, runs)
    assert changed["decision"] == "stop" and "trailing" in changed["regressions"]
    assert changed["rule"] == out["rule"]
    with pytest.raises(ValueError):
        trial.score(frozen, runs[:-1])
    with pytest.raises(ValueError):
        trial.score(frozen, [runs[0], *runs[:-1]])


def test_tool_drift_is_blocked_before_the_first_trial(monkeypatch):
    from nivri import recovery_trial as trial

    key = trial.prepare(8)["fingerprint"]
    monkeypatch.setattr(trial, "source_digest", lambda: "0" * 64)
    monkeypatch.setattr(trial, "measure", lambda *args: pytest.fail("drifted plan ran"))
    with pytest.raises(ValueError):
        trial.replay(8, key)


def test_repeated_method_is_not_a_second_observation_when_the_index_is_replayed():
    from nivri import recovery_trial as trial

    plan = trial.prepare(4)
    runs = trial.replay(4, plan["fingerprint"])["runs"]
    runs[2] = dict(runs[1])
    with pytest.raises(ValueError):
        trial.score(plan, runs)


def test_a_failed_holdout_cannot_disappear_or_authorize_a_candidate(monkeypatch):
    from nivri import recovery_trial as trial

    run = trial.measure

    def fail(folder, index, name, method, *args):
        if name == "torn_record" and method == "original":
            raise OSError("do not export this message")
        return run(folder, index, name, method, *args)

    plan = trial.prepare(105)
    monkeypatch.setattr(trial, "measure", fail)
    result = trial.replay(105, plan["fingerprint"])
    assert result["decision"] == "stop" and result["failed_calls"] == 2
    assert result["timed_calls"] == len(plan["cases"]) * 4
    assert "do not export" not in json.dumps(result)
    assert result["distinct_pairs"] == len(plan["cases"]) * 2
    assert result["regressions"] == []
