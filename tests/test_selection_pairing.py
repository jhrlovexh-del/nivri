"""Compare the same raw answers without hiding a failure or buying another answer."""

from threading import Event

import pytest
from test_document_trace import modify
from test_selection_data import GOAL
from test_selection_team import room, suggestion

from nivri import pairing_audit, selection_pairing
from nivri import selection_panel as panel
from nivri.store import database, digest, encode


def test_comparison_is_chosen_before_the_first_request_and_bound_to_delivery(tmp_path):
    arrived, release = Event(), Event()

    def pause(_, n):
        if n == 1:
            arrived.set()
            assert release.wait(12)

    path, _, _, calls, call, start, finish = room(tmp_path, pause)
    run = start()
    try:
        assert arrived.wait(12)
        with database(path) as s:
            source = s.by_id("mission", run["run"])
            commitment = source["pairing"]
            events = list(s.get("mission_event", str(run["run"])))
        assert events[0]["input_hash"] == digest(source)
        assert commitment["roles"] == [source["lead"], source["reviewer"]]
        assert commitment["limit"] == 8 and len(calls) == 1
        assert "comparison" not in call()["current"]["pairing"]
        for token in ("alternative", commitment["reference"], commitment["crew"], "lead_final"):
            assert token not in encode(calls[0])
    finally:
        release.set()
    done = finish()
    report = done["pairing"]
    assert report["commitment"] == digest(commitment)
    assert report["zero"] == {"decision": "乙", "calls": 0}
    assert report["proof"] == digest({k: v for k, v in report.items() if k != "proof"})
    counts = report["effort"]
    assert counts["requests"] == counts["replies"] == len(calls) == 8
    assert counts["missing"] == [] and counts["reworks"] == 1
    assert counts["prompt_tokens"] == 8 * 48 and counts["completion_tokens"] == 8 * 36
    assert counts["human_seconds"] is counts["money"] is None
    other = report["comparison"]
    assert not other["initial"][0]["supported"] and other["final"]["supported"]
    assert other["early"] == [other["initial"][1]["receipt"]]
    assert report["official"] and other["strict"] and not report["changed"]
    assert not done["decisions"] and report == call(**run)["current"]["pairing"]
    item = tmp_path / "review.json"
    item.write_text(encode(report), encoding="utf8")
    result = pairing_audit.project(path, "team", item)
    assert result["attempts"] == result["planned_pairs"] == 1 and result["download_matches"]
    assert result["known_requests"] == 8 and result["new_requests"] == 0
    for altered in (
        dict(report, official=False),
        dict(report, run=1024),
        dict(report, effort={"money": 0}),
    ):
        item.write_text(encode(altered), encoding="utf8")
        with pytest.raises(ValueError):
            pairing_audit.project(path, "team", item)
    assert len(calls) == 8 and not call()["current"]["decisions"]


def test_official_and_shadow_can_disagree_without_altering_the_member_output(tmp_path):
    def no_early(stage, n):
        if stage == panel.INITIAL:
            return suggestion()

    path, _, _, calls, _, start, finish = room(tmp_path, no_early)
    start()
    current = finish()
    compared = current["pairing"]
    assert current["status"] == "delivered" and current["artifact"]["team"]["approved"]
    assert compared["official"] and compared["changed"]
    shadow = compared["comparison"]
    assert not shadow["strict"] and not shadow["early"] and len(shadow["reasons"]) == 1
    assert "初选" in shadow["reasons"][0]
    assert all("首答无人" not in encode(body) for _, body in calls)
    assert pairing_audit.project(path, "team")["rows"] == [compared]


def test_correct_reviewer_approving_a_wrong_proposal_is_a_missed_review(tmp_path):
    def wrong(stage, n):
        if stage in (panel.INITIAL, panel.ANSWER, panel.REWORK):
            return suggestion("甲", "R1C3", "98")

    *_, start, finish = room(tmp_path, wrong)
    start()
    result = finish()
    pair = result["pairing"]
    assert pair["comparison"]["reviewer"]["supported"]
    assert pair["comparison"]["misapproval"]
    assert "复核人自己答对" in pair["finding"] and not pair["official"]
    assert not pair["comparison"]["final"]["correct"]
    assert result["artifact"]["team"]["reason"] == "veto"


@pytest.mark.parametrize("which", ["time", "tokens", "plan"])
def test_changed_measurement_or_comparison_conditions_break_the_original_seal(tmp_path, which):
    path, _, _, seen, call, start, finish = room(tmp_path)
    ticket = start()
    old = finish()
    response = next(e for e in old["events"] if e["kind"] == "response")
    if which == "plan":
        modify(path, ticket["run"], lambda r: r["pairing"].update(limit=7))
    else:
        field = "seconds" if which == "time" else "prompt_tokens"
        modify(path, response["id"], lambda e: e.update({field: e[field] + 1}))
    new = call()["current"]
    assert new["status"] == "blocked" and not new["artifact"]
    assert "comparison" not in new["pairing"] and "proof" not in new["pairing"]
    assert len(seen) == 8


def test_an_interrupted_pair_charges_unknown_cost_but_leaks_no_first_position(tmp_path):
    arrived, release = Event(), Event()

    def pause(stage, n):
        if n == 2:
            arrived.set()
            assert release.wait(12)

    path, _, _, calls, call, start, finish = room(tmp_path, pause)
    run = start()
    try:
        assert arrived.wait(12)
        pair = call()["current"]["pairing"]
        assert "R1C3" not in encode(pair) and "pick" not in encode(pair)
        assert "zero" not in pair and "proof" not in pair
        assert pairing_audit.project(path, "team")["statuses"] == {"unclosed": 1}
        call("stop", **run)
    finally:
        release.set()
    current = finish()
    costs = current["pairing"]["effort"]
    assert costs["requests"] == len(calls) == 2 and costs["replies"] == 1
    assert len(costs["missing"]) == 1 and costs["prompt_tokens"] is None
    audit = pairing_audit.project(path, "team")
    assert audit["statuses"] == {"blocked": 1} and audit["unanswered"] == 1
    assert audit["planned_pairs"] == 0 and audit["known_requests"] == 2


def test_agreement_short_circuit_and_infeasible_all_remain_in_denominator(tmp_path):
    def agree(stage, n):
        return suggestion()

    path, _, _, calls, _, start, finish = room(tmp_path, agree)
    start(goal=GOAL.split("。")[0])
    first = finish()
    assert first["pairing"]["comparison"]["strict"] and first["calls"] == 3
    start(goal="选出工期小于2天且费用最低的方案")
    last = finish()
    assert last["pairing"]["zero"]["decision"] == "均不满足" and not last["calls"]
    assert "comparison" not in last["pairing"]
    all_runs = pairing_audit.project(path, "team")
    assert all_runs["attempts"] == 2 and all_runs["planned_pairs"] == 1
    assert all_runs["known_requests"] == len(calls) == 3


def test_usage_is_not_zero_if_a_local_model_omits_counts():
    f = dict(stage=panel.INITIAL, model="local", part=1, role=1)
    requests = [
        dict(f, action="request", id=1),
        dict(f, action="response", id=2, request=1, seconds=0.123),
    ]
    counts = selection_pairing.effort(requests, 8)
    assert counts["reply_ms"] == 123 and counts["prompt_tokens"] is counts["completion_tokens"] is None
    with pytest.raises(ValueError):
        selection_pairing.effort([*requests, requests[1]], 8)
