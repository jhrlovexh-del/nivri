import pytest

from nivri import exams
from nivri.store import database
from nivri.team import setup


def test_distinct_practice_when_random_draws_repeat(monkeypatch):
    monkeypatch.setattr(exams, "randbelow", lambda size: 0)
    with database() as s:
        setup(s, ["A", "B", "C"])
        one = exams.issue(s, 3, dict(version="v1"))
        two = exams.issue(s, 3, dict(version="v2"))
        assert one["question"] != two["question"]


def test_boundary_pool_exhaustion_only_after_last_variant(monkeypatch):
    monkeypatch.setattr(exams, "randbelow", lambda size: 0)
    with database() as s:
        setup(s, ["A", "B", "C"])
        for i in range(87):
            exams.issue(s, 3, dict(version="fixed", holdout=i % 2 == 1))
        assert len({row["question"] for row in s.get("exam")}) == 87
        with pytest.raises(ValueError, match="变式"):
            exams.issue(s, 3, dict(version="fixed"))
        assert len(list(s.get("exam"))) == 87


def test_historical_duplicates_keep_custody_and_counts():
    with database() as s:
        setup(s, ["A"])
        first = exams.issue(s, 1, dict(version="a"))
        source = s.last("exam", first["key"])
        data = {k: v for k, v in source.items() if k not in ("id", "key", "at")}
        for i in range(2, 11):
            s.put("exam", str(i), **data)
        statements = []
        s.conn.set_trace_callback(statements.append)
        try:
            view = exams.ledger(s)
        finally:
            s.conn.set_trace_callback(None)
        (row,) = view["exam_counts"]
        assert row["issued"] == row["pending"] == 10
        assert row["repeated"] == 9
        assert len([sql for sql in statements if "'grade'" in sql or "'exam_failure'" in sql]) == 2
        assert all("expected" not in item for item in view["exams"])


def test_dashboard_reads_grade_history_once():
    from nivri.service import state

    with database() as s:
        setup(s, list("ABCDEF"))
        for i in range(10):
            s.put("exam", str(i), role=3, suite=3, question="fixture " + str(i), version="a")
        trace = []
        s.conn.set_trace_callback(trace.append)
        try:
            view = state(s)
        finally:
            s.conn.set_trace_callback(None)
        assert len(view["exams"]) == 10
        for kind in ("grade", "exam_failure", "exam_open"):
            assert sum(f"kind='{kind}'" in sql for sql in trace) == 1


@pytest.mark.parametrize("lens", range(1, 7))
def test_parameter_space_covers_exact_template_domain(lens):
    prompts = set()
    for index in range(exams.VARIANTS):
        question, expected = exams.make(lens, index)
        assert len(expected) == 2
        prompts.add(question)
    assert len(prompts) == (87 if lens == 3 else 1360)
