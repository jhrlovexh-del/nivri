"""Exercise the JSON command boundary with synthetic dates and a private temporary store."""

from datetime import UTC, datetime, timedelta

import pytest

from nivri import cli, store


def test_one_delivery_supports_both_cost_and_term_queries(tmp_path, monkeypatch):
    monkeypatch.setenv("NIVRI_HOME", str(tmp_path))
    start = datetime(2026, 1, 5, tzinfo=UTC)
    end = start + timedelta(days=110)
    now = start - timedelta(days=1)
    monkeypatch.setattr(store, "utc", lambda: now)
    assert cli.run(["init", "--names", "A", "B", "C", "D", "E"])["members"] == 5
    path = tmp_path / "command.json"

    def command(op, *, key="sim", **d):
        path.write_text(store.encode(dict(op=op, key=key, **d)), encoding="utf8")
        return cli.run(["run", str(path)])

    term = command(
        "term_plan",
        key="first",
        start=start.isoformat(),
        end=end.isoformat(),
        goals=[dict(project="sim", use="course", target="用于课程报告")],
    )
    now = start
    created = command("project", role=1, title="仿真", version="v1", goal="复算")
    proposal = command(
        "advance",
        role=1,
        expected=created["id"],
        version="v1",
        proof="原提案",
        value="核对",
        alternative="手算",
        displaced="选读",
        why_now="课内",
        cost="两次调用",
        minutes=30,
        stop="到期停止",
        salvage="验证集",
        test="复算",
    )
    command(
        "opportunity_plan",
        expected=proposal["id"],
        floor=90,
        method="协作",
        currency="CNY",
        choices=[dict(method="手算", feasible=True, minutes=18, cents=0, quality=92)],
    )
    previous = proposal
    for stage in (2, 3, 4, 5):
        previous = command(
            "advance",
            role=1,
            expected=previous["id"],
            stage=stage,
            proof="底稿",
            version="v1",
            selfcheck="回放",
            failure_case="漏项",
            assumption="同条件",
            unknowns="实际用量",
            artifact="报告 v1",
        )
    now += timedelta(minutes=23)
    command(
        "review",
        role=3,
        expected=previous["id"],
        version="v1",
        claim="复算通过",
        counterexample="空值",
        proof="复核记录",
        result="pass",
        assessment=dict(quality=95, severe=0),
    )
    signed = command(
        "advance", role=1, expected=previous["id"], version="v1", stage=6, proof="交付位置"
    )
    command(
        "route_review",
        role=5,
        expected=signed["id"],
        previous=0,
        course="used",
        course_basis="作业第2节",
        research="possible",
        research_basis="待盲测",
        engineering="unsuitable",
        engineering_basis="条件不符",
        competition="unsuitable",
        competition_basis="已经截止",
        displaced="选读",
        next_check="复核",
        term_work=dict(
            source="仿真",
            location="归档1",
            sha256=store.digest("合成正文"),
            minutes=3,
            log="工时1",
            prior=0,
            change="",
            adopted=dict(course="C1#2"),
        ),
    )
    now = end
    db = tmp_path / "personal.sqlite3"
    before = db.read_bytes()
    cost = command(
        "opportunity_review",
        expected=signed["id"],
        ledger=dict(
            delivery=signed["id"],
            source="清单1",
            member=[[1, 0, 600], [2, 300, 900]],
            human=[[0, 180]],
            wait=[],
            rework=[[900, 1380]],
            maintenance=[],
            payment=None,
        ),
    )
    result = command("term_review", key="first", expected=term["id"])
    assert result["items"][0]["delivery"] == cost["delivery"] == signed["id"]
    assert result["human_minutes"] * 60 == cost["costs"]["human_seconds"] == 180
    assert result["completion"] == [1, 1] and cost["first_qualified_seconds"] == 1380
    assert cost["costs"]["paid_cents"] is None and cost["net_savings"] is None
    assert not result["field_evidence"] and not cost["field_evidence"]
    with pytest.raises(ValueError):
        cli.run(["agent", "2", str(path)])
    assert db.read_bytes() == before
