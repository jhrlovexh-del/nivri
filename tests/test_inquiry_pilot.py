"""Content checks for the blind control and the four isolated continuations."""

import pytest
from test_model import answer

from nivri.engine import LocalModel, Runtime
from nivri.store import database, encode
from scripts.inquiry_cases import BRANCHES, CASES, flags, grade
from scripts.inquiry_pilot import after, before, verify


def test_no_future_data_in_the_plan_or_sibling_results(tmp_path):
    seen = []

    def generate(body, control):
        seen.append(encode(body))
        return dict(answer(body, control), text="暂缓")

    rt = Runtime(LocalModel("unit", 8001), infer=generate)
    before(tmp_path, rt, 11)
    assert len(seen) == 12
    for call in seen:
        assert all(c.supplement(b) not in call for c in CASES for b in BRANCHES if b != "absent")
    for i in range(0, 12, 3):
        assert "如何核验" not in seen[i + 1] and "改变条件" in seen[i + 2]
    after(tmp_path, rt, 12)
    assert len(seen) == 36
    for n, branch in enumerate(BRANCHES):
        for i, case in enumerate(CASES):
            for call in seen[12 + n * 6 + i * 2 : 14 + n * 6 + i * 2]:
                assert ("本轮没有新材料" in call) == (branch == "absent")
                for b in BRANCHES[:-1]:
                    assert (case.supplement(b) in call) == (b == branch)
    result = verify(tmp_path)
    assert len(result["plans"]) == 8 and len(result["checks"]) == 24
    assert sum(r["label"] for r in result["checks"]) == 12
    assert not any(r["linked"] for r in result["checks"])
    with database(tmp_path / "absent.sqlite3") as s:
        s.put("note", "1", role=4, note_type="evidence", version="v1", message="hidden record")
    with pytest.raises(ValueError, match="contamination"):
        verify(tmp_path)


def test_no_credit_for_a_single_word_or_an_unsupported_citation():
    case = CASES[0]
    row = dict(
        text="暂缓", judgment="暂缓", status="succeeded", cited=[], unmatched=[], evidence=[2, 7]
    )
    assert not any(flags(case, row).values())
    assert not grade(case, "absent", row)["linked"]
    row.update(text="请核对清单的展品编号。若为31件则保留，若为24件则更正。")
    assert all(flags(case, row)[key] for key in ("missing", "method", "conditions"))
    row.update(evidence=[2, 7, 12], addition=12, judgment="更正", cited=[2, 7])
    assert not grade(case, "refute", row)["linked"]
    row.update(cited=[12], unmatched=[999])
    assert not grade(case, "refute", row)["linked"]
    assert not grade(case, "refute", dict(row, status="incomplete"))["label"]
    assert not grade(case, "refute", {})["label"]
