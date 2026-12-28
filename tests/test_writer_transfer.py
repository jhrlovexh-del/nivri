"""Correction is temporary, bounded and scoped to the failing contributor, with an independent review."""

from copy import deepcopy

import pytest
from test_document_trace import modify
from test_goal_routing import propose
from test_missions import board_for, result, wait
from test_section_editing import FIRST, GOAL, SECOND, check

from nivri import terminal_audit, writer_transfer
from nivri.store import database, encode

BAD1 = "这次活动会提供一套纸艺制作教程，活动预期非常精彩。"
BAD2 = "参与者旨在体验新式纸艺并慢慢熟悉操作。"
BAD3 = "课程内容涵盖纸艺布置以及制作的基本方法。"
NEXT = GOAL.replace("手工社团", "社区纸艺小组")


def writers(wrong=(), *, direct_ok=True, invalid=None):
    log = []
    defects = iter(wrong)

    def infer(body, control):
        stage = body["messages"][0]["content"].split("】")[0][1:]
        schema = body["response_format"]["schema"]
        entry = dict(stage=stage, port=control.config.port, body=body)
        log.append(entry)
        if stage == "复核":
            return result(body, encode(check()))
        (label,) = schema["required"]
        entry["label"] = label
        text = FIRST if label == "入场" else SECOND
        method = schema["properties"][label]["type"] == "object"
        entry["direct"] = method
        if method:
            quote = "请把橙色名牌贴在左肩" if direct_ok else "请把名牌放在座位上"
            return result(body, encode({label: dict(台词=text, 邀请原文=quote)}))
        if label == "入场":
            text = next(defects, text)
            if invalid and text == invalid:
                return result(body, text, finish="length")
        return result(body, encode({label: text}))

    return log, infer


def send(board, call, goal=GOAL, **changes):
    preview, request = propose(call, goal, limit=7, **changes)
    call("start", **request)
    return preview, wait(board, call)


def shifts(run):
    return [q for q in run["events"] if q["kind"] in ("method_change", "writer_change")]


def previous(tmp_path, *, separate=True):
    log, infer = writers([BAD1, BAD2, BAD2])
    board, call = board_for(tmp_path, infer, separate=separate)
    preview, run = send(board, call, keep_writers=True)
    assert not preview["writers"]["enabled"] and not shifts(run)
    assert run["status"] == "blocked" and run["code"] == "stalled"
    assert not any(r["stage"] == "复核" for r in log)
    return board, call, run


@pytest.mark.parametrize("separate", [True, False])
def test_repeated_same_defect_changes_only_one_step_and_preserves_review(tmp_path, separate):
    log, infer = writers([BAD1, BAD2])
    board, call = board_for(tmp_path, infer, separate=separate)
    preview, run = send(board, call)
    assert preview["writers"]["enabled"] and not preview["writers"]["hint"]
    assert run["status"] == "delivered", run.get("reason")
    assert len(log) == run["calls"] == 5 and run["reworks"] == 2
    (change,) = shifts(run)
    assert change["from_role"] == 1 and change["part"] == 1 and change["rule"] == "voice"
    assert change["kind"] == ("writer_change" if separate else "method_change")
    group = [x for x in log if x.get("label") == "入场"]
    assert [m["port"] for m in group] == [18111, 18111, 18112 if separate else 18111]
    assert group[-1]["direct"] != separate
    assert BAD1 not in encode(group[-1]) and BAD2 not in encode(group[-1])
    assert len([x for x in log if x.get("label") == "实践"]) == 1
    assert log[-1]["stage"] == "复核" and log[-1]["port"] == 18113
    requests = [e for e in run["events"] if e["kind"] == "request" and e.get("part") == 1]
    assert change["id"] in requests[-1]["parents"]
    contributions = next(r["rows"] for r in run["events"] if r["kind"] == "contributions")
    assert contributions[0]["role"] == change["to_role"] == (2 if separate else 1)
    assert run["artifact"]["text"] == "入场：" + FIRST + "\n实践：" + SECOND
    assert call()["current"]["artifact"] == run["artifact"]
    audit = terminal_audit.audit(tmp_path / "personal.sqlite3", [run["id"]])
    assert audit["results"][0]["matched"] and len(log) == 5


@pytest.mark.parametrize("separate", [True, False])
def test_prior_failure_is_applied_before_writing_without_crossing_genre_or_copying_prose(
    tmp_path, separate
):
    board, call, old = previous(tmp_path, separate=separate)
    log, infer = writers()
    board.runtime.infer = infer
    preview, cmd = propose(call, NEXT, limit=7)
    hint = preview["writers"]["hint"]
    assert hint["previous"] == old["id"] and hint["label"] == "入场"
    assert hint["to_role"] == (2 if separate else 1)
    assert (
        hint["receipts"]
        == [e["id"] for e in old["events"] if e["kind"] == "response" and e["part"] == 1][:2]
    )
    for other in (NEXT.replace("主持稿", "短文"), NEXT.replace("入场", "签到")):
        proposal, _ = propose(call, other)
        assert not proposal.get("writers", {}).get("hint")
    assert not log
    call("start", **cmd)
    run = wait(board, call)
    assert run["status"] == "delivered" and len(log) == 3
    assert shifts(run)[0]["previous"] == old["id"]
    assert all(x not in encode(log) for x in (BAD1, BAD2, "手工社团", hint["proof"]))
    assert log[-1]["stage"] == "复核"
    assert not propose(call, NEXT)[0]["writers"]["hint"]
    path = tmp_path / "personal.sqlite3"
    assert terminal_audit.audit(path, [run["id"]])["results"][0]["matched"]
    modify(path, hint["receipts"][0], lambda r: r.update(text="changed"))
    assert call()["current"]["status"] == "blocked"
    with pytest.raises(ValueError):
        terminal_audit.audit(path, [run["id"]])
    assert len(log) == 3


def test_untrusted_preview_or_forged_profile_cannot_change_assignments(tmp_path):
    board, call, _ = previous(tmp_path)
    log, infer = writers()
    board.runtime.infer = infer
    preview, cmd = propose(call, NEXT)
    with pytest.raises(ValueError):
        call("start", **dict(cmd, keep_writers=True))
    with pytest.raises(ValueError):
        call("start", **dict(cmd, writer_policy=preview["writers"]))
    with pytest.raises(ValueError):
        propose(call, NEXT, keep_writers=1)
    with pytest.raises(ValueError):
        propose(call, "帮我写一篇通知", keep_writers=True)
    assert not log
    _, run = send(board, call, NEXT, keep_writers=True)
    assert run["status"] == "delivered" and not shifts(run)
    assert all(not e.get("direct") for e in log)


def test_no_substitution_for_identical_incomplete_or_unrelated_answers(tmp_path):
    for case, wrong in enumerate(([BAD1, BAD1], [BAD1, "非常好"], [BAD1, "limit"])):
        log, infer = writers(wrong, invalid="limit")
        board, call = board_for(tmp_path / str(case), infer)
        _, run = send(board, call)
        assert not shifts(run) and len(log) <= 5
        if case == 0:
            assert run["code"] == "stalled"
            assert not propose(call, NEXT)[0]["writers"]["hint"]
        else:
            assert run["status"] == "delivered"


def test_three_bad_replies_do_not_move_the_review_or_expand_budget(tmp_path):
    log, infer = writers([BAD1, BAD2, BAD3])
    board, call = board_for(tmp_path, infer)
    _, run = send(board, call)
    assert len(shifts(run)) == 1 and run["status"] == "blocked"
    assert run["code"] == "section_failed" and len(log) == 4
    assert not any(c["port"] == 18113 for c in log)
    assert not propose(call, NEXT)[0]["writers"]["hint"]


def test_reassigning_parent_preserves_independent_reviewer_and_child_dependencies(tmp_path):
    log, infer = writers([BAD1, BAD2])
    board, call = board_for(tmp_path, infer)
    goal = GOAL.replace("迎新主持稿", "迎新主持稿，逐段续写")
    _, run = send(board, call, goal)
    assert run["status"] == "delivered" and len(shifts(run)) == 1
    assert "前置成果" in encode(log[-2]) and FIRST in encode(log[-2])
    assert all(x not in encode(log[-2]) for x in (BAD1, BAD2))
    assert log[-1]["port"] == 18113


def test_forged_handover_cannot_be_replayed_as_a_healthy_delivery(tmp_path):
    log, infer = writers([BAD1, BAD2])
    board, call = board_for(tmp_path, infer)
    _, run = send(board, call)
    (transfer,) = shifts(run)
    path = tmp_path / "personal.sqlite3"
    modify(path, transfer["id"], lambda d: d.update(to_role=3))
    checked = call()["current"]
    assert checked["status"] == "blocked" and not checked["artifact"]
    assert len(log) == 5


@pytest.mark.parametrize(
    "quote", ["不在原文里的请大家举手", "大家好", "橙色名牌贴在左肩", " 请把橙色名牌贴在左肩", False]
)
def test_quote_must_belong_to_its_own_original_and_call_for_action(quote):
    raw = encode(dict(入场=dict(台词=FIRST, 邀请原文=quote)))
    assert writer_transfer.speech(raw, ["入场"]) is None


def test_same_model_does_not_count_as_a_different_writer_or_give_the_reviewer_a_pen(tmp_path):
    log, infer = writers([BAD1, BAD2], direct_ok=False)
    board, call = board_for(tmp_path, infer, separate=False)
    _, run = send(board, call)
    assert run["status"] == "blocked" and shifts(run)[0]["kind"] == "method_change"
    assert all(e["port"] != 18113 for e in log)
    with database(tmp_path / "personal.sqlite3") as s:
        assert len(list(s.get("binding"))) == 3 and len(list(s.get("mission"))) == 1


def test_independent_role_and_token_limits_are_not_inferred_from_the_name():
    member = dict(role=1, model="one", port=12001, tokens=640)
    assert not writer_transfer.separate(member, dict(member, role=2, model="ONE", port=12002))
    assert not writer_transfer.separate(member, dict(member, role=2, model="other"))
    assert not writer_transfer.separate(
        member, dict(member, role=2, provider="remote", model="two", port=12002)
    )
    tasks = [dict(index=i, role=i) for i in (1, 2, 3)]
    crew = [dict(member, role=i, port=12000 + i, model=str(i)) for i in (1, 2, 3)]
    before = deepcopy(tasks)
    assert writer_transfer.alternative(tasks, crew, 1, passed={3}) == 3
    assert writer_transfer.alternative(tasks, crew, 1, rejected={2, 3}) is None
    assert before == tasks
