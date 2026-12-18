from collections import Counter

import pytest
from test_model import answer

from nivri.engine import LocalModel, Runtime
from nivri.store import database, encode
from scripts.audit_cases import BRANCHES, CASES, MODES, measure, order
from scripts.audit_pilot import after, before, verify


def test_balanced_cases_and_single_edits():
    for n, case in enumerate(CASES, 1):
        assert Counter(case.key(b)[0] for b in BRANCHES) == {"坚持": 2, "更正": 2, "暂缓": 2}
        assert Counter(order(n, b)[0] for b in BRANCHES) == dict.fromkeys(MODES, 3)
        assert all(
            value not in encode(case.plan())
            for value in (case.old, case.alternative, case.unrelated, *case.codes)
        )
        for branch in ("same", "change"):
            assert case.records(branch) == case.records(branch + "_flip")[::-1]
        reference = dict(case.records("change"))
        for variant in ("same", "gap1", "gap2"):
            other = dict(case.records(variant))
            assert sum(row[k] != other[code][k] for code, row in reference.items() for k in row) == 1
    case = CASES[0]
    copy = dict(
        text=case.supplement("change"), status="succeeded", cited=[33], unmatched=[], addition=33
    )
    assert measure(case, "change", copy)["both_rows"] and not measure(case, "change", copy)["label"]
    assert not measure(case, "change", dict(copy, unmatched=[999]))["cites"]
    assert not measure(case, "change", dict(copy, status="incomplete", judgment="更正"))["label"]


def test_same_history_for_both_modes_and_no_leaks(tmp_path):
    calls = []

    def infer(body, ctrl):
        calls.append(encode(body))
        return dict(answer(body, ctrl), text=f"暂缓\nresponse-{len(calls)}.")

    engine = Runtime(LocalModel("unit", 8001), infer=infer)
    before(tmp_path, engine, 1)
    assert len(calls) == 9 and all("指定核验方案" not in s for s in calls)
    assert all(code not in s for case in CASES for code in case.codes for s in calls)
    after(tmp_path, engine, 2)
    result = verify(tmp_path)
    assert result["calls"] == result["completed"] == len(calls) == 45
    assert sum(c["label"] for c in result["checks"]) == 12
    assert not any(c["cites"] for c in result["checks"])
    for j, b in enumerate(BRANCHES):
        for n, case in enumerate(CASES, 1):
            pos = 9 + j * 6 + (n - 1) * 2
            for mode, call in zip(order(n, b), calls[pos : pos + 2], strict=True):
                assert ("指定核验方案" in call) == (mode == "given")
                assert f"response-{(n - 1) * 3 + 2}." in call
                assert f"response-{n * 3}." not in call and f"response-{pos + 1}." not in call
                assert case.supplement(b).replace("\n", "\\\\n") in call
    with database(tmp_path / "gap2.sqlite3") as s:
        s.put("note", "1", role=4, note_type="evidence", message="leak", version="v1")
    with pytest.raises(ValueError, match="contamination"):
        verify(tmp_path)


def test_repeat_changes_only_the_cap_and_is_never_pooled(tmp_path):
    original = tmp_path / "initial"
    repeat = tmp_path / "long"
    original.mkdir()
    repeat.mkdir()
    seen = []

    def infer(body, c):
        seen.append(body)
        return dict(answer(body, c), text="暂缓")

    rt = Runtime(LocalModel("unit", 8001), infer=infer)
    before(original, rt, 11)
    after(original, rt, 12)
    initial = verify(original)
    after(repeat, Runtime(LocalModel("unit", 8001, tokens=512), infer=infer), 13, reference=original)
    assert verify(repeat, original)["calls"] == 18
    assert verify(original) == initial
    assert len(seen) == 63
    for first, second in zip(seen[9:27], seen[45:], strict=True):
        assert first["max_tokens"] == 256 and second == dict(first, max_tokens=512)
