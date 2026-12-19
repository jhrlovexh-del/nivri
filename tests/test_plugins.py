"""Opt-in tool calls must not initialize, mutate or read the personal workspace."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from nivri.plugin_stdio import Session
from nivri.plugins import call, catalog


def test_review_by_head_and_repository():
    def item(n, h="a", state="open", repo="example/demo"):
        return dict(number=n, head=dict(sha=h * 40), base=dict(repo=dict(full_name=repo)), state=state)

    old = [item(1), item(2), item(4), item(5, state="closed")]
    new = [item(2, "b"), item(1), item(3), item(5)]
    payload = dict(repo="example/demo", previous=old, current=new)
    out = call("github_review", payload)
    assert out["unchanged"] == [1] and out["absent_from_input"] == [4]
    assert [x["request"] for x in out["review"]] == [2, 3, 5]
    for bad in [[item(1), item(1)], [item(1, repo="other/demo")], [item(1, "z")]]:
        with pytest.raises(ValueError):
            call("github_review", dict(payload, current=bad))
    mr = dict(iid=4, project_id=99, sha="d" * 40, state="opened")
    out = call("gitlab_review", dict(repo="99", previous=[mr], current=[dict(mr, state="merged")]))
    assert out["inactive"] == [4] and not out["review"]


def test_keep_each_reference_and_distinguish_title_from_identity():
    a = dict(id="src1", DOI="10.1234/Case", title="Source")
    b = dict(a, id="src2", DOI="https://doi.org/10.1234/case", title="Other")
    c = dict(a, id="src3", DOI="10.1234/Other")
    items = [a, b, c, dict(id="src4", title="Source")]
    before = json.dumps(items)
    report = call("zotero_references", dict(items=items))
    assert report["review"] == [dict(sources=["src1", "src2"], title_conflict=True)]
    assert report["without_doi"] == ["src4"] and json.dumps(items) == before


def test_incomplete_drive_pages_never_advance_a_checkpoint():
    one = dict(requested="begin", nextPageToken="page", changes=[])
    two = dict(
        requested="page", changes=[dict(fileId="research", removed=True)], newStartPageToken="end"
    )
    for bad in [[one], [two], [one, one, two], [one, dict(two, nextPageToken="end")], []]:
        with pytest.raises(ValueError):
            call("drive_changes", dict(pages=bad, start="begin"))
    assert call("drive_changes", dict(pages=[one, two], start="begin")) == dict(
        events=[dict(file="research", review="access")], resume="end"
    )


def test_calendar_handles_offsets_abutting_times_and_cancelled_events():
    def when(h, offset=""):
        return dict(timeZone="UTC", dateTime="2026-01-02T" + str(h) + ":00:00" + offset)

    first = dict(id="one", iCalUID="A", start=when(12, "+02:00"), end=when(14, "+02:00"))
    copy = dict(
        id="second", iCalUId="A", start=when(10), end=when(12), isCancelled=False, showAs="busy"
    )
    events = [
        copy,
        dict(copy, id="free", showAs="free"),
        dict(copy, id="cancelled", isCancelled=True),
        dict(copy, id="later", start=when(12), end=when(13)),
    ]
    out = call("calendar_conflicts", dict(google=[first], outlook=events))
    assert out["busy"] == 3 and len(out["same_occurrence"]) == 1 and not out["overlaps"]
    with pytest.raises(ValueError):
        call("calendar_conflicts", dict(google=[dict(first, start=when(12))], outlook=[]))


def test_stdio_handshake_rejection_and_no_project_access(tmp_path):
    root = Path(__file__).resolve().parents[1]

    def request(i, method, **params):
        return dict(jsonrpc="2.0", id=i, method=method, params=params)

    lines = [
        request(1, "tools/list"),
        request(2, "initialize", protocolVersion="2025-11-25"),
        dict(jsonrpc="2.0", method="notifications/initialized"),
        request(3, "tools/list"),
        request(4, "tools/call", name="zotero_references", arguments=dict(items=[])),
        request(5, "tools/call", name="channel_open", arguments={}),
        request(6, "tools/call", name="drive_changes", arguments=dict(secret="hidden-value")),
        request(7, "tools/call", name="grok_hook", arguments={}),
        request(8, "ping"),
    ]
    env = dict(os.environ, NIVRI_HOME=str(tmp_path / "private"))
    executed = subprocess.run(
        [sys.executable, "-I", "-B", str(root / "nivri.py"), "plugin", "serve"],
        input="\n".join(map(json.dumps, lines)).encode() + b"\n",
        capture_output=True,
        cwd=tmp_path,
        check=True,
        timeout=20,
        env=env,
    )
    data = [json.loads(s) for s in executed.stdout.splitlines()]
    assert not (tmp_path / "private").exists() and len(data) == 8
    assert "error" in data[0] and data[2]["result"]["tools"] == catalog()
    assert data[3]["result"]["structuredContent"]["records"] == 0
    assert "error" in data[4] and data[5]["result"]["isError"] and "error" in data[6]
    assert b"hidden-value" not in executed.stdout + executed.stderr
    assert data[-1]["result"] == {}
    assert Session().handle(b'{"id":1,"id":2}')["error"]["code"] == -32700


def test_offset_contradiction_and_empty_project_are_not_validated():
    value = dict(timeZone="UTC", dateTime="2026-01-02T12:00:00+02:00")
    end = dict(timeZone="UTC", dateTime="2026-01-02T14:00:00+02:00")
    event = dict(id="one", start=value, end=end, isCancelled=False, showAs="busy")
    with pytest.raises(ValueError):
        call("calendar_conflicts", dict(google=[], outlook=[event]))
    with pytest.raises(ValueError):
        call("github_review", dict(repo="", previous=[], current=[]))


def test_freeze_plan_before_a_separate_audit():
    source = dict(
        observed=[dict(hours=i) for i in (2, 3, 1)], records=[dict(minutes=i) for i in (60, 180, 120)]
    )
    plan = call("evidence_discover", source)["plan"]
    with pytest.raises(ValueError):
        call("evidence_discover", dict(**source, expected=[2, 1, 0]))
    with pytest.raises(ValueError):
        call("evidence_review", dict(plan=plan, **source))
    other = dict(
        plan=plan,
        observed=[dict(hours=4), dict(hours=5)],
        records=[dict(minutes=300), dict(minutes=241)],
    )
    item = call("evidence_review", other)
    assert item["proof"]["links"] == [None, 0]
    assert "assessment" not in item
    with pytest.raises(ValueError):
        call("evidence_review", dict(**other, op="evaluate"))


def test_doi_prefix_is_a_review_clue_not_permission_to_merge():
    records = [
        dict(id=str(i), DOI=label, title="same")
        for i, label in enumerate(
            ("doi:10.4567/a", "https://doi.org/10.4567/a", "10.4567/a", "10.4567/b")
        )
    ]
    raw = json.dumps(records)
    assert call("zotero_references", dict(items=records))["review"] == [
        dict(sources=["0", "1", "2"], title_conflict=False)
    ]
    assert json.dumps(records) == raw
    for bad in ("doi:doi:10.4567/a", "doi:10.4567/a#section", "https://other.invalid/10.4567/a"):
        with pytest.raises(ValueError):
            call("zotero_references", dict(items=[dict(records[0], DOI=bad)]))
