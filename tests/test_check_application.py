"""A source can lend one sealed method, not its examples or system permissions."""

import pytest
from test_check_batches import NETWORK, PIECES
from test_check_trial import room

from nivri import check_batches as batch
from nivri.service import execute
from nivri.store import database, export_file, restore_file

TASK = dict(goal="核对合格件数是否不少于100件", table=PIECES)
CALL = dict(goal="核对可用时长是否大于60秒", table=NETWORK)


def setup(tmp_path):
    path, ref, board, bodies, exam, controls, run = room(tmp_path)
    with database(path) as s:
        other = execute(
            s, dict(op="project", key="other", goal="独立测量", title="联测", version="v1", role=1)
        )
        spare = execute(
            s, dict(op="project", key="spare", goal="不参与", title="无关", version="v1", role=1)
        )

    def act(op="status", target=None, db=path, **data):
        current = dict(key=target["key"], expected=target["id"]) if target else ref
        return board.command(db, dict(op="mission_measure_" + op, **current, **data))

    return path, act, run, other, spare, exam, controls, bodies


def ready_check(exam):
    check = exam()["check"]
    assert check["state"] == "ready", {
        key: check.get(key) for key in ("state", "reason", "phase", "phase_ms")
    }
    return check


def perform(act, data, target=None, method=True):
    plan = act("preview", target, **data)
    choice = plan["methods"][0]["token"] if method else None
    return act("run", target, **data, proof=plan["proof"], method=choice)


def test_same_data_requires_preview_frozen_scope_and_always_has_a_baseline(tmp_path):
    path, act, run, other, spare, exam, controls, bodies = setup(tmp_path)
    plan = act("preview", **TASK)
    assert not plan["methods"] and plan["rows"] == 2
    assert not act()["history"]
    for change in (dict(method="self"), dict(proof="stale"), CALL, dict(with_chatgpt=True)):
        with pytest.raises(ValueError):
            act("run", **{**TASK, "proof": plan["proof"], "method": None, **change})
    saved = perform(act, TASK, method=False)
    assert saved["current"]["result"]["mode"] == "direct" and not bodies
    with pytest.raises(ValueError):
        act("run", **TASK, proof=plan["proof"], method=None)
    assert act()["current"] == saved["current"]
    assert not act(target=other)["history"]
    with pytest.raises(ValueError):
        act("status", other, receipt=saved["current"]["id"])


def test_target_must_be_selected_explicitly_and_withdrawal_invalidates_previews(tmp_path):
    path, act, run, other, spare, exam, controls, bodies = setup(tmp_path)
    run()
    run()
    ready = ready_check(exam)
    assert not act("preview", other, **TASK)["methods"]
    assert act("preview", **TASK)["methods"]
    owner = perform(act, TASK)
    assert owner["current"]["result"]["mode"] == "checked"
    with pytest.raises(ValueError):
        act("lend", project=other["id"], stamp="wrong")
    grant = act("lend", project=other["id"], stamp=ready["stamp"])
    assert len(grant["loans"]) == 1
    assert not act("preview", spare, **CALL)["methods"]
    offer = act("preview", other, **CALL)
    assert offer["methods"] and not any(
        w in str(offer) for w in ["examples", "model", "questions", "choices", "program"]
    )
    answer = perform(act, CALL, other)
    assert answer["current"]["result"]["rows"][0]["decision"] == "不成立"
    assert answer["current"]["result"]["mode"] == "checked"
    assert "examples" not in str(answer)
    new = act("preview", other, **CALL)
    controls("pause")
    assert not act("preview", other, **TASK)["methods"]
    assert not act(target=other)["current"]["live"]
    controls("allow")
    act("revoke", grant=grant["loans"][0]["id"])
    assert not act("preview", other, **CALL)["methods"]
    with pytest.raises(ValueError):
        act("run", other, **CALL, proof=new["proof"], method=new["methods"][0]["token"])
    assert act(target=other)["current"]["result"] == answer["current"]["result"]
    assert not act(target=other)["current"]["live"]
    assert len(bodies) == 24


def test_regression_stops_method_in_both_projects_and_does_not_override_independent_result(
    tmp_path, monkeypatch
):
    path, act, run, other, spare, exam, controls, bodies = setup(tmp_path)
    run()
    run()
    ready = ready_check(exam)
    act("lend", project=other["id"], stamp=ready["stamp"])
    baseline = perform(act, TASK, method=False)
    original = batch.run

    def wrong(*args):
        rows = original(*args)
        rows[1][1] = 1 - rows[1][1]
        return rows

    monkeypatch.setattr(batch, "run", wrong)
    receipt = perform(act, TASK, other)["current"]
    assert (
        receipt["result"]["mode"] == "reverted"
        and receipt["result"]["rows"] == baseline["current"]["result"]["rows"]
    )
    assert not receipt["live"] and exam()["check"]["state"] == "retired"
    assert not act("preview", **TASK)["methods"] and not act("preview", other, **TASK)["methods"]
    assert len(bodies) == 24


def test_restore_keeps_results_but_never_lends_a_method_or_accepts_forged_data(tmp_path):
    path, act, run, other, spare, exam, controls, bodies = setup(tmp_path)
    run()
    run()
    act("lend", project=other["id"], stamp=ready_check(exam)["stamp"])
    receipt = perform(act, CALL, other)["current"]
    with database(path) as s:
        export_file(s, tmp_path / "sealed.jsonl")
    dest = tmp_path / "restore.db"
    with database(dest) as s:
        restore_file(s, tmp_path / "sealed.jsonl")
    assert not act("preview", other, dest, **CALL)["methods"]
    historical = act("status", other, dest)["current"]
    assert historical["result"] == receipt["result"] and not historical["live"]
    with database(path) as s:
        s.put("measurement", other["key"], project_id=other["id"], fake=True)
    assert act("status", other)["current"]["status"] == "blocked"
    assert len(bodies) == 24
