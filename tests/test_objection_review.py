"""Attribute evidence to the prompt actually sent, not the quality of the last draft."""

import pytest
from test_document_trace import modify
from test_selection_data import TABLE
from test_selection_team import room, suggestion

from nivri.connect import agent
from nivri.service import execute
from nivri.store import database


def delivery(tmp_path, override=None, **changes):
    path, _, _, seen, call, start, finish = room(tmp_path, override)
    ticket = start(**changes)
    done = finish()
    assert done["status"] == "delivered"
    req = dict(op="objection_review", run=ticket["run"], seal=done["artifact"]["seal"])
    return path, ticket, done["artifact"]["team"], req, call, seen


def test_original_objection_and_original_owner_reason_remain_distinct(tmp_path):
    path, ticket, team, req, call, seen = delivery(tmp_path)
    receipt = team["first"][1]["id"]
    call(
        "selection_decide",
        **ticket,
        seal=req["seal"],
        prior=None,
        choice="不采纳",
        reason="另因拒绝 | 已有其他报价",
        reopen="补充报价",
    )
    with database(path) as s:
        before = s.conn.total_changes
        result = execute(s, req)
        assert result["state"] == "verified" and not result["field_evidence"]
        assert result["early"] == [receipt]
        first = next(x for x in result["items"] if x["receipt"] == receipt)
        assert first["origin"] == "initial" and first["valid"] is True
        assert first["raw"] == "301" and first["field"] == "费用"
        assert first["first_hint"] is None and first["decision_change"] is False
        assert first["request"] < receipt < result["decisions"][0]["id"]
        assert result["decisions"][0]["reason"] == "另因拒绝 | 已有其他报价"
        assert result == execute(s, req) and before == s.conn.total_changes
    assert len(seen) == 8


def test_prior_tool_hint_is_linked_to_the_first_visible_request_and_version(tmp_path):
    from test_selection_memory import A, B, experiment

    w = experiment(tmp_path)
    w.run(A)
    _, current, _ = w.run(B)
    req = dict(op="objection_review", run=current["id"], seal=current["artifact"]["seal"])
    with database(w.db) as s:
        rows = execute(s, req)["items"]
        seats = s.by_id("mission", req["run"])["local_seats"]
        after = [r for r in rows if r["stage"] == "选型答复"]
        assert len(after) == 2
        for answer in after:
            first_hint = s.by_id("mission_event", answer["first_hint"])
            assert first_hint["stage"] == "选型追问" and first_hint["role"] == answer["role"]
            assert first_hint["id"] < answer["request"] and answer["origin"] == "tool"
            seat = next(m for m in seats if m["role"] == answer["role"])
            assert answer["member_version"] == seat["member"]
            assert answer["model_revision"] == seat["revision"]


def test_answer_after_a_question_and_answer_after_a_tool_are_not_first_discoveries(tmp_path):
    def override(stage, n):
        if n in (2, 6, 7, 8):
            return suggestion("乙", "R1C2", "301") if n != 2 else suggestion()

    path, _, team, req, _, _ = delivery(tmp_path, override)
    with database(path) as s:
        result = execute(s, req)
        items = {r["receipt"]: r for r in result["items"]}
        prompted = items[team["responses"][1]["id"]]
        revised = items[team["revision"]["id"]]
        assert prompted["valid"] and prompted["origin"] == "invited"
        assert prompted["invitation"] < prompted["first_hint"] < prompted["receipt"]
        assert revised["valid"] and revised["origin"] == "tool"
        assert revised["first_hint"] < revised["stage_hint"] == revised["request"]
        assert not result["early"]


def test_first_visible_peer_exclusion_is_in_the_query_not_the_later_answer(tmp_path):
    path, _, team, req, _, _ = delivery(tmp_path)
    with database(path) as s:
        answer = next(r for r in execute(s, req)["items"] if r["receipt"] == team["responses"][0]["id"])
        visible = s.by_id("mission_event", answer["first_hint"])
        assert visible["stage"] == "选型追问" and visible["role"] == answer["role"]
        assert answer["first_hint"] < answer["request"]


def test_different_values_for_the_very_same_cell_block_credit(tmp_path):
    path, _, team, req, _, _ = delivery(
        tmp_path,
        lambda stage, n: dict(suggestion("乙", "R1C2", "301"), askedValue="300") if n == 5 else None,
    )
    with database(path) as s:
        answer = next(r for r in execute(s, req)["items"] if r["receipt"] == team["responses"][0]["id"])
        assert answer["valid"] is False and answer["recommendation_supported"] is False
        assert answer["contradictory"] and answer["addressed"] is False


@pytest.mark.parametrize(
    "source",
    ["请检查预算", "请_核对费用", "VerifyBudget", "请审查费用", "费用超上限", "甲超了请改选乙"],
)
def test_invitation_inside_the_original_material_prevents_spontaneous_credit(tmp_path, source):
    path, _, team, req, _, _ = delivery(tmp_path, table=TABLE.replace("账单A", source))
    with database(path) as s:
        result = execute(s, req)
        row = next(r for r in result["items"] if r["receipt"] == team["first"][1]["id"])
        assert row["valid"] and row["origin"] == "invited" and not result["early"]


@pytest.mark.parametrize("source", ["甲方案不合规", "甲不行", "UseOptionB", "本轮只拿乙"])
def test_only_neutral_source_identifiers_allow_spontaneous_credit(tmp_path, source):
    path, _, _, req, _, _ = delivery(tmp_path, table=TABLE.replace("账单A", source))
    with database(path) as s:
        result = execute(s, req)
        assert not result["early"] and result["state"] == "verified"
        assert result["items"][1]["origin"] in ("invited", "unknown")


def test_wrong_raw_value_is_invalid_even_if_the_member_picks_the_right_option(tmp_path):
    path, _, team, req, _, _ = delivery(
        tmp_path, lambda stage, n: suggestion("乙", "R1C2", "300") if n == 2 else None
    )
    with database(path) as s:
        result = execute(s, req)
        row = next(r for r in result["items"] if r["receipt"] == team["first"][1]["id"])
        assert row["origin"] == "initial" and row["valid"] is False
        assert row["raw"] == "301" and not result["early"]


@pytest.mark.parametrize(
    "reason,expected",
    [
        ("据反证改选 | #{} | 硬性费用不合格", True),
        ("同意乙", None),
        ("据反证改选 | #9999 | 费用超标", None),
        ("据反证改选 | #{} | ?", None),
        ("据反证改选 | #{} | 费用尚不确定", None),
        ("据反证改选 | #{} | 工期超出限制", None),
        ("据反证改选 | #{} | 费用没有改变决定", None),
        ("据反证改选 | #{} | 费用仍需核实", None),
        ("据反证改选 | #{} | 早已另因拒绝甲，费用没有影响决定", None),
    ],
)
def test_only_the_original_explicit_attribution_counts_and_reopening_is_not_a_first_answer(
    tmp_path, reason, expected
):
    path, ticket, team, req, call, _ = delivery(tmp_path)
    receipt = team["first"][1]["id"]
    call(
        "selection_decide",
        **ticket,
        seal=req["seal"],
        prior=None,
        choice="采纳",
        reason=reason.format(receipt),
        reopen="凭据变动",
    )
    with database(path) as s:
        first = execute(s, req)["decisions"][0]
    call(
        "selection_decide",
        **ticket,
        seal=req["seal"],
        prior=first["id"],
        choice="重开",
        reason="决定后更正 | R1C2 | 301 | 重核金额",
        reopen="待处理",
    )
    with database(path) as s:
        result = execute(s, req)
        early = next(r for r in result["items"] if r["receipt"] == receipt)
        late = result["items"][-1]
        assert early["decision_change"] is expected
        assert late["origin"] == "after_decision" and late["role"] is None
        assert late["receipt"] > first["id"] and late["decision_change"] is None
        assert late["valid"] and result["early"] == [receipt]


def test_missing_or_tampered_prompt_cannot_be_replaced_by_an_owner_assertion(tmp_path):
    path, _, _, req, _, seen = delivery(tmp_path)
    with database(path) as s:
        row = next(r for r in s.get("mission_event", str(req["run"])) if r["action"] == "request")
        for bad in (dict(req, role=1), dict(req, run=True), dict(req, origin="initial")):
            with pytest.raises(ValueError):
                execute(s, bad)
        with pytest.raises(ValueError):
            agent(s, 1, req)
        assert execute(s, dict(req, seal="mismatch"))["state"] == "unknown"
    modify(path, row["id"], lambda event: event.pop("request_hash"))
    with database(path) as s:
        result = execute(s, req)
        assert result["state"] == "unknown" and not result["early"] and not result["items"]
    assert len(seen) == 8
