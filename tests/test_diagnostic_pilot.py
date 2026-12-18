import pytest
from test_model import answer

from nivri.engine import LocalModel, Runtime
from nivri.store import database
from scripts.diagnostic_cases import BRANCHES, CASES, decision, measure
from scripts.diagnostic_pilot import LIMIT, after, before, verify


def test_independent_key_single_fault_and_row_swap():
    expected = [
        ("更正", "坚持", "状态", "来源", "更正", "状态"),
        ("更正", "坚持", "来源", "范围", "坚持", "来源"),
        ("更正", "坚持", "范围", "状态", "更正", "范围"),
    ]
    for case, labels in zip(CASES, expected, strict=True):
        for b, key in zip(BRANCHES, labels, strict=True):
            assert (case.defect(b) or decision(case, b, case.old)) == key
            if b in ("gap", "other", "same"):
                assert (
                    sum(a != c for a, c in zip(case.values("change"), case.values(b), strict=True)) == 1
                )
        for a, b in [(case.flip, "flip"), ("gap", "flip_gap")]:
            assert case.supplement(a).splitlines() == case.supplement(b).splitlines()[::-1]
        assert decision(case, "change", case.recent) == "坚持"
        assert decision(case, "same", case.recent) == "更正"


def test_no_substring_credit_and_no_automatic_diagnosis():
    c = CASES[0]

    def score(probe, value, status="succeeded", old=c.old):
        return measure(c, "gap", probe, dict(text=value, status=status), old)

    assert score("fields", "|".join(c.values("gap")))["exact"]
    bad = score("fields", "春季场｜原表｜已签发｜微光")
    assert bad["slots"] == [True, True, False, True] and not bad["exact"]
    assert not score("fields", c.supplement("gap"))["exact"]
    assert score("rule", "不合格｜状态")["exact"]
    assert not score("rule", "不合格｜范围")["exact"]
    assert not score("rule", "合格又不合格")["eligibility"]
    assert not score("rule", "不合格｜状态", "incomplete")["exact"]
    assert score("compare", "微光|暂缓") == dict(exact=False, original=False, choice=True)
    assert score("compare", "远帆|坚持") == dict(exact=False, original=True, choice=False)
    assert score("first", "远帆", old=None)["exact"] is None
    assert not score("history", "远帆或微光")["exact"]
    assert score("hidden", "未知。")["exact"]


def test_frozen_replay_and_drift(tmp_path, monkeypatch):
    # Synchronous wait still uses the same model_preview and model_run lifecycle.
    from test_revision import run

    from scripts import diagnostic_pilot

    monkeypatch.setattr(diagnostic_pilot, "ask", lambda e, p, d: run(e, p, dict(d, op="model_preview")))
    rt = Runtime(LocalModel("unit", 8001, tokens=LIMIT), infer=answer)
    before(tmp_path, rt, 11)
    after(tmp_path, rt, 12)
    result = verify(tmp_path)
    assert result["calls"] == result["completed"] == 105 and len(result["checks"]) == 81
    assert all(not r["exact"] for r in result["checks"])
    with database(tmp_path / "flip.sqlite3") as s:
        s.put("note", "1", message="unrelated")
    with pytest.raises(ValueError):
        verify(tmp_path)


def test_contextual_comparison_is_a_separate_run(tmp_path, monkeypatch):
    from test_revision import run

    from scripts import diagnostic_pilot

    monkeypatch.setattr(diagnostic_pilot, "ask", lambda e, p, d: run(e, p, dict(d, op="model_preview")))
    rt = Runtime(LocalModel("unit", 8001, tokens=LIMIT), infer=answer)
    before(tmp_path, rt, 11, True)
    after(tmp_path, rt, 12, True)
    result = verify(tmp_path, True)
    assert result["completed"] == 60
    assert sum(r["probe"] == "judge_history" for r in result["checks"]) == 9
    with pytest.raises(ValueError, match="brief drift"):
        verify(tmp_path)
    for c in CASES:
        assert c.scope in c.brief(contextual=True) and c.recent in c.brief(True, True)
        assert measure(c, "change", "judge", dict(text="更正", status="succeeded"), c.old)["exact"]
