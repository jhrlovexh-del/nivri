"""Blind proposals stay free. A final ruling names one actual proposal and one intact quote."""

import pytest
from test_selection_data import GOAL, TABLE
from test_selection_team import room

from nivri import action_intent, selection_data, selection_plan, selection_ruling
from nivri import selection_panel as panel
from nivri.store import database, encode

TEAM = "请两名本机成员独立选型，" + GOAL[1:]
GOOD = dict(pick="乙", quote="R2C3=95")
WRONG = dict(pick="甲", quote="R1C3=98")
PASS = dict(ruling="通过｜乙", quote="R2C3=95")


def linked(path, revision=GOOD, verdict=PASS, **opts):
    db, ref, board, log, call, start, finish = room(path, **opts)
    old = board.runtime.infer

    def infer(body, control):
        stage = body["messages"][0]["content"].split("】")[0][1:]
        form = body["response_format"]["schema"]
        constrained = set(form["properties"]) in ({"proposal"}, {"ruling"})
        if stage not in (panel.REWORK, panel.REVIEW) or (
            "quote" not in form["properties"] and not constrained
        ):
            return old(body, control)
        log.append((stage, body))
        reply = revision if stage == panel.REWORK else verdict
        if constrained and revision is GOOD and verdict is PASS:
            reply = (
                dict(proposal="乙｜R2C3=95")
                if stage == panel.REWORK
                else dict(ruling="通过｜乙｜R2C3=95")
            )
        return dict(
            finish="stop",
            reported_model=body["model"],
            text=encode(reply),
            prompt_tokens=48,
            completion_tokens=36,
        )

    board.runtime.infer = infer
    return db, log, call, start, finish


def route(call, text=TEAM, limit=12):
    return dict(stamp=call()["stamp"], goal=text + "\n" + TABLE, limit=limit, source_ref=None)


def test_request_is_scoped_and_pinned_before_dispatch(tmp_path):
    path, log, call, start, finish = linked(tmp_path)
    request = route(call)
    preview = call("route", **request)
    assert preview["title"] == "双人独立选型" and preview["limit"] == 8 and not log
    with pytest.raises(ValueError):
        call("start", delivery="auto", proof=preview["proof"], **route(call, GOAL))
    assert not log
    receipt = call("start", delivery="auto", proof=preview["proof"], **request)
    result = finish()
    assert result["id"] == receipt["run"] and result["status"] == "delivered", result.get("reason")
    with database(path) as s:
        run = s.by_id("mission", result["id"])
    assert run["goal"] == TEAM and run["ruling"] == run["pairing"]["ruling"] == selection_ruling.VERSION
    assert run["limit"] == len(log) == 8
    assert not run["subscription"] and run["lead"] != run["reviewer"]
    team = result["artifact"]["team"]
    assert result["pairing"]["official"] and team["approved"]
    n = team["revision"]["id"]
    assert team["review"]["reviewed"] == n and f"复核末稿 #{n}" in result["artifact"]["text"]
    assert selection_ruling.NOTICE in result["artifact"]["text"]
    assert log[0][1]["messages"] == log[1][1]["messages"]
    for _, body in log[:6]:
        assert "引用备选" not in encode(body) and "ruling" not in encode(body)
    assert run["screen"] == run["pairing"]["screen"]
    for _, body in log[6:]:
        choices = next(iter(body["response_format"]["schema"]["properties"].values()))["enum"]
        assert any(c.endswith("乙｜R2C3=95") for c in choices)
        assert not any("R2C3=98" in c for c in choices)
    for change in [
        dict(ruling="future"),
        dict(pairing={}),
        dict(pairing=dict(run["pairing"], ruling="unknown")),
    ]:
        with pytest.raises(ValueError):
            selection_plan.verify(dict(run, **change))
    for key in ("pairing", "ruling", "screen"):
        with pytest.raises(ValueError):
            selection_plan.verify({k: v for k, v in run.items() if k != key})


def test_all_original_nine_quotes_remain_in_legacy_linked_protocol(tmp_path):
    _, log, _, start, finish = linked(tmp_path)
    start(strategy="linked")
    assert finish()["artifact"]["team"]["approved"]
    assert len(log) == 8
    for _, body in log[6:]:
        choices = body["response_format"]["schema"]["properties"]["quote"]["enum"]
        assert len(choices) == 9 and "R2C3=95" in choices and "R2C3=98" not in choices


@pytest.mark.parametrize(
    "revision,verdict,valid",
    [
        (WRONG, PASS, False),
        (WRONG, dict(ruling="退回｜乙", quote="R2C3=95"), True),
        (WRONG, dict(ruling="通过｜甲", quote="R1C3=98"), True),
        (GOOD, dict(PASS, quote="R1C2=300"), False),
        (GOOD, dict(PASS, quote="R7C7=95"), False),
        (GOOD, dict(PASS, verdict="通过"), False),
        (GOOD, dict(PASS, ruling="暂缓｜乙"), True),
        (GOOD, dict(PASS, ruling="退回｜乙"), True),
        (GOOD, dict(PASS, quote="R1C3=98"), True),
        (dict(GOOD, quote="R2C3=98"), PASS, False),
    ],
)
def test_no_repair_of_malformed_quotes_no_approval_without_matching_manuscript(
    tmp_path, revision, verdict, valid
):
    _, log, _, start, finish = linked(tmp_path, revision, verdict)
    start(strategy="linked")
    result = finish()
    assert result["status"] == "delivered", result.get("reason")
    team = result["artifact"]["team"]
    assert not team["approved"] and not result["pairing"]["official"]
    assert len(log) == 8
    if not valid:
        assert not result["pairing"]["comparison"]["misapproval"]
    choices = log[-1][1]["response_format"]["schema"]["properties"]["ruling"]["enum"]
    primary = team["revision"]["answer"].get("pick")
    assert [v for v in choices if v.startswith("通过")] == (["通过｜" + primary] if primary else [])
    assert all(x + "｜乙" in choices for x in ["退回", "暂缓"])
    assert bool(team["review"]["answer"]) == valid
    if valid and verdict["ruling"].startswith("通过"):
        assert team["reason"] == "veto"


def test_old_protocol_stays_replayable_and_first_round_does_not_change(tmp_path):
    _, log, call, start, finish = linked(tmp_path)
    first = start()
    before = finish()
    previous = log[:]
    log.clear()
    start(strategy="linked")
    after = finish()
    assert before["artifact"]["team"]["approved"] and after["artifact"]["team"]["approved"]
    assert selection_ruling.NOTICE not in before["artifact"]["text"]
    for (_, old), (_, new) in zip(previous[:6], log[:6], strict=True):
        assert old["messages"] == new["messages"] and old["response_format"] == new["response_format"]
    assert call(run=first["run"])["current"]["artifact"]["seal"] == before["artifact"]["seal"]


@pytest.mark.parametrize(
    "prefix", ["请两名本机成员独立选型，", "让两位成员分别", "请团队独立核对，", "请由2名本地成员独立"]
)
def test_only_an_explicit_directive_is_routed_to_the_team(tmp_path, prefix):
    _, log, call, start, _ = linked(tmp_path)
    goal = prefix + GOAL[1:]
    assert call("route", **route(call, goal))["limit"] == 8
    assert call("route", **route(call, GOAL))["limit"] == 0
    with pytest.raises(ValueError, match="上限不足"):
        call("route", **route(call, goal, 7))
    with pytest.raises(ValueError, match="启用独立选型"):
        start(goal=goal, strategy="calculation", limit=0)
    assert not log


@pytest.mark.parametrize(
    "prefix",
    ["不用", "如果同意，", "等我确认后，", "举个例子，", "不需要", "只是想问，", "“", "只要一个数字，"],
)
def test_no_inference_from_quotes_conditions_and_negation(tmp_path, prefix):
    _, log, call, _, _ = linked(tmp_path)
    with pytest.raises(ValueError):
        call("route", **route(call, prefix + TEAM + ("”" if prefix == "“" else "")))
    assert not log


def test_same_model_or_unsupported_strategy_or_external_request_is_blocked(tmp_path):
    _, log, call, start, _ = linked(tmp_path, same=True)
    with pytest.raises(ValueError, match="两名不同"):
        call("route", **route(call))
    with pytest.raises(ValueError):
        start(goal=TEAM, strategy="unknown")
    with pytest.raises(ValueError, match="本机"):
        action_intent.external_guard(TEAM)
    assert not log


def test_missing_cell_kept_and_no_pass_on_absent_submission():
    task = selection_data.prepare(GOAL, TABLE.replace("301", "?"))
    _, _, form = selection_ruling.prepare(
        task, task.options, reviewing=True, other=dict(id=15, answer={})
    )
    assert "R1C2=?" in form["properties"]["quote"]["enum"]
    assert all("通过" not in x for x in form["properties"]["ruling"]["enum"])
    assert not panel.parse('{"quote":"R1C2=?","ruling":"退回｜乙","ruling":"暂缓｜甲"}', form)
