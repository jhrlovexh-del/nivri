"""Each observed model gets one attempt on each previously unseen local question."""

import json
from threading import Event

import pytest
from test_missions import workspace

from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.provider import ProviderError
from nivri.store import database, encode


def fixture(tmp_path, override=None, same=False):
    path = tmp_path / "personal.db"
    ref = workspace(path, same=same)
    captured = []
    rt = Runtime(None)

    def infer(body, control):
        captured.append(body)
        schema = body["response_format"]["schema"]
        opts = schema["properties"]
        text = encode(dict(amount=opts["amount"]["enum"][0], decision="证据不足"))
        reply = dict(
            reported_model=body["model"],
            finish="stop",
            text=text,
            prompt_tokens=61,
            completion_tokens=19,
        )
        return override(len(captured), body, reply, control) if override else reply

    rt.infer = infer
    board = Missions(rt)

    def call(action="status", **data):
        return board.command(path, dict(op="mission_bench_" + action, **ref, **data))

    return path, ref, board, captured, call


def start(call):
    ready = call("preview")
    assert ready["calls"] == 12 and len(ready["seats"]) == 2
    assert "questions" not in ready and "reference" not in ready
    return call("start", proof=ready["proof"], limit=12)


def finish(board, call, ticket):
    board.thread.join(12)
    assert not board.thread.is_alive() and not board.active and not board.runtime.mission_busy
    return call(**ticket)["current"]


def test_same_input_blind_answer_and_offline_rebuild(tmp_path):
    path, ref, board, bodies, call = fixture(tmp_path)
    assert not call()["current"] and not bodies
    proof = call("preview")["proof"]
    for patch in (
        {"proof": "stale"},
        {"limit": 13},
        {"limit": 11},
        {"with_chatgpt": True},
        {"materials": "extra"},
        {"seed": 1},
    ):
        with pytest.raises(ValueError):
            call("start", **{**dict(proof=proof, limit=12), **patch})
    assert not bodies
    ticket = call("start", proof=proof, limit=12)
    report = finish(board, call, ticket)
    assert report["status"] == "complete" and len(bodies) == 12
    assert len({row["model"] for row in bodies}) == 2
    assert [x["model"] for x in bodies[::2]].count(bodies[0]["model"]) == 3
    for first, second in zip(bodies[::2], bodies[1::2], strict=True):
        assert first["messages"] == second["messages"] and first["model"] != second["model"]
        assert len(first["messages"]) == 2 and "do not silently send" not in str(first)
        assert first["response_format"] == second["response_format"] and first["cache_prompt"] is False
        assert first["max_tokens"] <= 80
        assert len(first["response_format"]["schema"]["properties"]["amount"]["enum"]) == 4
    assert report["cost"]["known_tokens"] == 12 * 80 and report["cost"]["requests"] == 12
    assert report["cost"]["provider_calls"] == 0
    assert len(report["items"]) == 6 and not report["disagreements"]
    assert all(
        x["fields"] == 12 and x["absent"] == 0 and x["incorrect"] >= 4 for x in report["members"]
    )
    assert sorted(x["truth"]["decision"] for x in report["items"]) == sorted(
        ["成立", "不成立", "证据不足"] * 2
    )
    assert report["consensus"]["hits"] == report["members"][0]["hits"]
    assert not report["automatic_switch"]
    assert report["tool"]["hits"] == 12 and report["tool"]["requests"] == 0
    assert call(**ticket)["current"] == report and len(bodies) == 12
    with pytest.raises(ValueError):
        call("start", proof=proof, limit=12)
    with database(path) as s:
        assert not list(s.get("practice")) and not list(s.get("grade")) and not list(s.get("mission"))
    second = finish(board, call, start(call))
    assert not {v["question"] for v in report["items"]}.intersection(
        v["question"] for v in second["items"]
    )
    assert len(bodies) == 24 and second["prior"] == ticket["run"]


def test_no_current_answers_while_other_member_has_not_answered(tmp_path):
    began, waiting = Event(), Event()

    def slow(n, body, reply, control):
        if n == 2:
            began.set()
            assert waiting.wait(8)
        return reply

    path, ref, board, bodies, call = fixture(tmp_path, slow)
    ticket = start(call)
    try:
        assert began.wait(6)
        status = call(**ticket)["current"]
        assert status["status"] == "running" and "items" not in status
        assert not any(
            x in encode(status) for x in ("question", "amount", "decision", "truth", "messages")
        )
        assert board.command(path, dict(op="mission_status", **ref))["busy"]
        with pytest.raises(ValueError):
            start(call)
        board.command(path, dict(op="mission_stop", **ref, **ticket))
    finally:
        waiting.set()
    report = finish(board, call, ticket)
    assert report["status"] == "stopped" and len(bodies) == 2
    assert report["cost"]["requests"] == 2 and report["cost"]["missing_usage"] == 1
    assert sum(r["absent"] for r in report["members"]) == 22
    assert report["consensus"]["absent"] == 12
    assert report["members"][0]["fields"] == 12 and report["members"][1]["fields"] == 12


def test_third_model_cannot_see_the_responses_and_errors_survive(tmp_path):
    def defects(n, body, reply, control):
        if n == 1:
            raise ProviderError("timeout")
        if n == 2:
            return dict(reply, reported_model="wrong")
        if n == 3:
            return dict(reply, text='{"amount":"1","amount":"1","decision":"成立"}')
        if n % 2 == 0:
            return dict(reply, text=reply["text"].replace("证据不足", "成立"))
        return reply

    path, ref, board, bodies, call = fixture(tmp_path, defects)
    report = finish(board, call, start(call))
    assert len(bodies) == 12 and report["status"] == "incomplete"
    assert report["cost"]["failures"] == 3
    assert sum(x["absent"] for x in report["members"]) == 6
    assert report["disagreements"] == 4 and report["consensus"]["absent"] == 12
    assert report["items"][0]["replies"][0]["error"] in ("timeout", "wrong_model")
    assert not report["automatic_switch"]


def test_trial_without_two_separate_model_routes_is_refused(tmp_path):
    _, _, _, bodies, call = fixture(tmp_path, same=True)
    with pytest.raises(ValueError, match="不同"):
        start(call)
    assert not bodies


def test_old_reply_or_forged_metric_is_not_a_new_approval(tmp_path):
    path, ref, board, bodies, call = fixture(tmp_path)
    ticket = start(call)
    final = finish(board, call, ticket)
    assert final["status"] == "complete"
    with database(path) as s:
        first = next(s.get("blind_reply", str(ticket["run"])))
        data = json.loads(
            s.conn.execute("select payload from entries where id=?", (first["id"],)).fetchone()[0]
        )
        data["text"] = "任意改写"
        s.conn.execute("update entries set payload=? where id=?", (encode(data), first["id"]))
    old = call(**ticket)["current"]
    assert old["status"] == "blocked" and "items" not in old and len(bodies) == 12


def test_frozen_answers_are_scored_by_both_rules():
    from nivri import blind_cases as bc

    cases = bc.generate(set())
    assert len(cases) == 6 and len({c["kind"] for c in cases}) == 6
    for case in cases:
        assert bc.solve(case) == bc.reference(case)
        assert bc.solve(case)["amount"] in case["choices"]
        a = dict(case, cutoff=None)
        assert bc.solve(a)["decision"] == "证据不足"
        eq = int(bc.solve(case)["amount"])
        assert bc.solve(dict(case, cutoff=eq, op=">="))["decision"] == "成立"
        assert bc.solve(dict(case, cutoff=eq, op=">"))["decision"] == "不成立"


def test_interrupted_after_reservation_is_charged_and_never_repeated(tmp_path):
    from nivri import store

    waiting = Event()
    began = Event()

    def stop_here(n, body, reply, control):
        if n == 1:
            began.set()
            assert waiting.wait(10)
        return reply

    path, ref, board, captured, call = fixture(tmp_path, stop_here)
    ticket = start(call)
    copy = tmp_path / "copy.db"
    try:
        assert began.wait(8)
        with database(path) as s:
            store.export_file(s, tmp_path / "private.jsonl")
        with database(copy) as s:
            store.restore_file(s, tmp_path / "private.jsonl")
        frozen = Missions(Runtime(None, infer=lambda *args: pytest.fail("never repeat")))

        def read(action, **data):
            return frozen.command(copy, dict(op="mission_bench_" + action, **ref, **data))

        pending = read("status", **ticket)["current"]
        assert pending["status"] == "unclosed" and pending["requests"] == 1 and pending["returned"] == 0
        with pytest.raises(ValueError):
            read("preview")
        read("close", **ticket)
        review = read("status", **ticket)["current"]
        assert review["status"] == "interrupted" and review["cost"]["wall"] is None
        assert review["cost"]["missing_usage"] == 1 and review["cost"]["requests"] == 1
        assert sum(m["absent"] for m in review["members"]) == 24
        with pytest.raises(ValueError):
            read("close", **ticket)
    finally:
        board.command(path, dict(op="mission_stop", **ref, **ticket))
        waiting.set()
        board.thread.join(8)
    assert len(captured) == 1


def test_model_change_while_answering_stops_before_next_seat(tmp_path):
    def change(n, body, reply, control):
        with database(path) as s:
            row = s.last("member", "1")
            values = json.loads(
                s.conn.execute("select payload from entries where id=?", (row["id"],)).fetchone()[0]
            )
            values["name"] = "reassigned"
            s.put("member", "1", **values)
        return reply

    path, ref, board, captured, call = fixture(tmp_path, change)
    report = finish(board, call, start(call))
    assert report["status"] == "stale" and len(captured) == 1
    assert report["consensus"]["absent"] == 12


def test_strict_comparison_counts_overrides_as_omissions_not_wins():
    from nivri import blind_cases as bc

    cases = bc.generate(set())
    answers = []
    for i, c in enumerate(cases):
        reference = bc.reference(c)
        second = dict(reference)
        if i < 2:
            second["decision"] = next(word for word in bc.VERDICTS if word != reference["decision"])
        answers.append([{"answer": reference}, {"answer": second}])
    v = bc.score(cases, answers)
    assert v["members"][0]["whole"] == 6
    assert v["consensus"]["whole"] == 4 and v["disagreements"] == 2
    assert v["change"] == {"hits": -4, "incorrect": 0, "absent": 4, "whole": -2}
    assert not v["automatic_switch"]
