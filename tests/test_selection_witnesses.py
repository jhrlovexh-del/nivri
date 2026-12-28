"""New document evidence after a cross-question, never a rewritten blind reply."""

import pytest
from test_document_trace import modify
from test_selection_data import GOAL, TABLE
from test_selection_team import room, suggestion

from nivri import selection_constraints as constraint
from nivri import selection_data as data
from nivri import selection_panel as panel
from nivri import selection_witnesses as tools
from nivri.store import database, encode


def exercise(
    tmp_path,
    *,
    wrong=(5,),
    fix="R1C2=301",
    verdict="通过｜乙｜R2C3=95",
    proposal="乙｜R2C3=95",
    table=TABLE,
    backed=False,
    malformed=False,
):
    def override(stage, n):
        if stage == panel.ANSWER and n in wrong:
            if malformed:
                return {"bad": True}
            value = suggestion() if n == 6 or backed else suggestion("甲", "R1C3", "98")
            return dict(**value, askedValue="300")

    db, _, board, seen, cmd, start, finish = room(tmp_path, override=override)
    old = board.runtime.infer

    def infer(body, control):
        stage = body["messages"][0]["content"].split("】")[0][1:]
        if stage not in (panel.REWORK, panel.REVIEW):
            return old(body, control)
        seen.append((stage, body))
        fields = body["response_format"]["schema"]["properties"]
        review = stage == panel.REVIEW
        if "quote" in fields:
            row = (
                dict(ruling="通过｜乙", quote="R2C3=95") if review else dict(pick="乙", quote="R2C3=95")
            )
        else:
            row = dict(ruling=verdict) if review else dict(proposal=proposal)
        if "correction" in fields and fix is not None:
            row["correction"] = fix
        return dict(
            finish="stop",
            reported_model=body["model"],
            text=encode(row),
            prompt_tokens=42,
            completion_tokens=31,
        )

    board.runtime.infer = infer
    token = start(strategy="witnessed", table=table)
    result = finish()
    assert result["status"] == "delivered" and result["id"] == token["run"], result.get("reason")
    return db, cmd, result, seen


@pytest.mark.parametrize("wrong", [(5,), (6,), (5, 6)])
def test_only_author_gets_one_correction_while_strict_check_keeps_original(tmp_path, wrong):
    db, cmd, result, seen = exercise(tmp_path, wrong=wrong)
    team = result["artifact"]["team"]
    assert len(seen) == 8 and team["approved"] and not team["unanswered"]
    assert team["original_unanswered"] == len(wrong)
    assert len(team["witnesses"]) == len(wrong)
    assert sum(not r["addressed"] for r in team["responses"]) == len(wrong)
    for i, (_, body) in enumerate(seen, 1):
        form = body["response_format"]["schema"]
        needs = i - 2 in wrong
        assert ("correction" in form["required"]) == needs
        assert ("程序查表" in encode(body["messages"])) == needs
        if needs:
            assert form["properties"]["correction"]["enum"] == [
                "R1C2=301",
                "R2C2=300",
                "R3C2=260",
                tools.DECLINE,
            ]
    assert all(r["corrected"] and r["matches"] == ["R2C2"] for r in team["witnesses"])
    assert all(
        r["original"] == "301" and r["given"] == "300" and r["source"] == "账单A"
        for r in team["witnesses"]
    )
    shadow = result["pairing"]["comparison"]
    assert not shadow["strict"] and len(shadow["open_questions"]) == len(wrong)
    assert "提示下已更正" in result["artifact"]["text"]
    assert cmd()["current"]["artifact"] == result["artifact"] and len(seen) == 8
    with database(db) as s:
        run = s.by_id("mission", result["id"])
        assert run["witness"] == run["pairing"]["witness"] == tools.VERSION
        event = s.by_id("mission_event", team["lookup"])
        assert event["action"] == "selection_lookup"
        assert all(r["response"] < event["id"] < r["amendment"] for r in team["witnesses"])


@pytest.mark.parametrize("fix", ["R2C2=300", "R3C2=260", "保留异议", "R2C2=301", "R1C1=5", None])
def test_looking_it_up_or_selecting_a_different_row_is_not_a_member_answer(tmp_path, fix):
    _, _, result, seen = exercise(tmp_path, fix=fix)
    team = result["artifact"]["team"]
    assert team["unanswered"] == 1 and not team["approved"]
    assert not team["witnesses"][0]["corrected"] and len(seen) == 8
    assert "仍未解决" in result["artifact"]["text"]


def test_correct_proposal_cannot_skip_a_bad_reply(tmp_path):
    _, _, result, seen = exercise(tmp_path, backed=True)
    team = result["artifact"]["team"]
    assert team["responses"][0]["grounded"] and not team["responses"][0]["addressed"]
    assert team["revision"]["amendment"]["corrected"] and team["approved"] and len(seen) == 8


def test_no_valid_response_no_program_substitution(tmp_path):
    _, _, result, seen = exercise(tmp_path, malformed=True)
    team = result["artifact"]["team"]
    assert not team["witnesses"][0]["can_correct"] and not team["approved"]
    assert team["unanswered"] == 1 and not any("correction" in encode(b) for _, b in seen)


def test_no_false_missing_evidence_or_forced_approval(tmp_path):
    _, _, result, seen = exercise(
        tmp_path, wrong=(), proposal="待补证｜R1C2=301", verdict="通过｜待补证｜R1C2=301"
    )
    assert not result["artifact"]["team"]["approved"]
    for _, body in seen[-2:]:
        props = body["response_format"]["schema"]["properties"]
        assert "待补证" not in encode(props)
    assert "暂缓" in encode(props) and "退回" in encode(props)


def test_no_missing_marker_can_override_a_real_value_and_conflicts_list_their_sources():
    task = data.prepare(GOAL, TABLE + "\n乙,另表,5,?,95")
    assert not tools.gaps(task)
    raw = TABLE.replace("5,300", "?,300") + "\n丙,另表,4,269,88\n丙,第三表,4,?,88"
    task = data.prepare(GOAL, raw)
    gaps = tools.gaps(task)
    assert set(gaps) == {"R2C1", "R3C2", "R4C2"}
    assert "没有提供原值" in gaps["R2C1"]
    assert "冲突" in gaps["R3C2"] and "另表=269" in gaps["R4C2"]
    sheet = constraint.check(task, data.certified(task), dict(id=1, answer=dict(pick="甲")))
    _, _, form = constraint.prepare(task, sheet, reviewing=False, other=None, gaps=gaps)
    options = form["properties"]["proposal"]["enum"]
    assert {k for k in options if k.startswith("待补证")} == {
        "待补证｜R2C1=?",
        "待补证｜R3C2=260",
        "待补证｜R4C2=269",
    }


@pytest.mark.parametrize("important", [True, False])
def test_only_a_material_gap_can_pass(tmp_path, important):
    raw = TABLE.replace("5,300", "?,300") if important else TABLE.replace("4,260", "?,260")
    quote = "R2C1=?" if important else "R3C1=?"
    _, _, result, _ = exercise(
        tmp_path, wrong=(), table=raw, proposal="待补证｜" + quote, verdict="通过｜待补证｜" + quote
    )
    team = result["artifact"]["team"]
    assert team["approved"] is important
    assert "没有提供原值" in team["revision"]["gap"]


@pytest.mark.parametrize("part", ["field", "source", "role", "order", "amendment", "pair"])
def test_tampering_rejected_without_reasking(tmp_path, part):
    db, cmd, result, seen = exercise(tmp_path)
    team = result["artifact"]["team"]
    if part == "order":
        modify(db, team["lookup"], lambda x: x.update(parents=[]))
    elif part == "amendment":
        modify(
            db,
            team["revision"]["id"],
            lambda x: x.update(text=encode({"proposal": "乙｜R2C3=95", "correction": "R2C2=300"})),
        )
    elif part == "pair":
        modify(db, result["id"], lambda x: x["pairing"].update(witness="substitute"))
    else:
        modify(db, team["lookup"], lambda x: x["checks"][0].update({part: "other"}))
    after = cmd()["current"]
    assert after["status"] == "blocked" and not after["artifact"] and len(seen) == 8
