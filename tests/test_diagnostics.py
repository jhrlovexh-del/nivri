"""Probes share lineage without feeding answers into one another."""

import pytest
from test_audit import RULES
from test_inquiry import add, start
from test_model import answer
from test_revision import revise, run

from nivri.engine import LocalModel, Runtime, runs
from nivri.store import database, export_file, restore_file


def context(tmp_path):
    rt, db, first, pre, d = start(tmp_path)
    new = add(db, d, "P4 North stamp blank")
    d.update(inquiry="audit", addition=new, evidence=d["evidence"] + [new], protocol=RULES)
    guided = run(
        Runtime(rt.config, infer=lambda x, c: dict(answer(x, c), text="do not show the audit reply")),
        db,
        d,
    )
    req = {k: d[k] for k in ("op", "key", "role", "expected", "message")}
    req.update(inquiry="diagnose", revisit=guided["id"], evidence=[])
    return rt, db, first, pre, guided, req


def test_only_the_intended_inputs_cross_the_boundary(tmp_path):
    rt, db, first, pre, audit, req = context(tmp_path)

    def message(probe, **kwargs):
        return rt.action(db, "personal", dict(req, probe=probe, **kwargs))["messages"][1]["content"]

    extract = message("fields", evidence=[audit["addition"]], detail="copy P4 status")
    rule = message("rule", detail="P4 canonical fields")
    assert "North stamp" in extract and "copy P4" in extract and RULES["steps"] not in extract
    assert "canonical" in rule and RULES["steps"] in rule and "North stamp" not in rule
    assert RULES["correct"] not in rule
    for part in (rule, extract):
        assert first["text"] not in part and pre["text"] not in part
    for mode in ("hidden", "first", "history", "direct", "compare"):
        kwargs = dict(detail="resolved value") if mode in ("direct", "compare") else {}
        part = message(mode, **kwargs)
        assert ("resolved value" in part) == bool(kwargs)
        assert (first["text"] in part) == (mode != "hidden")
        assert (pre["text"] in part) == (mode in ("history", "compare"))
        assert RULES["steps"] not in part and "North stamp" not in part
        assert audit["text"] not in part and "second log" not in part
    a = run(rt, db, dict(req, probe="rule", detail="P4 canonical fields"))
    assert a["evidence"] == [] and a["dependencies"] == audit["evidence"]
    assert a["prior_receipt"] == audit["receipt"] and a["anchor_receipt"] == first["receipt"]
    assert "canonical" not in message("first")
    with database(db) as s:
        export_file(s, tmp_path / "backup")
    with database(tmp_path / "reopen.sqlite3") as s:
        restore_file(s, tmp_path / "backup")
        assert runs(s)[-1] == a and not list(s.get("review")) and not list(s.get("remember"))


def test_diagnostic_cannot_change_input_or_reuse_other_receipts(tmp_path):
    rt, db, first, pre, audit, req = context(tmp_path)
    valid = dict(req, probe="rule", detail="provided fields")
    permit = rt.action(db, "personal", valid)["permit"]
    for change in (dict(detail="other"), dict(probe="compare")):
        with pytest.raises(ValueError, match="重新预览"):
            rt.action(db, "personal", dict(valid, op="model_run", permit=permit) | change)
    result = run(rt, db, valid)
    for change in (
        dict(revisit=first["id"]),
        dict(revisit=pre["id"]),
        dict(revisit=result["id"]),
        dict(inquiry="audit"),
        dict(independent=False),
        dict(protocol=RULES),
        dict(addition=0),
        dict(evidence=audit["evidence"]),
        dict(probe="fields"),
        dict(probe="first"),
        dict(probe="hidden"),
        dict(probe="unknown"),
        dict(probe=["rule"]),
        dict(detail=True),
        dict(detail=" "),
        dict(detail="x" * 1201),
        dict(message="other"),
        dict(detail="token=ok?token=private"),
    ):
        with pytest.raises(ValueError):
            rt.action(db, "personal", valid | change)
    for bad in (
        dict(req, probe="compare"),
        dict(req, probe="rule"),
        dict(req, probe="fields", detail="x", evidence=audit["evidence"][:1]),
    ):
        with pytest.raises(ValueError):
            rt.action(db, "personal", bad)
    with pytest.raises(ValueError):
        Runtime(LocalModel("different", 8001)).action(db, "personal", valid)
    view = rt.action(db, "personal", valid)
    revise(db, dict(req, evidence=audit["evidence"]))
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(valid, op="model_run", permit=view["permit"]))
    with database(db) as s:
        assert runs(s)[-1]["outdated"]


def test_late_diagnostic_is_discarded_even_with_no_evidence_sent(tmp_path):
    rt, db, _, _, audit, req = context(tmp_path)

    def inference(body, control):
        revise(db, dict(req, evidence=audit["evidence"]), replaces=audit["addition"])
        return answer(body, control)

    row = run(Runtime(rt.config, infer=inference), db, dict(req, probe="first"))
    assert row["status"] == "stale" and not row.get("text")


def test_optional_single_decision_and_failed_diagnostic_retains_input(tmp_path):
    rt, db, _, _, _, req = context(tmp_path)
    for invalid in (
        dict(probe="history", choice_only=True),
        dict(probe="compare", detail="x", choice_only=1),
    ):
        with pytest.raises(ValueError):
            rt.action(db, "personal", req | invalid)
    pair = dict(req, probe="direct", detail="South")
    view = rt.action(db, "personal", pair)
    one = dict(pair, choice_only=True)
    with pytest.raises(ValueError, match="重新预览"):
        rt.action(db, "personal", dict(one, op="model_run", permit=view["permit"]))
    assert "只写一个判断词" in rt.action(db, "personal", one)["messages"][1]["content"]

    def broken(body, control):
        raise RuntimeError

    row = run(Runtime(rt.config, infer=broken), db, one)
    assert row["status"] == "failed" and row["failure"] and row["detail"] == "South"
