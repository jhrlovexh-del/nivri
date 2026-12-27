"""Offline acceptance. No model or external app participates."""

import base64
import io
import zipfile

import pytest
from test_document_trace import modify
from test_goal_routing import propose, source
from test_group_rules import GOAL, RAW, UNIQUE, launch
from test_selection_direct import room
from test_source_revisions import revise

from nivri import delivery_library, portable
from nivri.store import database


def run(call, table=UNIQUE):
    route, cmd = propose(call, GOAL + "\n" + table)
    assert route["kind"] == "group_tool" and route["limit"] == 0
    call("start", **cmd)
    return call()["current"], cmd


def test_project_alone_supplies_material_and_downloaded_program_is_usable(tmp_path):
    db, board, ref, call, _ = room(tmp_path)
    item = source(db, ref, UNIQUE, "分组原件")
    plan, cmd = propose(call, GOAL)
    assert plan["source"]["id"] == item["id"] and not call()["history"]
    call("start", **cmd)
    view = call()["current"]
    assert view["status"] == "delivered" and not board.thread and view["calls"] == view["limit"] == 0
    assert view["group_result"]["state"] == "passed" and view["artifact"]["source"]
    assert view["group_result"]["observations"][-1]["value"] == "5"
    with database(db) as s:
        assert portable.inventory(s)[0]["state"] == "delivered"
    listing = delivery_library.action(tmp_path, {"op": "delivery_list"})["rows"][0]
    assert listing["ready"] and listing["filename"].endswith(".zip")
    req = {key: listing[key] for key in ("check", "slot", "number")}
    download = delivery_library.action(tmp_path, dict(op="delivery_download", **req))
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(view["artifact"]["archive"]))) as z:
        assert set(z.namelist()) == {
            "expected.csv",
            "example.csv",
            "results.csv",
            "report.md",
            "tool.py",
        }
        src = z.read("tool.py").decode()
        assert src == view["artifact"]["source"] and "北" not in src
        assert z.read("results.csv").decode().endswith("新,5\n")
        done = launch(tmp_path, src, z.read("example.csv").decode())
        assert done.returncode == 0 and done.stdout == z.read("expected.csv")
    assert download["filename"] == listing["filename"]
    with pytest.raises(ValueError):
        call("start", **cmd)
    revise(db, ref, item["id"], UNIQUE.replace("东,11", "东,16"))
    view = call()["current"]
    assert view["status"] == "superseded" and not view["artifact"] and "group_result" not in view
    with pytest.raises(ValueError):
        delivery_library.action(tmp_path, dict(op="delivery_download", **req))
    with database(db) as s:
        assert portable.inventory(s)[0]["state"] == "superseded"


@pytest.mark.parametrize("delivery", ["group_tool", "calculation", "brief"])
def test_compiled_commands_must_come_from_this_preview(tmp_path, delivery):
    from nivri import goal_routing

    db, board, ref, call, _ = room(tmp_path)
    stamp = call()["stamp"]
    with database(db) as s:
        p = s.last("project", ref["key"])
        _, private = goal_routing.compile_route(
            s,
            p,
            stamp,
            dict(goal=GOAL + "\n" + UNIQUE, source_ref=None, stamp=stamp, limit=8),
            None,
            12,
        )
    forged = {k: v for k, v in private.items() if k not in ("op", "key", "expected")}
    if delivery == "calculation":
        forged = dict(
            goal="求耗时的合计", table="项目,耗时\n甲,3\n乙,4", citation=None, limit=0, stamp=stamp
        )
    elif delivery == "brief":
        forged = dict(goal="请根据项目证据写交接简报", material={}, limit=0, stamp=stamp)
    with pytest.raises(ValueError):
        call("start", **dict(forged, delivery=delivery))
    assert not board.thread and not call()["history"]


def test_no_authority_to_switch_records_or_use_direct_delivery(tmp_path):
    db, board, ref, call, _ = room(tmp_path, bound=True)
    old = source(db, ref, UNIQUE)
    _, cmd = propose(call, GOAL)
    source(db, ref, UNIQUE.replace("时长", "读数"), "另一次")
    with pytest.raises(ValueError):
        call("start", **cmd)
    ambiguous, _ = propose(call, GOAL)
    assert not ambiguous["ready"] and len(ambiguous["choices"]) == 2
    ref = next(x for x in ambiguous["choices"] if x["id"] == old["id"])
    _, cmd = propose(call, GOAL, source_ref=ref["hash"])
    for changes in (
        dict(delivery="group_tool"),
        dict(with_chatgpt=True),
        dict(source_ref=None),
        dict(stamp="x"),
        dict(proof=None),
        dict(goal=GOAL + "\n" + UNIQUE),
    ):
        with pytest.raises(ValueError):
            call("start", **(cmd | changes))
    assert not call()["history"] and not board.thread
    call("start", **cmd)
    assert call()["current"]["status"] == "delivered" and not board.thread


@pytest.mark.parametrize(
    "table,expected",
    [
        (RAW, "ambiguous"),
        (UNIQUE.replace("北,8,2,4", "北,8,2,1234567"), "unexplained"),
        (UNIQUE.replace("东,11,3,4", "东,11,3,5"), "mismatch"),
        (UNIQUE.replace("新,7,2,", "新,7,-1,"), "undefined"),
    ],
)
def test_do_not_publish_and_do_not_use_revealed_data_as_new_holdout(tmp_path, table, expected):
    db, board, ref, call, _ = room(tmp_path)
    view, cmd = run(call, table)
    study = view["group_result"]
    assert view["status"] == "blocked" and not view["artifact"] and study["state"] == expected
    assert study["checked"] == (expected in ("mismatch", "undefined"))
    if expected == "ambiguous":
        assert study["question"] and "observations" not in study
        updated, _ = run(call, UNIQUE)
        assert updated["status"] == "delivered"
    if expected == "mismatch":
        assert not any(c["stage"] == "待算" for c in study["observations"])
        with pytest.raises(ValueError, match="留出"):
            propose(call, GOAL + "\n" + UNIQUE.replace("东", "再测"))
    assert not board.thread
    with database(db) as s:
        assert portable.inventory(s)


@pytest.mark.parametrize("where", ["mission", "mission_event", "mission_end"])
def test_replay_drops_outputs_on_change(tmp_path, where):
    db, board, ref, call, _ = room(tmp_path)
    view, _ = run(call)
    with database(db) as s:
        item = list(s.get(where))[-1]
    field = {"mission": "goal", "mission_event": "program", "mission_end": "artifact"}[where]
    modify(db, item["id"], lambda d: d.update({field: "replacement"}))
    result = call()["current"]
    assert (
        result["status"] == "blocked" and not result["artifact"] and result["code"] == "group_invalid"
    )


@pytest.mark.parametrize(
    "goal",
    [
        "如何" + GOAL + "？",
        "先别执行，" + GOAL,
        "等我确认再" + GOAL,
        GOAL + "并上传。",
        GOAL + "再分类",
        GOAL.replace("有效速率", "时延"),
    ],
)
def test_scope_and_schema_do_not_allow_a_partial_solution(tmp_path, goal):
    _, board, _, call, _ = room(tmp_path)
    with pytest.raises(ValueError):
        propose(call, goal + "\n" + UNIQUE)
    assert not call()["history"] and not board.thread
