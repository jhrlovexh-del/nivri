"""X4. Diagnose an operation or a possible handoff gap without altering a participant."""

import pytest
from test_document_trace import modify
from test_failure_review import failed
from test_handoff import complete, confirm
from test_model import fixture
from test_pairs import review

from nivri.connect import agent
from nivri.service import execute
from nivri.store import database, encode


def request(s, project, record):
    return dict(op="team_gap", key=project, expected=s.last("project", project)["id"], record=record)


def test_offline_is_not_evidence_of_a_skill_gap_and_cannot_trigger_work(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        project = s.last("project", "demo")
        run = s.put(
            "mission",
            "demo",
            project_id=project["id"],
            flow="test",
            delivery="document",
            goal="测试",
            roster=[],
        )
        s.put("mission_end", str(run["id"]), status="blocked", reason="lab_offline")
        before = s.conn.total_changes
        result = execute(s, request(s, "demo", run["id"]))
        assert result["cause"] == "environment" and result["next_check"] == "connection"
        assert not result["launch"] and not result["field_evidence"] and result["decision"] == "pending"
        assert result["shortlist"] == [] and s.conn.total_changes == before
        assert "role" not in result and "member" not in result


def _quote(factor="baseline", **changes):
    return dict(
        dict(factor=factor, quality=90, minutes=20, setup_minutes=0, cents=50, severe=0), **changes
    )


def _estimate(s, req, *options):
    now = execute(s, req)
    estimates = dict(basis=now["basis"], rows=[_quote(), *options])
    return execute(s, dict(req, estimates=estimates))


def case(s, name, complete_answer, *, role=1, text=None):
    project = s.last("project", "demo")
    note = execute(
        s,
        dict(
            op="note",
            role=role,
            key="demo",
            expected=project["id"],
            kind="request",
            message=name + "区测绘。必须包含：地貌、湿度",
        ),
    )
    job = confirm(
        s, dict(op="handoff", key="demo", expected=project["id"], note=note["id"], memory_ids=[])
    )["id"]
    complete(
        s, job, n=role, text=text or "地貌为丘陵。" + ("湿度为百分之四十。" if complete_answer else "")
    )
    return job, list(s.get("requirement_check"))[-1]


def test_author_cannot_serve_as_the_only_independent_reviewer(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        job, source = case(s, "甲", False, role=2)
        for seat in (1, 2):
            with pytest.raises(ValueError):
                confirm(s, dict(op="handoff_review", job=job, reviewer=seat))
        result = _estimate(s, request(s, "demo", source["id"]), _quote("member", minutes=1))
        assert result["blockers"] == ["conflict"] and not result["shortlist"]


@pytest.mark.parametrize(
    "absence", ["湿度未采集，无法提供", "湿度没有数据", "湿度：暂无观测数据", "湿度 data not available"]
)
def test_accepted_absent_data_is_not_a_repaired_handoff(tmp_path, absence):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        _, source = case(s, "甲", False)
        job, _ = case(s, "乙", True, text=f"地貌为丘陵。{absence}。")
        review(s, job)
        result = _estimate(s, request(s, "demo", source["id"]), _quote("member", minutes=1))
        assert result["cause"] == "material" and not result["resolved"]
        assert result["next_check"] == "originals" and not result["shortlist"]


def test_two_acceptances_for_one_review_break_the_receipt_chain(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        _, source = case(s, "甲", False)
        job, _ = case(s, "乙", True)
        check = review(s, job)
        signed = s.last("handoff_accept", str(check))
        s.put("handoff_accept", str(check), receipt=signed["receipt"], parent=job)
        result = execute(s, request(s, "demo", source["id"]))
        assert result["cause"] == "unknown" and not result["resolved"]


def test_missing_then_visible_handoff_with_independent_acceptance_keeps_other_choices_off(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        _, source = case(s, "甲", False)
        req = request(s, "demo", source["id"])
        first = execute(s, req)
        assert first["cause"] == "handoff" and not first["resolved"]
        job, trial = case(s, "乙", True)
        assert trial["intervention"] == source["id"] and not trial["missing"]
        assert not execute(s, req)["resolved"]
        review(s, job)
        changes = s.conn.total_changes
        result = _estimate(
            s, req, _quote("handoff", minutes=10, setup_minutes=2), _quote("member", minutes=1)
        )
        assert result["resolved"] and result["next_check"] == "verify_handoff"
        assert result["shortlist"] == ["handoff"] and result["decision"] == "pending"
        assert result["alternatives"][1]["net_minutes"] == 8
        assert "湿度" not in encode(result) and "丘陵" not in encode(result)
        assert s.conn.total_changes == changes
        with pytest.raises(ValueError):
            execute(s, dict(req, estimates=dict(basis=first["basis"], rows=[_quote()])))
        with pytest.raises(ValueError):
            agent(s, 1, req)


def test_verified_scope_failure_is_tied_to_originals_and_only_estimates_are_compared(tmp_path):
    _, _, run = failed(tmp_path)
    path = tmp_path / "personal.sqlite3"
    with database(path) as s:
        req = request(s, "team", run["id"])
        report = _estimate(
            s,
            req,
            _quote("handoff", minutes=10),
            _quote("responsibility", minutes=12),
            _quote("skill", minutes=6, setup_minutes=16),
            _quote("model", quality=89, minutes=1),
            _quote("member", severe=1, minutes=1),
            _quote("tool", minutes=14, cents=1),
        )
        assert report["cause"] == "execution" and report["replayed"]
        assert report["shortlist"] == ["handoff", "tool"] and report["estimates_only"]
        assert report["decision"] == "pending" and not report["launch"]
        receipt = run["diagnosis"]["receipts"][-1]
    modify(path, receipt, lambda r: r.update(text="changed"))
    with database(path) as s:
        changed = _estimate(s, req, _quote("member", minutes=1))
        assert changed["cause"] == "unknown" and changed["shortlist"] == []


@pytest.mark.parametrize(
    "code,bucket",
    [
        ("unauthorized", "permission"),
        ("budget", "budget"),
        ("uncertain", "material"),
        ("unresolved", "unknown"),
        ("wrong_model", "environment"),
        ("stale", "input"),
    ],
)
def test_operational_fault_blocks_promising_personnel_estimates(tmp_path, code, bucket):
    path, _ = fixture(tmp_path)
    with database(path) as s:
        p = s.last("project", "demo")
        job = s.put("mission", "demo", project_id=p["id"])
        s.put("mission_end", str(job["id"]), reason=code, status="blocked")
        req = request(s, "demo", job["id"])
        report = _estimate(s, req, _quote("member", minutes=1), _quote("model", minutes=0))
        assert report["cause"] == bucket and not report["shortlist"]
        assert not report["replayed"] and "role" not in report


def test_gaps_missing_measurements_and_multifactor_claims_do_not_authorize_a_change(tmp_path):
    path, _ = fixture(tmp_path)
    with database(path) as s:
        _, source = case(s, "甲", False)
        req = request(s, "demo", source["id"])
        report = _estimate(
            s, req, _quote("handoff", minutes=1, cents=None), _quote("skill", quality=None)
        )
        assert not report["shortlist"] and report["decision"] == "pending"
        for changes in (
            [dict(_quote("member"), model="also")],
            [_quote("skill"), _quote("skill")],
            [_quote("tool", minutes=True)],
            [_quote("skill", quality=101)],
            [_quote("hire")],
        ):
            with pytest.raises(ValueError):
                _estimate(s, req, *changes)
        for bad in (dict(req, record=True), dict(req, expected=1), dict(req, launch=True)):
            with pytest.raises(ValueError):
                execute(s, bad)


def test_rewritten_focus_or_unverified_response_cannot_prove_handoff_repair(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        _, source = case(s, "甲", False)
        job, _ = case(s, "乙", True)
        review(s, job)
        req = request(s, "demo", source["id"])
    modify(db, job, lambda r: r.update(focus_items=["地貌"]))
    with database(db) as s:
        changed = execute(s, req)
        assert changed["cause"] == "unknown" and not changed["resolved"]


def test_similar_field_names_do_not_make_unrelated_work_a_handoff_repair(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        _, source = case(s, "甲", False)
        job, trial = case(s, "另一个项目的质量评估与补充", True)
        assert trial["intervention"] == source["id"]
        review(s, job)
        result = execute(s, request(s, "demo", source["id"]))
        assert not result["resolved"]


def test_same_failure_is_grouped_by_task_and_member_version_not_retry_count(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        p = s.last("project", "demo")
        ids = []
        for goal, revision, code in [
            ("核对表甲", 1, "lab_offline"),
            ("核对表甲。", 1, "lab_offline"),
            ("核对表乙", 1, "timeout"),
            ("核对表丙", 2, "timeout"),
            ("核对表丁", 1, "uncertain"),
        ]:
            r = s.put(
                "mission",
                "demo",
                project_id=p["id"],
                goal=goal,
                delivery="document",
                flow="test",
                roster=[dict(revision=revision)],
            )
            ids.append(r["id"])
            s.put("mission_end", str(r["id"]), status="blocked", reason=code)
        result = execute(s, request(s, "demo", ids[0]))
        assert result["related"] == ids[:3] and result["distinct_tasks"] == 2
        assert result["decision"] == "pending" and not result["shortlist"]
