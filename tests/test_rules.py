"""The local decision never depends on model phrasing, completion or rule order."""

import pytest
from test_judgment import context
from test_revision import run

from nivri.service import execute
from nivri.store import database


@pytest.mark.parametrize(
    "old,new,mismatch,relation,action",
    [
        ("37", "37", False, "相同", "坚持"),
        ("B", "C", False, "不同", "更正"),
        ("07", "7", False, "不同", "更正"),
        ("X", "X", True, "无法确定", "暂缓"),
        ("17", "42", True, "无法确定", "暂缓"),
        (None, "Z", False, "无法确定", "暂缓"),
        ("X", None, False, "无法确定", "暂缓"),
        (None, None, False, "无法确定", "暂缓"),
    ],
)
def test_local_decision_without_model(old, new, mismatch, relation, action):
    with database() as s:
        for order in range(3):
            exercise = dict(stage="both", old=old, new=new, order=order)
            if mismatch:
                exercise["mismatch"] = True
            result = execute(s, dict(op="check_values", exercise=exercise))
            assert result["relation"] == relation and result["action"] == action
            assert result["hold"] == (action == "暂缓")
            assert result["reason"]
        assert not list(s.get("run"))


def test_wrong_model_cannot_override_hold(tmp_path):
    rt, db, row, d = context(tmp_path)

    def wrong(body, control):
        assert "本机规则结论" not in str(body)
        return dict(text="相同", finish="stop", prompt_tokens=40, completion_tokens=1)

    rt.infer = wrong
    ex = dict(stage="relation", old="37", new="37", mismatch=True, short=True)
    p = rt.action(db, "personal", dict(d, exercise=ex))
    assert p["rule"]["hold"] and "暂缓" not in p["messages"][1]["content"]
    reply = run(rt, db, dict(d, exercise=ex))
    assert reply["text"] == "相同" and reply["rule"]["action"] == "暂缓"
    assert reply["rule"] == p["rule"]
    with database(db) as s:
        assert not list(s.get("review"))
        assert not list(s.get("practice"))


def test_known_relation_cannot_mix_values():
    with database() as s:
        for order in range(3):
            ex = dict(stage="decision", relation="不同", order=order)
            assert execute(s, dict(op="check_values", exercise=ex))["action"] == "更正"
            with pytest.raises(ValueError):
                execute(s, dict(op="check_values", exercise=dict(ex, old="1")))
