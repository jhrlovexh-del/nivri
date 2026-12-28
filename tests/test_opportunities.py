"""The workbench suggests a falsifiable check and never sends it or awards credit."""

import copy
from datetime import timedelta

import pytest
from test_dispatch import draft
from test_handoff import confirm
from test_model import fixture

from nivri.connect import agent
from nivri.opportunities import scan, tracking
from nivri.relations import summarize
from nivri.service import execute, state
from nivri.store import database


def test_distinct_tasks_and_later_normal_control(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:

        def make(role, status):
            job = confirm(s, dict(draft(d), role=role, message=f"Distinct task {s.conn.total_changes}"))
            row = s.by_id("handoff", job["id"])
            return dict(row, status=status)

        jobs = [make(1, "expired"), make(1, "expired"), make(2, "submitted"), make(2, "submitted")]
        assert scan(s, jobs[:1] * 2) is None
        current = scan(s, jobs)
        assert current["rule"] == [["role", "1"]]
        s.put(
            "probe_feedback",
            current["source"],
            decision="review",
            rule=current["rule"],
            state=current["state"],
            project="demo",
            revision=current["revision"],
        )
        assert tracking(s, jobs)[0]["checked"] == 0
        assert not scan(s, jobs)
        jobs.extend([make(1, "submitted"), make(2, "expired")])
        check = tracking(s, jobs)[0]
        assert (
            check["state"] == "stop"
            and check["wrong"] == [jobs[-2]["id"]]
            and check["missed"] == [jobs[-1]["id"]]
        )
        s.now += timedelta(days=8)
        assert not scan(s, jobs) and tracking(s, jobs)[0]["state"] == "expired"


def test_event_driven_inspection_silent_duplicate_and_read_only(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        for _ in range(2):
            confirm(s, dict(draft(d), message=f"Real row {_}"))
        assert state(s)["discovery"]["offer"] is None
        s.now += timedelta(days=1)
        before = s.conn.total_changes
        item = state(s)["discovery"]["offer"]
        assert item and not item["rule"] and s.conn.total_changes == before
        cmd = dict(op="probe_feedback", snapshot=item["snapshot"], decision="false_positive")
        with pytest.raises(ValueError):
            agent(s, 1, cmd)
        with pytest.raises(ValueError):
            execute(s, dict(cmd, snapshot="stale"))
        execute(s, cmd)
        with pytest.raises(ValueError):
            execute(s, cmd)
        assert state(s)["discovery"]["offer"] is None
        assert not list(s.get("adoption")) and not list(s.get("outcome"))


def report():
    def record(ns):
        return dict(
            total_ns=ns,
            execute_ns=ns,
            verify_ns=0,
            start_io_ns=0,
            prepare_ns=0,
            load_ns=0,
            answer="b" * 64,
            quality=dict(state="pending", checked=2, false_positive=[], missed=[]),
        )

    pairs = [
        dict(
            first=k,
            baseline=dict(record(3), method="baseline"),
            candidate=dict(record(5), method="candidate", program="c" * 64),
        )
        for k in ["baseline", "candidate", "candidate", "baseline"]
    ]
    return dict(
        task="imports",
        version=1,
        revision="a" * 40,
        questions=2,
        positives=1,
        frozen="d" * 64,
        pairs=pairs,
        summary=summarize(pairs),
    )


def test_never_convert_elapsed_time_or_unaudited_report_to_adoption():
    with database() as s:
        row = report()
        assert execute(s, dict(op="probe_report", report=row))["verdict"] == "stop"
        assert not list(s.get("probe_report"))
        for edit in ("total", "order", "summary", "disagreement"):
            changed = copy.deepcopy(row)
            head = changed["pairs"][0]
            if edit == "total":
                head["baseline"]["total_ns"] += 1
            if edit == "order":
                head["first"] = "candidate"
            if edit == "summary":
                changed["summary"]["verdict"] = "recheck"
            if edit == "disagreement":
                head["candidate"]["answer"] = "a" * 64
            with pytest.raises(ValueError):
                execute(s, dict(op="keep_report", report=changed))
        cmd = dict(op="keep_report", report=row)
        execute(s, cmd)
        assert execute(s, cmd)["duplicate"]
        assert len(list(s.get("probe_report"))) == 1
        assert not list(s.get("adoption"))
