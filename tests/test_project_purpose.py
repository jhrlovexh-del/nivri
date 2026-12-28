"""Current-project references are never free-form permission, a hidden rerun or a subscription."""

import pytest
from test_document_trace import modify
from test_goal_routing import MEASURE, RAW, propose, source
from test_group_rules import GOAL as PROGRAM
from test_group_rules import UNIQUE
from test_missions import GOAL as TEXT
from test_missions import board_for, scripted, wait
from test_selection_data import GOAL, TABLE
from test_selection_direct import room
from test_source_revisions import revise

from nivri import calculation_changes, portable
from nivri.store import database

INSPECT = "看看既定目标有哪些改进空间，尽最大努力完善。"
UPDATE = "请复算本项目所有受影响的结果。"
FOLLOW = "按当前项目目标继续交付"


def seeded(tmp_path, goal=MEASURE, body=RAW):
    path, b, ref, call, _ = room(tmp_path)
    modify(path, ref["expected"], lambda r: r.update(goal=goal))
    if body:
        source(path, ref, body)
    return path, b, ref, call


@pytest.mark.parametrize(
    "text",
    [
        INSPECT,
        "系统评估这件事的最终意图，争取最大限度改进。",
        "梳理现有需求，找出项目最短的板块",
        "看看这个项目的进度",
        "结合现有项目全面提升质量",
    ],
)
def test_direction_is_an_assessment_not_an_automatic_table_request(tmp_path, text):
    path, b, ref, call = seeded(tmp_path)
    with database(path) as s:
        before = s.conn.total_changes
    preview, cmd = propose(call, text)
    assert not preview["ready"] and preview["kind"] == "project_direction"
    assert preview["context"]["goal"] == MEASURE and preview["context"]["evidence_count"] == 1
    assert call("judge", goal=text)["needs_project"]
    with pytest.raises(ValueError):
        call("start", **cmd)
    with pytest.raises(ValueError):
        call("start", goal=text, stamp=call()["stamp"], limit=8)
    with pytest.raises(ValueError):
        call("preview", goal=text, stamp=call()["stamp"], limit=8, with_chatgpt=True)
    assert not b.thread and not call()["history"]
    with database(path) as s:
        assert before == s.conn.total_changes
        assert not list(s.get("mission"))


@pytest.mark.parametrize(
    "goal,body,kind",
    [(MEASURE, RAW, "calculation"), (GOAL, TABLE, "selection"), (PROGRAM, UNIQUE, "group_tool")],
)
def test_resolution_is_one_level_and_pinned_to_the_project_goal(tmp_path, goal, body, kind):
    path, b, ref, call = seeded(tmp_path, goal, body)
    view, cmd = propose(call, FOLLOW)
    assert (
        view["ready"]
        and view["limit"] == 0
        and view["kind"] == kind
        and view["context"]["goal"] == goal
    )
    with pytest.raises(ValueError):
        call("start", **(cmd | dict(goal=goal)))
    call("start", **cmd)
    actual = call()["current"]
    assert actual["status"] == "delivered" and actual["goal"] == goal and actual["calls"] == 0
    assert not propose(call, FOLLOW)[0]["ready"]
    with pytest.raises(ValueError):
        call("start", **cmd)


def test_no_cross_project_resolution_or_silent_evidence_choice(tmp_path):
    path, b, ref, call = seeded(tmp_path)
    _, cmd = propose(call, FOLLOW)
    source(path, ref, RAW.replace("13,9", "20,8"))
    with pytest.raises(ValueError):
        call("start", **cmd)
    options, _ = propose(call, FOLLOW)
    assert not options["ready"] and len(options["choices"]) == 2
    plan, cmd = propose(call, FOLLOW, source_ref=options["choices"][-1]["hash"])
    assert plan["ready"] and plan["context"]["goal"] == MEASURE
    with pytest.raises(ValueError):
        propose(call, "评估另一个项目的进度")
    assert not call()["history"]


@pytest.mark.parametrize(
    "original",
    [FOLLOW, UPDATE, INSPECT, "先别写一份简报", "能写一份提纲吗？", "请写一份新闻稿并发布", "按这个办"],
)
def test_saved_text_cannot_expand_or_overrule_a_guard(tmp_path, original):
    _, b, _, call = seeded(tmp_path, original, None)
    view, cmd = propose(call, FOLLOW)
    assert not view["ready"] and "proof" not in view
    with pytest.raises(ValueError):
        call("start", **cmd)
    assert not b.thread


@pytest.mark.parametrize("sectioned", [True, False])
def test_two_local_seats_use_the_resolved_task_only_on_explicit_launch(tmp_path, sectioned):
    log = []
    b, call = board_for(tmp_path, scripted(log))
    path = tmp_path / "personal.sqlite3"
    with database(path) as s:
        p = list(s.get("project"))[-1]
    # The fixture can produce open plans only. A mismatched named-section reply must remain blocked.
    text = TEXT if sectioned else TEXT.partition("。")[0]
    modify(path, p["id"], lambda r: r.update(goal=text))
    plan, cmd = propose(call, FOLLOW)
    assert plan["ready"] and plan["kind"] == "text" and not log
    call("start", **cmd)
    actual = wait(b, call)
    assert (
        actual["goal"] == text and actual["status"] == ("blocked" if sectioned else "delivered") and log
    )
    assert not any(FOLLOW in str(item) for item in log)


def earlier(tmp_path, choice=None):
    path, b, ref, call, _ = room(tmp_path)
    first = source(path, ref, RAW, "原始甲")
    second = source(path, ref, TABLE, "原始乙")
    old = []
    for task in (MEASURE, "求时延的最小值", GOAL):
        _, cmd = propose(call, task)
        call("start", **cmd)
        old.append(call()["current"])
    if choice:
        run = old[-1]
        call(
            "selection_decide",
            run=run["id"],
            prior=None,
            seal=run["artifact"]["seal"],
            choice=choice,
            reason="保留复查",
            reopen="来源变化",
        )
    revise(path, ref, first["id"], RAW.replace("13,9", "14,7"))
    revise(path, ref, second["id"], TABLE.replace("301", "300"))
    return path, b, ref, call, old


@pytest.mark.parametrize("update", [UPDATE, "请按本项目最新证据，复算所有受影响的结果。"])
def test_one_goal_rechecks_different_outputs_and_cannot_inherit_choices(tmp_path, update):
    path, b, ref, call, old = earlier(tmp_path, "采纳")
    view, cmd = propose(call, update)
    assert view["ready"] and view["limit"] == 0 and len(view["context"]["updates"]) == 3
    assert not propose(call, INSPECT)[0]["ready"]
    result = call("start", **cmd)
    assert result["run"] == result["updates"][-1]["number"]
    for previous, pair in zip(old, result["updates"], strict=True):
        assert pair["prior"] == previous["id"]
        fresh = call(run=pair["number"])["current"]
        assert (
            fresh["status"] == "delivered" and fresh["goal"] == previous["goal"] and fresh["calls"] == 0
        )
        assert fresh["citation"]["previous_run"] == previous["id"] and not fresh["decisions"]
        assert call(run=previous["id"])["current"]["status"] == "superseded"
    assert not b.thread and not propose(call, UPDATE)[0]["ready"]
    with pytest.raises(ValueError):
        call("start", **cmd)
    with database(path) as s:
        assert len(portable.inventory(s)) == 6 and len(list(s.get("project_updates"))) == 1


def test_atomic_rollback_even_after_one_successful_recheck(tmp_path, monkeypatch):
    path, b, ref, call, old = earlier(tmp_path)
    _, cmd = propose(call, UPDATE)
    apply = calculation_changes.apply
    done = []

    def fail(*args):
        if done:
            raise ValueError("second result stopped")
        result = apply(*args)
        done.append(result)
        return result

    monkeypatch.setattr(calculation_changes, "apply", fail)
    with pytest.raises(ValueError, match="second result"):
        call("start", **cmd)
    assert len(done) == 1 and len(call()["history"]) == 3
    with database(path) as s:
        assert not list(s.get("project_updates"))
    assert propose(call, UPDATE)[0]["ready"]


@pytest.mark.parametrize(
    "cause", ["defer", "held", "unknown", "broken", "withdraw", "reroute", "incompatible"]
)
def test_one_blocker_protects_the_full_batch(tmp_path, cause):
    path, b, ref, call, old = earlier(tmp_path, "暂缓" if cause == "held" else None)
    view, cmd = propose(call, UPDATE)
    if cause != "held":
        assert view["ready"]
        r = view["context"]["updates"][0]
        if cause == "defer":
            call("defer_source", run=r["number"], target=r["target"], state="superseded")
        elif cause == "unknown":
            with database(path) as s:
                new = s.put(
                    "mission",
                    ref["key"],
                    project_id=ref["expected"],
                    goal="独立任务",
                    limit=1,
                    lead=1,
                    reviewer=2,
                )
                s.put("mission_event", str(new["id"]), action="request", role=1)
        elif cause == "broken":
            modify(path, old[0]["events"][0]["id"], lambda t: t.update(seal="bogus"))
        elif cause == "withdraw":
            from nivri import provenance

            with database(path) as s:
                provenance.withdraw(
                    s,
                    provenance.preview(
                        s, dict(op="withdraw_evidence", **ref, note=r["target"], why="不再可靠")
                    ),
                )
        elif cause == "reroute":
            revise(path, ref, r["target"], RAW.replace("13,9", "12,9"))
            assert propose(call, UPDATE)[0]["ready"]
        else:
            revise(path, ref, r["target"], "站点,时长\n北,4\n南,3")
    if cause != "reroute":
        assert not propose(call, UPDATE)[0]["ready"]
    with pytest.raises(ValueError):
        call("start", **cmd)
    with database(path) as s:
        assert not list(s.get("project_updates"))
        assert not any("prior_calculation" in r for r in s.get("mission"))


def test_batch_events_must_point_to_their_own_current_project(tmp_path):
    path, _, ref, call, _ = earlier(tmp_path)
    _, cmd = propose(call, UPDATE)
    posted = call("start", **cmd)
    shown = call()["project_updates"]
    assert [x["number"] for x in shown] == [x["number"] for x in posted["updates"]]
    assert call(run=shown[0]["number"])["project_updates"] == shown
    assert not call(run=shown[0]["prior"])["project_updates"]
    with database(path) as s:
        record = s.last("project_updates", ref["key"])
    modify(path, record["id"], lambda d: d["links"][0].update(number=shown[0]["prior"]))
    assert not call()["project_updates"] and call()["current"]["status"] == "delivered"


def test_never_authenticate_a_client_supplied_batch_or_reordered_requests(tmp_path):
    from nivri import goal_routing

    path, _, ref, call, _ = earlier(tmp_path)
    _, cmd = propose(call, UPDATE)
    with database(path) as s:
        p = s.last("project", ref["key"])
        _, payload = goal_routing.compile_route(s, p, cmd["stamp"], cmd, None, 12)
    forged = {k: v for k, v in payload.items() if k not in ("op", "key", "expected")}
    with pytest.raises(ValueError):
        call("start", **dict(forged, stamp=cmd["stamp"], goal=UPDATE))
    with pytest.raises(ValueError):
        call("start", **dict(cmd, requests=payload["requests"][::-1]))
    assert len(call()["history"]) == 3


@pytest.mark.parametrize(
    "prefix", ["先不要开始，", "举例，", "等会再说，", "如果预算足够，", "我只是想问，"]
)
def test_scope_cannot_turn_a_project_reference_into_authority(tmp_path, prefix):
    _, b, _, call = seeded(tmp_path)
    try:
        plan, _ = propose(call, prefix + FOLLOW)
    except ValueError:
        plan = {"ready": False}
    assert not plan["ready"] and not b.thread and not call()["history"]


def test_unresolved_reference_is_not_treated_as_a_ready_program(tmp_path):
    _, _, _, call = seeded(tmp_path, "了解可改进的方向", None)
    view, _ = propose(call, INSPECT)
    assert not view["ready"] and "suggestion" not in view["context"] and not call()["history"]


def test_numeric_column_named_project_still_works(tmp_path):
    _, _, _, call, _ = room(tmp_path)
    info, _ = propose(call, "分析项目目标的最大值\n编号,项目目标\n甲,7\n乙,9")
    assert info["kind"] == "calculation"
