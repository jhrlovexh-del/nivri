"""A length receipt consumes a local call. An unknown request must never be issued again."""

from unittest.mock import patch

import pytest
from test_missions import result, wait
from test_section_editing import FINAL, FIRST, GOAL, actors
from test_section_planning import automatic

from nivri import document_trace, missions
from nivri.engine import Runtime
from nivri.store import database, encode

FRAGMENT = "不完整原件不应该进入下一次的材料"


def interrupted(log, stage="执行", times=1):
    delegate = actors([], again=FIRST)

    def infer(body, control):
        nonlocal times
        assert FRAGMENT not in encode(body)
        name = body["messages"][0]["content"].split("】")[0][1:]
        fields = body["response_format"]["schema"]["properties"]
        if name == "复核":
            fields = fields["逐栏意见"]["properties"]
        log.append(
            (name, tuple(fields), next(iter(fields.values())).get("maxLength"), body["max_tokens"])
        )
        if times and (stage == name or (name == "局部返工" and stage == "执行")):
            times -= 1
            return dict(
                result(body, FRAGMENT, finish="length"),
                prompt_tokens=32,
                completion_tokens=body["max_tokens"],
            )
        return delegate(body, control)

    return infer


@pytest.mark.parametrize("stage", ["执行", "复核"])
def test_acknowledged_truncation_never_yields_prose_or_approval(tmp_path, stage):
    log = []
    board, call, run = automatic(tmp_path, interrupted(log, stage), GOAL, separate=False)
    assert run["status"] == "delivered" and run["artifact"]["text"] == FINAL
    assert run["calls"] == len(log) == 4 and FRAGMENT not in encode(run)
    (truncated,) = [e for e in run["events"] if e.get("finish") == "length"]
    assert truncated["text"] == "" and truncated["completion_tokens"] > 0
    assert truncated["stage"] == stage
    assert any(e.get("source") == truncated["id"] and e["kind"] == "invalid" for e in run["events"])
    assert all(truncated["id"] not in e["parents"] for e in run["events"] if e["kind"] == "assembly")
    first = 0 if stage == "执行" else 2
    assert log[first][2] > log[first + 1][2] > 0
    assert log[first][3] == log[first + 1][3]
    assert len({e["id"] for e in run["events"] if e["kind"] == "decision"}) == 1
    with patch.object(board.runtime, "infer", side_effect=AssertionError):
        assert call()["current"]["artifact"] == run["artifact"]
    with database(tmp_path / "personal.sqlite3") as s:
        r = s.by_id("mission", run["id"])
        events, seats = document_trace.history(s, r, missions.choose)
        bad = next(e for e in events if e.get("finish") == "length")
        bad["text"] = FRAGMENT
        with pytest.raises(ValueError):
            document_trace.play(r, events, seats)


@pytest.mark.parametrize("stage,code", [("执行", "stalled"), ("复核", "section_review")])
def test_two_identical_cutoffs_do_not_form_an_unbounded_loop(tmp_path, stage, code):
    log = []
    _, _, run = automatic(tmp_path, interrupted(log, stage, 2), GOAL, limit=12, separate=False)
    assert run["code"] == code and not run["artifact"]
    assert sum(e.get("finish") == "length" for e in run["events"]) == 2
    assert log[-1][0] in ("复核", "局部返工")
    assert FRAGMENT not in encode(run)


@pytest.mark.parametrize("has_receipt", [True, False])
def test_resume_distinguishes_confirmed_length_from_indeterminate_request(tmp_path, has_receipt):
    _, _, run = automatic(tmp_path, interrupted([]), GOAL, separate=False)
    cut = next(e for e in run["events"] if e.get("finish") == "length")
    key = cut["id"] if has_receipt else cut["request"]
    dest = tmp_path / "prefix.sqlite3"
    with database(tmp_path / "personal.sqlite3") as src, database(dest) as db:
        db.conn.executemany(
            "insert into entries values(?,?,?,?,?)",
            src.conn.execute("select * from entries where id<=? order by id", (key,)),
        )
        project = db.last("project", "team")
    log = []
    board = missions.Missions(Runtime(None, infer=interrupted(log, times=0)))

    def call(op="status", **kw):
        return board.command(dest, dict(op="mission_" + op, key="team", expected=project["id"], **kw))

    state = call()
    assert state["current"]["resumable"] is has_receipt
    if has_receipt:
        call("resume", stamp=state["stamp"], run=run["id"])
        resumed = wait(board, call)
        assert resumed["status"] == "delivered" and resumed["calls"] == 4 and len(log) == 3
        assert log[0][0] == "局部返工" and resumed["artifact"]["text"] == FINAL
    else:
        assert state["current"]["code"] == "unresolved" and not log


def test_explicit_counts_do_not_acquire_a_new_character_limit(tmp_path):
    log = []
    _, _, run = automatic(
        tmp_path, interrupted(log, times=0), GOAL.replace("主持稿", "主持稿，不超过300字")
    )
    assert run["status"] == "delivered"
    assert all(cap is None for stage, _, cap, _ in log if stage == "执行")
