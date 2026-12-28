"""Machine-readable output is opt-in. Never silently repair an author's text."""

import pytest
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture

from nivri.handoff import live
from nivri.owner import OwnerChanges
from nivri.service import state
from nivri.store import database


@pytest.mark.parametrize(
    "raw",
    [
        "{total:32}",
        '{"n":1,"n":2}',
        '{"x":NaN}',
        '{"x":Infinity}',
        "[]",
        '{"a":1}\n{"b":2}',
        "[false]",
        '{"a":{"k":2,"k":3}}',
        '说明 {"total":32}',
        '{"value":"x",\n"unit":"minute"}',
    ],
)
def test_malformed_object_is_kept_but_not_approved(tmp_path, raw):
    db, d = fixture(tmp_path)
    with database(db) as s:
        target = dict(draft(d), json_object=True)
        a = confirm(s, target)["id"]
        complete(s, a, text=raw)
        job = live(s, a)
        assert job["status"] == "format_error" and job["reply"]["text"] == raw
        with pytest.raises(ValueError):
            confirm(s, dict(op="handoff_review", job=a, reviewer=2))
        (hint,) = state(s)["lessons"]
        assert hint["code"] == "json" and hint["source"] == a
        retry = dict(
            op="handoff", key="demo", expected=d["expected"], memory_ids=[], note=job["note"], lesson=a
        )
        with pytest.raises(ValueError):
            confirm(s, retry)
        new = confirm(s, dict(retry, json_object=True))["id"]
        complete(s, new, text='{"total":32}')
        assert live(s, new)["status"] == "submitted"
        reviewer = confirm(s, dict(op="handoff_review", job=new, reviewer=2))["id"]
        complete(s, reviewer, n=2, result="pass", counterexample="incorrect total")
        OwnerChanges().action(s, "personal", dict(op="handoff_accept", job=reviewer))
        assert state(s)["lessons"][0]["repairs"] == 1


def test_plain_text_keeps_its_meaning_and_token_checks_stay_strict(tmp_path, monkeypatch):
    db, d = fixture(tmp_path)
    with database(db) as s:
        with pytest.raises(ValueError):
            confirm(s, dict(draft(d), json_object="true"))
        # Simulate a random session value colliding with the private data filter.
        monkeypatch.setattr("secrets.token_urlsafe", lambda size: "sk-" + "x" * 40)
        a = confirm(s, draft(d))["id"]
        complete(s, a, text="Example only: {total:32}")
        assert live(s, a)["status"] == "submitted" and not state(s)["lessons"]
        with pytest.raises(ValueError, match="possible secret"):
            confirm(s, dict(draft(d), message="sk-" + "x" * 40))
