"""A method only earns another comparison, never automatic adoption or duplicate credit."""

import json
from datetime import timedelta
from pathlib import Path

import pytest
from test_opportunities import report

from nivri.forecast import derive, feedback, propose
from nivri.opportunities import inspect
from nivri.relations import summarize
from nivri.service import execute, state
from nivri.store import database, utc
from scripts.review_forecast import read_history


def sample(i, ns=1):
    data = report()
    data.update(revision=f"{i:040x}", frozen=f"{i:064x}", implementation="a" * 64)
    for pair in data["pairs"]:
        pair["candidate"].update(execute_ns=ns, total_ns=ns)
    data["summary"] = summarize(data["pairs"])
    return data


def inputs(costs, now):
    return [dict(inspect(sample(i, ns)), at=now.isoformat()) for i, ns in enumerate(costs)]


def test_break_even_is_strict_and_uses_observed_setup_costs():
    now = utc()
    rows = inputs([1, 2], now)
    est = derive(rows, now)
    assert est["state"] == "shadow" and est["floor"] == 2
    assert est["minimum"] == est["maximum"] == 2

    def pick(
        size=2,
        label=rows[0]["label"],
        impl=rows[0]["implementation"],
        revision="d" * 40,
        frozen="e" * 64,
        when=now,
    ):
        return propose(est, label, impl, size, revision, frozen, when)

    assert pick() == "shadow" and pick(3) == "outside"
    assert pick(label="another") == "changed" and pick(impl="9" * 64) == "changed"
    assert (
        pick(revision=rows[0]["revision"]) == "repeated"
        and pick(frozen=rows[1]["frozen"]) == "repeated"
    )
    assert pick(when=now + timedelta(days=7)) == "expired"
    with pytest.raises(ValueError):
        pick(True)
    # Diagnostic evidence is retained even if an extra setup stage erases the whole saving.
    rows[0]["stages"]["candidate"][2] = 12
    assert derive(rows, now)["state"] == "expensive"


def test_replay_cannot_self_validate_and_does_not_forget_a_prior_loss():
    now = utc()
    assert feedback(inputs([1], now), now) is None
    assert "replay" not in feedback(inputs([1, 1], now), now)
    assert feedback(inputs([1, 1, 1], now), now)["replay"] == "supported"
    stop = feedback(inputs([1, 1, 4], now), now)
    assert stop["replay"] == "regressed" and stop["state"] == "mixed_results"
    recall = feedback(inputs([4, 1, 1], now), now)
    assert recall["replay"] == "missed" and recall["review"] and recall["state"] == "mixed_results"
    assert not feedback(inputs([4, 4, 1], now), now)["review"]
    assert feedback(inputs([4, 4, 4], now), now)["replay"] == "retained"
    rows = inputs([1, 1, 1], now)
    rows[-1]["failed"] = 1
    assert feedback(rows, now)["state"] == "quality" and feedback(rows, now)["replay"] == "regressed"
    assert feedback(rows, now + timedelta(days=7)) is None


def test_unbound_relabelled_or_clock_conflicted_results_are_held():
    now = utc()
    a, b, c = inputs([1, 1, 1], now)
    for changed, reason in [
        (dict(c, frozen=b["frozen"]), "shared"),
        (dict(c, revision=b["revision"]), "repeated"),
        (dict(c, label="other"), "mixed"),
        (dict(c, implementation=None), "unbound"),
        (dict(c, implementation="b" * 64), "cold"),
        (dict(c, at=(now + timedelta(seconds=3)).isoformat()), "clock"),
    ]:
        assert derive([a, b, changed], now)["state"] == reason
    assert feedback([a, b, dict(c, frozen=b["frozen"])], now).get("replay") is None
    assert derive([a, dict(b, implementation=None), c], now)["state"] == "cold"


def test_workbench_reports_only_on_active_record_and_never_changes_projects():
    with database() as s:
        for i, cost in enumerate([4, 1, 1]):
            execute(s, dict(op="keep_report", report=sample(i, cost)))
        before = s.conn.total_changes
        rows = state(s)["discovery"]["reports"]
        assert rows[0]["forecast"]["review"] and rows[0]["forecast"]["replay"] == "missed"
        assert all("forecast" not in r for r in rows[1:])
        assert s.conn.total_changes == before and not list(s.get("adoption"))
        s.now += timedelta(days=7)
        assert all("forecast" not in r for r in state(s)["discovery"]["reports"])


def test_reader_uses_explicit_sources_and_does_not_follow_paths_inside_a_report(tmp_path):
    f = tmp_path / "batch.json"
    data = sample(1)
    data["command"] = "ignored"
    f.write_text(json.dumps(data), encoding="utf8")
    assert "command" not in read_history("imports", [f])[0]
    for files in [[], [f] * 33, [tmp_path], [Path("missing.json")]]:
        with pytest.raises(ValueError):
            read_history("imports", files)
    with pytest.raises(ValueError):
        read_history("integration", [f])
