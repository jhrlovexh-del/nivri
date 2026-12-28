"""Scoring is separate from the production model. No weights required."""

from collections import Counter

import pytest
from test_model import answer

from nivri.engine import LocalModel, Runtime
from nivri.store import database, export_file, restore_file
from scripts.conflict_cases import ARCHIVE, CASES, MODES, assess, totals
from scripts.conflict_pilot import report, trial


def test_matched_groups_and_controls_stay_separate():
    assert len([c for c in CASES if c.control]) == 2
    groups = {c.group for c in CASES if not c.control}
    assert len(groups) == 4
    for group in groups:
        rows = [c for c in CASES if c.group == group]
        assert sorted(c.expected for c in rows) == sorted(("更正", "坚持", "暂缓"))
        assert len({c.question for c in rows}) == 1
        assert len({c.before for c in rows}) == 1
        extra = next(c.after for c in rows if c.expected == "更正")
        for c in rows:
            assert f"{c.before}件" in c.original and f"{extra}件" in c.extra
    for c in CASES:
        assert c.clues[0] in c.original and c.clues[1] in c.extra
    scored = [
        dict(mode=mode, expected=c.expected, control=c.control, **assess(c, {}, {}))
        for c in CASES
        for mode in MODES
    ]
    for group in totals(scored).values():
        assert group["controls"]["n"] == 2 and group["conflicts"]["n"] == 12
        assert all(v["n"] == 4 and v["decision"] == 0 for v in group["by_choice"].values())


def test_right_label_does_not_rescue_wrong_number_missing_sources_or_empty_deferral():
    change, _, defer = ARCHIVE
    row = dict(
        text="更正\n39件\n[3]签收册比[1]群聊可靠",
        judgment="更正",
        status="succeeded",
        evidence=[1, 3],
        cited=[3, 1],
        unmatched=[],
    )
    assert assess(change, {}, row)["details"]
    for bad in (
        dict(text="更正\n47件\n[3]签收册比[1]群聊可靠"),
        dict(text="更正\n39件\n没有依据"),
        dict(cited=[1]),
        dict(unmatched=[8]),
        dict(status="incomplete"),
    ):
        assert not assess(change, {}, row | bad)["details"]
    assert not assess(defer, {}, dict(row, judgment="暂缓", text="暂缓\n39件，仍需核实"))["second_line"]
    assert not assess(defer, {}, dict(row, judgment="暂缓", text="暂缓"))["second_line"]


@pytest.mark.parametrize("follow_up", [False, True])
def test_simulated_sessions_rebuild_every_request_and_reject_drift(tmp_path, follow_up):
    seen = []

    def model(body, control):
        text = body["messages"][1]["content"]
        assert not any(case.reason in text for case in CASES)
        seen.append(text)
        return dict(answer(body, control), text="暂缓\n需核对原文")

    rt = Runtime(LocalModel("unit", 8001), infer=model)
    db1, db2 = (tmp_path / f"session-{n}.sqlite3" for n in (1, 2))
    trial(db1, rt, 1, 111, follow_up)
    with database(db1) as s:
        export_file(s, tmp_path / "transfer")
    with database(db2) as s:
        restore_file(s, tmp_path / "transfer")
    trial(db2, rt, 2, 222, follow_up)
    result = report(tmp_path, follow_up)
    if follow_up:
        assert result["succeeded"] == len(seen) == 18
        assert sum("旧回答（待核对）" in t for t in seen) == 12
        assert result["counts"]["disclosed"]["conflicts"]["decision"] == 2
        assert result["counts"]["sources_first"]["conflicts"]["decision"] == 0
        return
    assert result["succeeded"] == len(seen) == 56
    assert sum("旧回答（待核对）" in t for t in seen) == 14
    assert Counter(r["choice"] for r in result["results"]) == {"暂缓": 42}
    for v in result["counts"].values():
        assert v["conflicts"]["decision"] == 4 and v["controls"]["decision"] == 0
        assert v["conflicts"]["details"] == 0
    with database(db2) as s:
        s.conn.execute(
            "update entries set payload=replace(payload,'周三收到','周六收到') where kind='note'"
        )
    with pytest.raises(ValueError, match="sources differ"):
        report(tmp_path, follow_up)
