"""A2. A supported answer after help is not an independent test on a fresh table."""

import pytest
from test_document_trace import modify
from test_selection_data import TABLE
from test_selection_learning import override
from test_selection_memory import PAIR, A, B, C, experiment

from nivri import selection_panel as panel
from nivri.connect import agent
from nivri.service import execute
from nivri.store import database

FRESH = C.replace("盲测表", "账单C").replace("测量B", "测量C").replace(",301,", ",320,")


def corrected(tmp_path):
    w = experiment(tmp_path)
    _, first, _ = w.run(A)
    _, told, _ = w.run(B)
    assert told["artifact"]["team"]["crosscheck"]["given"]
    return w, dict(op="recurrence_review", run=told["id"], seal=told["artifact"]["seal"]), first, told


def test_fresh_budget_recurrence_is_measured_per_seat_before_rework(tmp_path):
    w, req, old, told = corrected(tmp_path)
    override(w, panel.INITIAL, dict(pick="乙", cell="R1C2", value="320"))
    _, follow, _ = w.run(FRESH, "mixed")
    calls = len(w.log)
    with database(w.db) as s:
        before = s.conn.total_changes
        result = execute(s, req)
        lead, critic = result["members"]
        assert result["state"] == "verified" and not result["field_evidence"]
        assert result["cause"]["field"] == "费用" and result["cause"]["unit"] == "元"
        assert result["cause"]["required"] == "<=" and result["cause"]["relation"] == ">"
        assert lead["original"] == old["artifact"]["team"]["first"][0]["id"]
        assert lead["assisted"] == told["artifact"]["team"]["responses"][0]["id"]
        assert lead["corrected"] is True and lead["prompt"] < lead["assisted"]
        assert lead["counts"]["opportunities"] == lead["counts"]["recurrences"] == 1
        assert lead["followups"][0]["receipt"] == follow["artifact"]["team"]["first"][0]["id"]
        assert lead["followups"][0]["state"] == "recurrence"
        assert critic["counts"]["recurrences"] == 0 and critic["counts"]["opportunities"] == 1
        assert critic["followups"][0]["state"] == "supported"
        assert result == execute(s, req) and s.conn.total_changes == before
    assert calls == len(w.log)


def test_controls_variants_and_relabels_cannot_pad_the_fresh_denominator(tmp_path):
    w, req, _, _ = corrected(tmp_path)
    _, same, _ = w.run(C, "pass")  # one common source, the same budget values
    hours = TABLE.replace("工期(天)", "工期(小时)").replace(",5,", ",120,").replace(",4,", ",96,")
    _, again, _ = w.run(hours.replace("账单A", "测量D").replace("测量B", "账单D"), "both")
    for judge in (True, False):
        override(w, panel.INITIAL, dict(pick="乙", cell="R2C2", value="300"), judge=judge)
    _, new, _ = w.run(FRESH, "pass")
    with database(w.db) as s:
        for member in execute(s, req)["members"]:
            rows = member["followups"]
            assert [r["run"] for r in rows] == [same["id"], again["id"], new["id"]]
            assert [r["family"] for r in rows] == ["variant", "repeat", "fresh"]
            assert member["counts"]["opportunities"] == 1 and member["counts"]["recurrences"] == 0
            assert rows[1]["state"] == "recurrence"


def test_time_constraint_and_a_changed_operator_do_not_offset_or_repeat_a_budget_error(tmp_path):
    w, req, _, _ = corrected(tmp_path)
    goal = PAIR.replace("费用不超过300元且", "")
    _, ticket = w.preview(FRESH, goal)
    w.cmd("start", **ticket, delivery="auto")
    w.finish()
    _, ticket = w.preview(
        FRESH.replace("320", "321").replace("C", "D"), PAIR.replace("费用不超过300元", "费用小于301元")
    )
    w.cmd("start", **ticket, delivery="auto")
    w.finish()
    with database(w.db) as s:
        for member in execute(s, req)["members"]:
            assert [r["state"] for r in member["followups"]] == ["other", "other"]
            assert member["counts"]["opportunities"] == 0


def test_an_unrelated_wrong_choice_in_the_same_task_is_not_a_budget_recurrence(tmp_path):
    w, req, _, _ = corrected(tmp_path)
    override(w, panel.INITIAL, dict(pick="丙", cell="R3C3", value="85"))
    w.run(FRESH.replace(",4,275", ",7,275"))
    with database(w.db) as s:
        lead, critic = execute(s, req)["members"]
        assert lead["counts"]["recurrences"] == 1
        assert critic["followups"][0]["state"] == "other"
        assert critic["counts"]["opportunities"] == 0


def test_rejecting_an_all_compliant_table_is_a_separate_false_exclusion(tmp_path):
    w, req, _, _ = corrected(tmp_path)
    override(w, panel.INITIAL, dict(pick="甲", cell="R1C2", value="299"), judge=False)
    override(w, panel.INITIAL, dict(pick="均不满足", cell="R1C2", value="299"))
    w.run(FRESH.replace("320", "299"))
    with database(w.db) as s:
        lead, critic = execute(s, req)["members"]
        assert lead["counts"]["controls"] == critic["counts"]["controls"] == 1
        assert critic["counts"]["false_exclusions"] == 1 and lead["counts"]["false_exclusions"] == 0
        assert critic["counts"]["opportunities"] == lead["counts"]["opportunities"] == 0


def test_unusable_first_replies_are_not_replaced_by_good_rework(tmp_path):
    w, req, _, _ = corrected(tmp_path)
    w.run(FRESH, "empty")
    with database(w.db) as s:
        for member in execute(s, req)["members"]:
            assert member["counts"]["unknown"] == 1 and not member["counts"]["opportunities"]


def test_irrelevant_or_missing_reminders_cannot_be_relabelled_as_a_correction(tmp_path):
    w, req, old, told = corrected(tmp_path)
    with database(w.db) as s:
        assert execute(s, dict(req, run=old["id"], seal=old["artifact"]["seal"]))["state"] == "unknown"
        assert execute(s, dict(req, seal="other"))["state"] == "unknown"
        for bad in (dict(req, run=True), dict(req, member=1), dict(req, followups=[])):
            with pytest.raises(ValueError):
                execute(s, bad)
        with pytest.raises(ValueError):
            agent(s, 1, req)
        prompt = execute(s, req)["members"][0]["prompt"]
    modify(w.db, prompt, lambda row: row.pop("request_hash"))
    with database(w.db) as s:
        assert execute(s, req)["state"] == "unknown"


def test_changed_member_and_interruption_are_retained_without_awarding_a_score(tmp_path):
    w, req, _, _ = corrected(tmp_path)
    with database(w.db) as s:
        original = s.by_id("mission", req["run"])
        payload = {k: v for k, v in original.items() if k not in ("id", "key", "at")}
        payload.update(table=FRESH)
        first = s.put("mission", original["key"], **payload)
        s.put("mission_end", str(first["id"]), status="stopped")
        payload["local_seats"][0]["revision"] = "new-revision"
        s.put("mission", original["key"], **payload)
        result = execute(s, req)
        assert result["improvement"] == "unknown"
        for member in result["members"]:
            assert [r["state"] for r in member["followups"]] == ["interrupted", "different_panel"]
            assert member["counts"]["interrupted"] == 1 and not member["counts"]["opportunities"]


def test_shared_operator_only_is_not_evidence_of_delivered_same_cause_correction(tmp_path):
    w = experiment(tmp_path)
    w.run(A)
    # The two members now violate only the deadline. Both constraints use <=.
    _, told, _ = w.run(B.replace(",5,301", ",7,270"))
    check = told["artifact"]["team"]["crosscheck"]
    assert check["given"] and check["evidence"]["field"] == "工期"
    for text in (told["artifact"]["text"], " ".join(told["selection"]["crosscheck"])):
        assert "比较符号都是「<=」" in text and "不能据此认定同因" in text
        assert "同类硬条件" not in text and "7天 > 5天" in text
    with database(w.db) as s:
        result = execute(s, dict(op="recurrence_review", run=told["id"], seal=told["artifact"]["seal"]))
        assert result["state"] == "unknown" and not result["members"]


@pytest.mark.parametrize("cell,value", [("R3C1", "7"), ("R2C3", "95")])
def test_a_correct_pick_supported_only_by_another_field_cannot_offset_a_budget_failure(
    tmp_path, cell, value
):
    w, req, _, _ = corrected(tmp_path)
    override(w, panel.INITIAL, dict(pick="乙", cell=cell, value=value))
    w.run(FRESH.replace(",4,275", ",7,275"))
    with database(w.db) as s:
        lead, critic = execute(s, req)["members"]
        assert lead["counts"]["recurrences"] == 1
        assert critic["counts"]["opportunities"] == 0 and critic["counts"]["unknown"] == 1


@pytest.mark.parametrize("other", ["7", "?"])
def test_noncompliant_or_unknown_deadline_is_not_an_all_clear_control(tmp_path, other):
    w, req, _, _ = corrected(tmp_path)
    override(w, panel.INITIAL, dict(pick="均不满足", cell="R1C2", value="299"))
    w.run(FRESH.replace("320", "299").replace(",4,275", f",{other},275"))
    with database(w.db) as s:
        for member in execute(s, req)["members"]:
            assert member["counts"]["controls"] == member["counts"]["false_exclusions"] == 0


def test_help_on_another_field_does_not_validate_a_correction(tmp_path):
    w = experiment(tmp_path)
    w.run(A)
    override(w, panel.QUERY, dict(cell="R1C1", angle="约束"))
    override(w, panel.ANSWER, dict(pick="乙", cell="R2C3", value="95", askedValue="5"), judge=False)
    _, told, _ = w.run(B)
    with database(w.db) as s:
        result = execute(s, dict(op="recurrence_review", run=told["id"], seal=told["artifact"]["seal"]))
        assert result["members"][0]["corrected"] is not True
