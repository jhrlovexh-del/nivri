from collections import Counter

import pytest
from test_model import answer
from test_revision import run

from nivri.engine import LocalModel, Runtime
from nivri.judgment import prompt
from nivri.store import database
from scripts import judgment_pilot as pilot
from scripts.judgment_cases import PAIRS, measure, trials


def test_balanced_nonduplicate_and_blinded():
    items = list(trials())
    assert (
        len(items)
        == len({label for label, _, _ in items})
        == len({prompt(e) for _, e, _ in items})
        == 72
    )
    assert Counter(k.split("-")[0] for k, _, _ in items) == dict(
        relation=18, short=18, decision=9, word=9, both=18
    )
    expected = ["相同", "不同", "不同", "相同", "无法确定", "无法确定"] * 3
    assert [pair.relation for pair in PAIRS] == expected
    for i in range(0, 18, 6):
        a, b, c, d, u, v = PAIRS[i : i + 6]
        assert b.old == a.old == c.new and b.new == d.new == c.old
        assert b.old != b.new
        assert all(k.old is None or k.new is None or k.mismatch for k in (u, v))
    counts = Counter()
    for name, ex, target in items:
        text = prompt(ex)
        if ex["stage"] == "decision":
            counts[(ex["order"], target)] += 1
            assert not any(k in text for k in ("旧值", "新值", "M27", "云杉", "71", "63"))
            assert target == {"相同": "坚持", "不同": "更正", "无法确定": "暂缓"}[ex["relation"]]
            assert text.splitlines()[0].startswith(
                "决策规则：" + ["相同", "不同", "无法确定"][ex["order"]]
            )
        if ex["stage"] == "relation":
            assert "决策规则" not in text and "更正" not in text
        if ex["stage"] != "decision":
            assert "已核定关系" not in text
        if ex.get("short"):
            long = prompt({k: v for k, v in ex.items() if k != "short"})
            assert text.rsplit("\n", 1)[0] == long.rsplit("\n", 1)[0]
    assert len(counts) == 9 and set(counts.values()) == {2}


def test_no_inferred_success_from_fragments_or_unsupported_decision():
    def score(text, status="succeeded"):
        return measure(dict(text=text, status=status), dict(stage="both"), "不同｜更正")

    assert score("不同 | 更正\n旧值与新值不同")["exact"]
    assert not score("不同｜更正", "incomplete")["exact"]
    assert not score("不是不同｜更正")["exact"]
    assert score("相同｜坚持")["consistent"] and not score("相同｜坚持")["exact"]
    mixed = score("不同｜坚持")
    assert mixed["relation"] and not mixed["action"] and not mixed["consistent"]
    assert not score("不同｜更正")["extra_text"]
    assert not score("相同、不同、无法确定｜更正")["relation"]


def test_reason_first_only_changes_last_line():
    main = {k: (ex, target) for k, ex, target in trials()}
    extra = list(pilot.cases(True))
    assert Counter(ex["stage"] for _, ex, _ in extra) == {"decision": 9, "relation": 18}
    for key, ex, target in extra:
        old, expected = main[key]
        assert target == expected and ex == dict(old, reason_first=True)
        assert prompt(ex).splitlines()[:-1] == prompt(old).splitlines()[:-1]
        assert "先用一句话" in prompt(ex) and "首行" not in prompt(ex)
        for bad in (dict(ex, short=True), dict(ex, reason_first=1)):
            with pytest.raises(ValueError):
                prompt(bad)
    with pytest.raises(ValueError):
        prompt(dict(stage="both", old="2", new="1", reason_first=True))


@pytest.mark.parametrize("extra, count", [(False, 72), (True, 27)])
def test_rebuild_every_request_and_reject_drift(tmp_path, monkeypatch, extra, count):
    monkeypatch.setattr(pilot, "ask", lambda rt, db, d: run(rt, db, dict(d, op="model_preview")))
    rt = Runtime(LocalModel("unit", 8001, tokens=pilot.LIMIT), infer=answer)
    pilot.before(tmp_path, rt, 101)
    pilot.after(tmp_path, rt, 102, extra)
    stats = pilot.verify(tmp_path, extra)
    assert stats["calls"] == count + 1 and stats["completed"] == count
    assert not any(x.get("exact") for x in stats["checks"])
    assert all(("exact" in x) != extra for x in stats["checks"])
    with database(tmp_path / "checks.sqlite3") as s:
        s.put("session", "extra", app=1, server=2)
    with pytest.raises(ValueError, match="session drift"):
        pilot.verify(tmp_path, extra)
