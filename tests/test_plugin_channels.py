"""A routine is distinct from the private-chat and operating system draft routes."""

import json
from hashlib import sha256
from pathlib import Path

import pytest
from test_channels import run
from test_dispatch import draft
from test_handoff import confirm
from test_model import fixture
from test_profiles import binding, profile

from nivri.channels import draft_uri
from nivri.handoff import live
from nivri.store import database, export_file, restore_file
from scripts.grok_routine import endpoint, submit

URL = "https://example.grok.com/sample/not-a-real-endpoint"
BODY = "Review-6254 sample source + #1 & %"
TOKEN = "example-only"
COST = dict(no_extra_cost=True, public_source=True)


def make(db, d):
    with database(db) as s:
        p = confirm(s, profile())
        confirm(s, binding(s, p, "grok_hook", recipient=endpoint(URL)))
        data = dict(draft(d), role=p["role"], message=BODY)
        with pytest.raises(ValueError):
            confirm(s, data)
        return confirm(s, dict(data, wire_sha256=sha256(BODY.encode()).hexdigest()))["id"]


@pytest.mark.parametrize(
    "status,expected", [(200, "accepted"), (302, "rejected"), (429, "rejected"), (None, "unconfirmed")]
)
def test_routine_acceptance_is_not_a_completed_task(tmp_path, status, expected):
    db, d = fixture(tmp_path)
    j = make(db, d)
    seen = []

    def transport(url, token, packet):
        assert (url, token) == (URL, TOKEN)
        assert json.loads(packet) == dict(reference=BODY.split()[0], message=BODY)
        seen.append(True)
        if status is None:
            raise TimeoutError
        return status

    preview = submit(db, j, URL, transport=transport)
    assert not preview["attempted"] and preview["preview"] == BODY and URL not in str(preview)
    with database(db) as s:
        assert not list(s.get("channel_open"))
        with pytest.raises(ValueError):
            run(s, dict(op="channel_draft", job=j))
    for flags in [{}, {"no_extra_cost": True}, {"public_source": True}]:
        with pytest.raises(ValueError):
            submit(db, j, URL, TOKEN, confirm=preview["confirm"], transport=transport, **flags)
    with pytest.raises(ValueError):
        submit(db, j, URL + "/other", TOKEN, confirm=preview["confirm"], transport=transport, **COST)
    assert not seen
    params = dict(confirm=preview["confirm"], transport=transport, **COST)
    result = submit(db, j, URL, TOKEN, **params)
    assert result["transport"] == expected and result["completed"] is result["run_verified"] is False
    with pytest.raises(ValueError):
        submit(db, j, URL, TOKEN, **params)
    with database(db) as s:
        item = live(s, j)
        assert item["channel"]["opened"] and item["channel"]["transport"] == expected
        assert not list(s.get("handoff_reply"))
        export_file(s, tmp_path / "copy")
    dump = Path(tmp_path / "copy").read_text("utf8")
    assert TOKEN not in dump and URL not in dump
    other = tmp_path / "other.sqlite3"
    with database(other) as s:
        restore_file(s, tmp_path / "copy")
    with pytest.raises(ValueError):
        submit(other, j, URL, TOKEN, **params)
    assert len(seen) == 1


def test_crash_cannot_release_request(tmp_path):
    db, d = fixture(tmp_path)
    j = make(db, d)
    token = submit(db, j, URL)["confirm"]

    def crash(*_):
        raise RuntimeError

    with pytest.raises(RuntimeError):
        submit(db, j, URL, TOKEN, confirm=token, transport=crash, **COST)
    with database(db) as s:
        assert live(s, j)["channel"]["transport"] == "unconfirmed"
    with pytest.raises(ValueError):
        submit(db, j, URL, TOKEN, confirm=token, transport=crash, **COST)


def test_no_redirect_target_or_deep_link():
    for invalid in (
        "http://localhost/test",
        URL + "?key=x",
        URL + "#test",
        "https://grok.com.other.invalid/a",
        "https://grok.com@other.invalid/x",
        URL + "\n",
        URL + "/../x",
        "https://127.0.0.1/x",
    ):
        with pytest.raises(ValueError):
            endpoint(invalid)
    with pytest.raises(ValueError):
        draft_uri("grok_hook", endpoint(URL), "Test", "Body")


def test_simultaneous_confirmations_reserve_only_once(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    db, d = fixture(tmp_path)
    job = make(db, d)
    permit = submit(db, job, URL)["confirm"]
    ready = Barrier(2)
    sent = []

    def once():
        ready.wait(timeout=5)
        try:
            return submit(
                db,
                job,
                URL,
                TOKEN,
                confirm=permit,
                transport=lambda *args: sent.append(True) or 200,
                **COST,
            )["attempted"]
        except ValueError:
            return False

    with ThreadPoolExecutor(2) as pool:
        results = [pool.submit(once) for _ in range(2)]
    assert sorted(f.result() for f in results) == [False, True] and sent == [True]
