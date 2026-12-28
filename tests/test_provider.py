"""Bounded local transport, receipt failures and pilot scoring."""

import json
from datetime import UTC, datetime, timedelta

import pytest

from nivri.engine import Runtime, runs
from nivri.provider import LocalModel, ProviderError, parse
from nivri.store import database
from nivri.team import setup
from scripts.local_pilot import answers, replay, score_pair


def envelope(**changes):
    reply = {
        "model": "one",
        "choices": [{"message": {"role": "assistant", "content": "answer"}, "finish_reason": "stop"}],
    }
    reply.update(changes)
    return json.dumps(reply).encode()


def test_model_responses_are_data():
    assert parse(envelope(), "one") == dict(text="answer", finish="stop")
    assert parse(envelope(), "one", receipt=True)["reported_model"] == "one"
    missing = json.loads(envelope())
    del missing["model"]
    assert "reported_model" not in parse(json.dumps(missing).encode(), "one", receipt=True)
    for body in (
        envelope(model="different"),
        envelope(choices=[]),
        b"junk",
        envelope(usage={"prompt_tokens": -1}),
        envelope(
            choices=[
                {
                    "message": {"role": "assistant", "content": "bad", "tool_calls": [{}]},
                    "finish_reason": "tool_calls",
                }
            ]
        ),
        envelope(
            choices=[
                {
                    "message": {"role": "assistant", "content": "bearer " + "x" * 24},
                    "finish_reason": "stop",
                }
            ]
        ),
    ):
        with pytest.raises(ProviderError):
            parse(body, "one")


def test_settings_are_explicit(monkeypatch):
    for key in ("NIVRI_MODEL_PORT", "NIVRI_MODEL", "NIVRI_TIMEOUT", "NIVRI_MAX_TOKENS"):
        monkeypatch.delenv(key, raising=False)
    assert LocalModel.configured() is None
    monkeypatch.setenv("NIVRI_MODEL", "fixture")
    monkeypatch.setenv("NIVRI_MODEL_PORT", "http://example.org")
    with pytest.raises(ValueError):
        LocalModel.configured()
    monkeypatch.setenv("NIVRI_MODEL_PORT", "9911")
    assert LocalModel.configured().info()["port"] == 9911


def test_interruption_is_visible_and_not_retried(tmp_path):
    db = tmp_path / "old.sqlite3"
    with database(db) as s:
        setup(s, ["A"])
        s.put("run", "old", project="p", deadline=(datetime.now(UTC) - timedelta(days=1)).isoformat())
        count = s.conn.total_changes
        assert runs(s)[0]["status"] == "interrupted" and s.conn.total_changes == count
    with pytest.raises(ValueError):
        Runtime(None).action(db, "personal", dict(op="model_cancel", run=3))


def test_pilot_accepts_only_complete_synthetic_suites(tmp_path):
    assert answers("10， 不能") == ["10", "不能"]
    assert answers("10,20,不能") is None
    db = tmp_path / "pilot.sqlite3"
    with database(db) as s:
        for role in range(1, 7):
            job = s.put("run", str(role), role=role, project="field", message="task", evidence=[])
            s.put("pilot", str(job["id"]), role=role, expected=["a", "b"])
    assert replay(db) == [("task", ["a", "b"])] * 6
    with database(db) as s:
        job = s.put("run", "other", role=1, project="other", message="out of scope", evidence=[])
        s.put("pilot", str(job["id"]), role=1, expected=["x", "y"])
    with pytest.raises(ValueError):
        replay(db)


def test_no_credit_for_partial_formats_and_report_trivial_baseline():
    partial = score_pair("99,不能", ["3", "不能"])
    assert partial["hits"] == partial["negative_hits"] == partial["fixed_negative"] == 1
    assert not partial["whole"]
    assert not score_pair("3,不能,解释", ["3", "不能"])["hits"]
    assert score_pair("3，4", ["3", "4"])["whole"]
