"""Synthetic source revisions only. The claim must already cite the original evidence."""

import pytest
from test_handoff import confirm
from test_model import fixture
from test_project_knowledge import claim, stop
from test_revision import revise

from nivri import claim_impact
from nivri.service import execute
from nivri.store import database

LIMIT = "时延 | 2026-03 | 不超过 | 100 毫秒"
OTHER = "大小 | 2026-03 | 不超过 | 5 MB"
FACT = "时延 | 2026-03 | 90 毫秒 | 通过"


def linked(tmp_path, fact=FACT):
    db, d = fixture(tmp_path)
    with database(db) as s:
        note = execute(
            s,
            dict(
                op="note",
                key="demo",
                expected=d["expected"],
                role=1,
                kind="evidence",
                message=OTHER + "\n" + LIMIT,
            ),
        )["id"]
        d = dict(d, evidence=[note])
        old = execute(s, claim(d, fact=fact))["id"]
        execute(s, claim(d, key="size", fact="大小 | 2026-03 | 3 MB | 通过"))
        assert claim_impact.preview(s, 1, "demo") == []
    return db, d, old


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("时延 | 2026-03 | 不超过 | 80 毫秒", "revise"),
        ("时延 | 2026-03 | 小于 | 90 毫秒", "revise"),
        ("时延 | 2026-03 | 不超过 | 90 毫秒", "same_decision"),
        ("时延|2026-03|≤|0.1秒", "unchanged"),
        ("  时延 |2026-03 | 不超过 | 100毫秒", "unchanged"),
        ("时延 | 2026-03 | 不超过 | 80", "needs_review"),
        ("时延 | 2026-03 | 不超过 | 80 周期", "needs_review"),
        ("时延 | 2026-03 | 不超过 | 200 KB", "needs_review"),
        ("时延 | 2026-04 | 不超过 | 80 毫秒", "needs_review"),
        ("时延 | 2026-03 | 不超过 | 8² 毫秒", "needs_review"),
        ("时延 | 2026-03 | 不超过 | ⑧0 毫秒", "needs_review"),
        ("时延 | 2026-03 | 不超过 | ８０ 毫秒", "revise"),
        ("时延 | 2026-03 | 不超过 | 80 毫秒\n时延 | 2026-3 | 不超过 | 100 毫秒", "needs_review"),
        (LIMIT + "\n" + LIMIT, "needs_review"),
        ("请使用新的标准", "needs_review"),
    ],
)
def test_lineage_and_frozen_outcomes(tmp_path, line, expected):
    db, d, old = linked(tmp_path)
    new = revise(db, d, message=line + "\n" + OTHER)["id"]
    with database(db) as s:
        count = s.conn.total_changes
        rows = claim_impact.preview(s, 1, "demo")
        assert len(rows) == 2 and [r["state"] for r in rows] == [expected, "unchanged"]
        assert (
            rows[0]["claim"] == old
            and rows[0]["source"] == d["evidence"][0]
            and rows[0]["target"] == new
        )
        if expected == "revise":
            assert rows[0]["before"]["line"] == 2 and rows[0]["after"]["line"] == 1
            assert rows[0]["before"]["verdict"] == "通过" and rows[0]["after"]["verdict"] == "退回"
        assert claim_impact.preview(s, 2, "demo") == []
        assert claim_impact.preview(s, 1, "different") == []
        assert s.by_id("remember", old)["fact"] == FACT and s.conn.total_changes == count
        assert not execute(s, dict(op="recall", role=1, project="demo"))["usable"]


def test_follow_latest_only_and_never_revive_withdrawn_source(tmp_path):
    db, d, _ = linked(tmp_path)
    first = revise(db, d, message=LIMIT.replace("100", "80") + "\n" + OTHER)["id"]
    last = revise(db, dict(d, evidence=[first]), message=LIMIT + "\n" + OTHER)["id"]
    with database(db) as s:
        item = claim_impact.preview(s, 1, "demo")[0]
        assert item["state"] == "unchanged" and item["target"] == last
        confirm(s, stop(dict(d, evidence=[last])))
        assert all(r["state"] == "needs_review" for r in claim_impact.preview(s, 1, "demo"))


def test_bad_original_verdict_and_free_prose_are_never_auto_corrected(tmp_path):
    db, d, _ = linked(tmp_path, FACT.replace("通过", "退回"))
    with database(db) as s:
        execute(s, claim(d, key="unparsed", fact="时间应该合适"))
    revise(db, d, message=LIMIT.replace("100", "80") + "\n" + OTHER)
    with database(db) as s:
        assert [r["state"] for r in claim_impact.preview(s, 1, "demo")] == [
            "needs_review",
            "unchanged",
            "needs_review",
        ]


def test_project_impact_is_available_to_owner_as_a_read_only_command(tmp_path, monkeypatch):
    import json

    from nivri import cli, connect

    db, d, old = linked(tmp_path)
    revise(db, d, message=LIMIT.replace("100", "80") + "\n" + OTHER)
    request = dict(op="claim_impact", role=1, key="demo", expected=d["expected"])
    with database(db) as s:
        count = s.conn.total_changes
        result = execute(s, request)
        assert result["project_id"] == d["expected"]
        assert result["counts"] == {"revise": 1, "unchanged": 1, "same_decision": 0, "needs_review": 0}
        assert result["items"][0]["claim"] == old
        assert result["items"][0]["after"]["verdict"] == "退回"
        assert not execute(s, dict(request, role=2))["items"]
        for fields in ({"expected": d["expected"] + 1}, {"role": True}, {"other": "ignored"}):
            with pytest.raises(ValueError):
                execute(s, dict(request, **fields))
        with pytest.raises(ValueError):
            connect.agent(s, 1, request)
        assert count == s.conn.total_changes
    monkeypatch.setattr(cli, "home", lambda: tmp_path)
    path = tmp_path / "impact.json"
    path.write_text(json.dumps(request), encoding="utf8")
    assert cli.run(["run", str(path)]) == result


def test_strict_role_before_reading_claims(tmp_path):
    db, d, _ = linked(tmp_path)
    revise(db, d, message=LIMIT.replace("100", "80"))
    with database(db) as s:
        for role in (True, 1.0):
            with pytest.raises(ValueError):
                claim_impact.preview(s, role, "demo")


@pytest.mark.parametrize(
    ("fact", "condition", "replacement"),
    [
        (FACT.replace("2026", "0000"), LIMIT.replace("2026", "0000"), LIMIT.replace("2026", "0000")),
        (FACT.replace("90", "\n90"), LIMIT, LIMIT),
        (FACT.replace("时延", "通道①"), LIMIT.replace("时延", "通道①"), LIMIT.replace("时延", "通道1")),
        (FACT, LIMIT, LIMIT.replace("100", "10²")),
    ],
)
def test_noncanonical_subject_or_quantity_needs_review(fact, condition, replacement):
    claim_row = dict(id=2, project_version="v1", evidence_ids=[1], fact=fact)
    first = dict(id=1, version="v1", note_type="evidence", message=condition, superseded_by=3)
    next_row = dict(id=3, version="v1", note_type="evidence", message=replacement)
    with pytest.raises(ValueError):
        claim_impact._compare(claim_row, first, next_row, dict(version="v1"))


def test_claim_created_after_evidence_is_superseded_never_auto_recalculates(tmp_path):
    db, d, original = linked(tmp_path)
    revise(db, d, message=LIMIT.replace("100", "80") + "\n" + OTHER)
    with database(db) as s:
        row = s.by_id("remember", original)
        late = s.put(
            "remember", "late", **{k: v for k, v in row.items() if k not in ("id", "at", "key")}
        )
        result = claim_impact.preview(s, 1, "demo")
        assert next(r for r in result if r["claim"] == late["id"])["state"] == "needs_review"
