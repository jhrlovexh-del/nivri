"""The product, not the test author, must control when to reveal, ask and return a proposal."""

from threading import Event

import pytest
from test_missions import workspace
from test_selection_data import GOAL, TABLE
from test_source_revisions import revise

from nivri import selection_panel as panel
from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.store import database, encode


def suggestion(pick="乙", cell="R2C3", value="95"):
    return dict(pick=pick, cell=cell, value=value)


def room(tmp_path, override=None, same=False):
    path = tmp_path / "personal.sqlite3"
    ref = workspace(path, same=same)
    board = Missions(Runtime(None))
    seen = []

    def infer(body, control):
        stage = body["messages"][0]["content"].split("】")[0][1:]
        seen.append((stage, body))
        n = len(seen)
        if override:
            other = override(stage, n)
        else:
            other = None
        if other is not None:
            content = other
        elif stage == panel.INITIAL and n == 2:
            content = suggestion("乙", "R1C2", "301")
        elif stage in (panel.INITIAL, panel.ANSWER) and n in (1, 5):
            content = suggestion("甲", "R1C3", "98")
        elif stage == panel.QUERY:
            content = {"cell": "R1C2", "angle": "约束"}
        else:
            content = suggestion()
        if stage == panel.ANSWER:
            content.setdefault("askedValue", "301")
        if stage == panel.REVIEW:
            content.setdefault("verdict", "通过")
        return dict(
            finish="stop",
            reported_model=body["model"],
            text=encode(content),
            prompt_tokens=48,
            completion_tokens=36,
        )

    board.runtime.infer = infer

    def call(action="status", **kwargs):
        return board.command(path, dict(op="mission_" + action, **ref, **kwargs))

    def start(**changes):
        request = dict(
            goal=GOAL,
            delivery="selection",
            table=TABLE,
            option_ref=None,
            stamp=call()["stamp"],
            limit=8,
        )
        return call("start", **dict(request, **changes))

    def finish():
        board.thread.join(20)
        assert not board.thread.is_alive()
        return call()["current"]

    return path, ref, board, seen, call, start, finish


def test_independent_evidence_challenge_repair_review_and_explicit_owner_resolution(tmp_path):
    path, ref, board, calls, call, start, finish = room(tmp_path)
    started = start()
    report = finish()
    assert report["status"] == "delivered", report.get("reason")
    a = report["artifact"]
    detail = report["selection"]
    assert detail["evidence"] is None
    assert all(part in a["text"] for part in [*detail["basis"], detail["message"], detail["original"]])
    team = a["team"]
    assert a["computed"]["decision"] == "乙" and team["approved"] and team["unanswered"] == 0
    assert len(calls) == team["calls"] == 8
    first, second = calls[0][1], calls[1][1]
    assert first["messages"] == second["messages"] and first["model"] != second["model"]
    assert all(not b["cache_prompt"] for step, b in calls)
    assert not any(w in str(first["messages"]) for w in ('"pick":', "反对", "反驳", "推翻", "找错"))
    assert team["early"] == [team["first"][1]["id"]]
    assert team["revision"]["grounded"] and team["review"]["role"] != team["revision"]["role"]
    assert any(i["kind"] == "selection_return" and "R1C2" in i["issue"] for i in report["events"])
    assert all(q["role"] != q["target"] for q in team["questions"])
    assert all(x["addressed"] for x in team["responses"])
    assert not team["responses"][0]["grounded"] and team["revision"]["grounded"]
    assert call()["current"]["artifact"] == a and not report["decisions"]
    decision = dict(
        **started,
        seal=a["seal"],
        prior=None,
        choice="暂缓",
        reason="需要供应方报价",
        reopen="书面报价送达",
    )
    call("selection_decide", **decision)
    with pytest.raises(ValueError):
        call("selection_decide", **decision)
    entry = call()["current"]["decisions"][-1]
    assert entry["choice"] == "暂缓" and entry["reopen"] == "书面报价送达"
    call("selection_decide", **dict(decision, choice="重开", prior=entry["id"]))
    assert [x["choice"] for x in call()["current"]["decisions"]] == ["暂缓", "重开"]
    assert len(calls) == 8


def test_unfinished_opponent_cannot_see_first_answer_and_stop_does_not_repeat(tmp_path):
    arrived, release = Event(), Event()

    def slow(stage, n):
        if n == 2:
            arrived.set()
            assert release.wait(12)

    path, ref, board, calls, call, start, finish = room(tmp_path, slow)
    ticket = start()
    try:
        assert arrived.wait(12)
        result = call()["current"]
        assert not result["artifact"] and result["status"] == "running"
        visible = [x for x in result["events"] if x["kind"] == "response"]
        assert len(visible) == 1 and visible[0]["sealed"]
        assert "R1C3" not in str(result["events"]) and '"pick":' not in str(calls[1][1]["messages"])
        call("stop", **ticket)
    finally:
        release.set()
    assert finish()["status"] == "blocked" and len(calls) == 2


def test_reviewer_cannot_override_bad_quotes_and_missing_answers(tmp_path):
    def wrong(stage, n):
        if stage in (panel.INITIAL, panel.ANSWER, panel.REWORK, panel.REVIEW):
            return suggestion("甲", "R1C3", "301")

    path, ref, board, calls, call, start, finish = room(tmp_path, wrong)
    start()
    result = finish()
    a = result["artifact"]
    assert a["team"]["reason"] == "veto" and not a["team"]["approved"]
    assert not a["team"]["early"] and len(calls) == 8
    assert a["computed"]["decision"] == "乙" and "拦下" in a["text"]
    with database(path) as s:
        s.put("mission_event", str(result["id"]), action="extra")
    assert call()["current"]["status"] == "blocked" and not call()["current"]["artifact"]


def test_accurate_numbers_do_not_establish_a_pick_or_validate_someone_elses_revision(tmp_path):
    def prior_failure(stage, n):
        if stage in (panel.INITIAL, panel.ANSWER):
            return suggestion("甲", "R1C3", "98") if n in (1, 5) else suggestion("甲", "R2C3", "95")
        if stage == panel.REWORK:
            return suggestion("甲", "R1C2", "98")

    *_, start, finish = room(tmp_path, prior_failure)
    start()
    report = finish()
    team = report["artifact"]["team"]
    assert all(e["accurate"] and not e["position"] for e in team["first"])
    assert not team["early"] and not team["unanswered"]
    assert team["review"]["grounded"] and not team["revision"]["accurate"]
    assert "拦下" in report["selection"]["message"] and not team["approved"]


def test_quoting_a_different_value_does_not_settle_a_specific_challenge(tmp_path):
    def ignore(stage, n):
        if stage == panel.ANSWER and n == 6:
            return dict(suggestion(), askedValue="98")

    *_, start, finish = room(tmp_path, ignore)
    start()
    team = finish()["artifact"]["team"]
    assert team["revision"]["grounded"] and team["review"]["grounded"]
    assert team["unanswered"] == 1 and not team["approved"] and team["reason"] == "pending"


def test_cost_follows_the_actual_dispute_instead_of_always_using_every_turn(tmp_path):
    def agree(stage, n):
        return suggestion()

    path, ref, board, calls, call, start, finish = room(tmp_path, agree)
    start(goal=GOAL.split("。")[0])
    a = finish()["artifact"]
    assert a["team"]["approved"] and len(calls) == 3 and not a["team"]["questions"]
    start(goal="选出工期小于2天且费用最低的方案")
    b = finish()["artifact"]
    assert b["team"]["calls"] == 0 and not b["team"]["approved"] and len(calls) == 3
    assert not b["team"]["early"]


def test_credentials_extra_fields_unknown_conditions_and_half_budgets_cannot_send(tmp_path):
    path, ref, board, calls, call, start, finish = room(tmp_path)
    for edit in (
        {"limit": 7},
        {"limit": 9},
        {"with_chatgpt": True},
        {"share": True},
        {"goal": "先别做，" + GOAL},
        {"goal": GOAL + "能先分析吗？"},
        {"goal": "请选出预算合适的方案"},
        {"option_ref": "guessed"},
    ):
        with pytest.raises(ValueError):
            start(**edit)
    assert not calls
    with database(path) as s:
        assert not list(s.get("mission"))


def test_project_evidence_supplies_the_only_input_and_revocation_stops_adoption(tmp_path):
    path, ref, board, calls, call, start, finish = room(tmp_path)
    with database(path) as s:
        source = s.put(
            "note",
            ref["key"],
            project_id=ref["expected"],
            role=1,
            note_type="evidence",
            version="v1",
            message=TABLE,
            source="记录A",
        )
    assert len(call("selection_sources")["sources"]) == 1
    ticket = start(table="")
    answer = finish()
    assert answer["status"] == "delivered"
    revise(path, ref, source["id"], TABLE.replace("301", "270"))
    aged = call()["current"]
    assert aged["status"] == "superseded" and not aged["artifact"] and not aged["resumable"]
    assert not aged["selection"] and answer["selection"]["evidence"]["id"] == source["id"]
    with pytest.raises(ValueError):
        call(
            "selection_decide",
            **ticket,
            choice="采纳",
            prior=None,
            seal=answer["artifact"]["seal"],
            reason="原件",
            reopen="有更正",
        )
    assert len(calls) == 8
