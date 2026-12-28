"""Values, oracle relation and decisions must not leak into each other."""

import pytest
from test_model import answer, fixture
from test_revision import revise, run

from nivri.engine import LocalModel, Runtime, runs
from nivri.store import database, export_file, restore_file

PAIR = dict(stage="relation", old="B71", new="B63")
GIVEN = dict(stage="decision", relation="不同")


def context(tmp_path):
    db, d = fixture(tmp_path)
    engine = Runtime(LocalModel("unit", 8001), infer=answer)
    row = run(engine, db, d)
    return engine, db, row, dict(d, inquiry="judgment", revisit=row["id"], evidence=[])


def test_separate_inputs_bind_to_the_exact_preview_and_survive_export(tmp_path):
    rt, db, row, d = context(tmp_path)

    def preview(ex):
        return rt.action(db, "personal", dict(d, exercise=ex))

    a, b, c = [preview(x) for x in (PAIR, GIVEN, dict(PAIR, stage="both"))]
    assert a["messages"][0] == b["messages"][0] == c["messages"][0]
    av, bv, cv = (x["messages"][1]["content"] for x in (a, b, c))
    assert all(k in av and k not in bv and k in cv for k in ("B71", "B63"))
    assert "已核定关系" in bv and "已核定关系" not in av + cv
    for v in ("更正", "坚持", "暂缓"):
        assert v in bv and v in cv and v not in av
    for v in (row["text"], row["message"], "sample 45", "unrelated drafts"):
        assert v not in av + bv + cv
    for ex in (
        GIVEN,
        dict(PAIR, new="B71"),
        dict(PAIR, new=None),
        dict(PAIR, short=True),
        dict(PAIR, mismatch=True),
    ):
        with pytest.raises(ValueError, match="重新预览"):
            rt.action(db, "personal", dict(d, op="model_run", exercise=ex, permit=a["permit"]))
    assert "未核定" in preview(dict(PAIR, old=None, new=None))["messages"][1]["content"]
    decision = run(rt, db, dict(d, exercise=GIVEN))
    assert decision["exercise"] == GIVEN and decision["evidence"] == []
    assert decision["prior_receipt"] == row["receipt"] and decision["dependencies"] == row["evidence"]
    assert preview(PAIR)["messages"] == a["messages"]
    with database(db) as s:
        export_file(s, tmp_path / "archive")
    with database(tmp_path / "reopen.sqlite3") as s:
        restore_file(s, tmp_path / "archive")
        assert runs(s)[-1] == decision
        assert not list(s.get("review")) and not list(s.get("remember"))


def test_no_invalid_mix_or_implicit_feedback(tmp_path):
    rt, db, row, d = context(tmp_path)
    for invalid in (
        None,
        [],
        {},
        dict(stage="relation", old="8"),
        dict(PAIR, old=1),
        dict(PAIR, old=" "),
        dict(PAIR, new="a" * 121),
        dict(PAIR, relation="相同"),
        dict(PAIR, mismatch=1),
        dict(PAIR, mismatch=True, new=None),
        dict(PAIR, short="yes"),
        dict(PAIR, order=1),
        dict(PAIR, stage="both", short=True),
        dict(GIVEN, old="other"),
        dict(GIVEN, relation="更正"),
        dict(GIVEN, order=True),
        dict(GIVEN, order=3),
        dict(PAIR, old="token=ok?token=private"),
    ):
        with pytest.raises(ValueError):
            rt.action(db, "personal", dict(d, exercise=invalid))
    good = dict(d, exercise=GIVEN)
    current = run(rt, db, good)
    for wrong in (
        dict(revisit=current["id"]),
        dict(evidence=row["evidence"]),
        dict(inquiry="audit"),
        dict(probe="hidden"),
        dict(addition=0),
        dict(independent=False),
        dict(message="other"),
        dict(role=1),
    ):
        with pytest.raises(ValueError):
            rt.action(db, "personal", good | wrong)
    with pytest.raises(ValueError):
        Runtime(LocalModel("other", 8001)).action(db, "personal", good)
    with pytest.raises(ValueError):
        rt.action(db, "personal", {k: v for k, v in good.items() if k != "inquiry"})
    view = rt.action(db, "personal", good)
    revise(db, dict(d, evidence=row["evidence"]))
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(good, op="model_run", permit=view["permit"]))
    with database(db) as s:
        assert runs(s)[-1]["outdated"]


def test_changes_during_decision_invalidate_answer(tmp_path):
    rt, db, row, d = context(tmp_path)

    def changed(body, control):
        revise(db, dict(d, evidence=row["evidence"]))
        return answer(body, control)

    saved = run(Runtime(rt.config, infer=changed), db, dict(d, exercise=GIVEN))
    assert saved["status"] == "stale" and "text" not in saved
