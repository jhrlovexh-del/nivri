"""Only a project's own verified group tools follow ordinary stage advancement."""

import pytest
from test_document_scope import advance, command
from test_document_trace import modify
from test_goal_routing import propose
from test_group_reuse import CSV, PLAIN, USE, deliver, files, workspace
from test_group_transfer import GOAL, NEXT, RAW, linked
from test_source_revisions import revise

from nivri import delivery_library, portable
from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.store import database


def progress(path, ref, *stages):
    with database(path) as s:
        for stage in stages:
            p = advance(s, stage)
        ref["expected"] = p["id"]


def test_original_tool_remains_visible_and_can_be_stopped_after_two_stages(tmp_path):
    path, ref, call, original, _ = workspace(tmp_path)
    _, stale = propose(call, USE + "\n" + CSV)
    progress(path, ref, 1, 2)
    now = call()["current"]
    assert now["old"] and now["status"] == "delivered" and now["reusable"]
    assert files(now) == files(original)
    with pytest.raises(ValueError):
        call("tool_scope", run=original["id"])
    with pytest.raises(ValueError):
        call("start", **stale)
    with pytest.raises(ValueError):
        call("retract", run=original["id"], stamp=stale["stamp"])
    _, waiting = propose(call, USE + "\n" + CSV)
    assert call("retract", run=original["id"], stamp=waiting["stamp"]) == {"stopped": True}
    with pytest.raises(ValueError):
        call("start", **waiting)
    with pytest.raises(ValueError, match="没有仍可使用"):
        propose(call, USE + "\n" + CSV)
    assert not call()["current"]["reusable"] and files(call()["current"]) == files(original)


@pytest.mark.parametrize("goal", [USE, PLAIN])
def test_reuse_and_historical_replay_across_stages_keep_the_original_proof(tmp_path, goal):
    path, ref, call, first, _ = workspace(tmp_path)
    progress(path, ref, 1)
    second = deliver(call, goal + "\n" + CSV)
    assert second["calls"] == 0 and second["reuse"]["origin"] == first["id"]
    assert files(second)["tool.py"] == files(first)["tool.py"]
    progress(path, ref, 2)
    assert files(call()["current"]) == files(second)
    with pytest.raises(ValueError):
        call("retract", run=second["id"], stamp=call()["stamp"])
    rows = delivery_library.action(tmp_path, dict(op="delivery_list"))["rows"]
    assert len(rows) == 2 and all(r["ready"] for r in rows)
    for row in rows:
        req = {k: row[k] for k in ("slot", "number", "check")}
        assert delivery_library.action(tmp_path, dict(op="delivery_download", **req))["content"]
    call("retract", run=first["id"], stamp=call()["stamp"])
    assert files(call()["current"]) == files(second)
    with database(path) as s:
        assert [r["state"] for r in portable.inventory(s)] == ["delivered"] * 2
        advance(s, 0, "v2")
        assert [r["state"] for r in portable.inventory(s)] == ["superseded"] * 2


@pytest.mark.parametrize("boundary", ["reset", "version", "correction"])
def test_an_old_origin_never_reenters_by_label_or_normal_advance(tmp_path, boundary):
    path, ref, call, first, note = workspace(tmp_path)
    if boundary == "correction":
        revise(path, ref, note["id"])
    else:
        with database(path) as s:
            advance(s, 1)
            advance(s, 0, "v2" if boundary == "version" else "v1")
    progress(path, ref, 1)
    assert call()["current"]["status"] == "superseded"
    with pytest.raises(ValueError, match="没有仍可使用"):
        propose(call, USE + "\n" + CSV)
    with pytest.raises(ValueError):
        call("retract", run=first["id"], stamp=call()["stamp"])


@pytest.mark.parametrize("change", [{"owner": 2}, {"goal": "另一件事"}, {"scope_revision": 99}])
def test_matching_endpoints_never_hide_an_intermediate_scope_break(tmp_path, change):
    path, ref, call, first, _ = workspace(tmp_path)
    progress(path, ref, 1)
    middle = ref["expected"]
    progress(path, ref, 2)
    modify(path, middle, lambda data: data.update(change))
    assert call()["current"]["status"] == "superseded"
    with pytest.raises(ValueError, match="没有仍可使用"):
        propose(call, USE + "\n" + CSV)
    with pytest.raises(ValueError):
        call("retract", run=first["id"], stamp=call()["stamp"])


@pytest.mark.parametrize("side", ["source", "target"])
def test_borrowed_tools_and_grants_stay_bound_to_exact_project_revisions(tmp_path, side):
    path, ref, owner, first, _, _, buyer, _ = linked(tmp_path)
    loan = deliver(buyer, GOAL + "\n" + RAW)
    derived = deliver(buyer, NEXT)
    if side == "source":
        progress(path, ref, 1)
        assert owner()["current"]["reusable"]
        with pytest.raises(ValueError):
            owner("tool_scope", run=first["id"])
    else:
        with database(path) as s:
            p = advance(s, 1, "v2", key="buyer")
        buyer = command(Missions(Runtime(None)), path, dict(key="buyer", expected=p["id"]))
    for record in (loan, derived):
        assert buyer(run=record["id"])["current"]["status"] == "superseded"
    with pytest.raises(ValueError):
        propose(buyer, NEXT.replace("请按", "请用项目工具，按"))
    with pytest.raises(ValueError):
        buyer("retract", run=loan["id"], stamp=buyer()["stamp"])
