"""Exercise actual Mission threads and persistent events with strictly local scripted replies."""

import threading

import pytest
from test_group_discovery import GOAL, TABLE, decide, design
from test_group_trials import AUTHOR, CRITIC, RAW, propose, room, sign, source
from test_group_trials import GOAL as NAMED

from nivri import group_team, group_trials, lab_flow, missions, portable, provider
from nivri.store import database, encode


@pytest.mark.parametrize("named", [False, True])
@pytest.mark.parametrize("fast", [1, 2])
def test_both_independent_requests_are_live_before_either_reply_and_join_by_role(
    tmp_path, monkeypatch, named, fast
):
    path, ref, board, _, call, _, finish = room(tmp_path)
    source(path, ref, RAW if named else TABLE)
    plan, cmd = propose(call, NAMED if named else GOAL)
    assert plan["limit"] == 4
    both = threading.Barrier(2, timeout=6)
    committed = threading.Event()
    sent = {}
    captured = []
    event = missions.Run.event

    def observe(run, kind, **payload):
        receipt = event(run, kind, **payload)
        if kind == "response" and payload["stage"] == group_trials.BLIND and payload["part"] == fast:
            committed.set()
        return receipt

    monkeypatch.setattr(missions.Run, "event", observe)

    def infer(body, control):
        model = body["model"]
        assert model in ("local-18111", "local-18113")
        part = 1 if model == "local-18111" else 2
        stage = body["messages"][0]["content"].split("】")[0][1:]
        captured.append((stage, part))
        if stage == group_trials.BLIND:
            assert part not in sent
            sent[part] = body["messages"]
            both.wait()
            if part != fast:
                assert committed.wait(6)
            reply = [AUTHOR, CRITIC][part - 1] if named else design(body, part - 1)
        else:
            assert stage == group_trials.REVIEW and part == 2 and committed.is_set()
            reply = sign(body) if named else decide(body)
        return dict(text=encode(reply), finish="stop", reported_model=model)

    board.runtime.infer = infer
    call("start", **cmd)
    r = finish()
    assert r["status"] == "delivered" and r["calls"] == 3, (r["code"], captured)
    assert len(sent) == 2 and sent[1] == sent[2] and "7043" not in encode(sent)
    assert len(captured) == 3
    review = r["group_result"]["trials"]
    assert (
        review["review"]["accepted"] and review["author"]["role"] == 1 and review["critic"]["role"] == 3
    )
    with database(path) as s:
        events = list(s.get("mission_event", str(r["id"])))
        blind = [e for e in events if e.get("stage") == group_trials.BLIND]
        assert [e["action"] for e in blind] == ["request", "request", "response", "response"]
        reqs = {e["part"]: e for e in blind[:2]}
        assert reqs[1]["parents"] == reqs[2]["parents"]
        assert [e["part"] for e in blind[2:]] == [fast, 3 - fast]
        for e in blind[2:]:
            assert e["request"] == reqs[e["part"]]["id"]
            assert review["author" if e["part"] == 1 else "critic"]["receipt"] == e["id"]
        assert portable.inventory(s)[-1]["state"] == "delivered"
    assert call()["current"] == r and len(captured) == 3


def test_reviewer_first_when_all_four_slots_are_required(tmp_path, monkeypatch):
    from test_group_discovery import other
    from test_group_trials import trial_room

    path, ref, board, seen, call, _, finish = trial_room(tmp_path, (design, design, other, decide))
    source(path, ref, TABLE)
    _, cmd = propose(call, GOAL, limit=4)
    first_sent = threading.Event()
    ask = lab_flow.Session.ask
    infer = board.runtime.infer

    def delayed(self, role, stage, *args, **kwargs):
        if self.job and role == 1 and stage == group_trials.BLIND:
            assert first_sent.wait(6)
        return ask(self, role, stage, *args, **kwargs)

    def observed(body, control):
        result = infer(body, control)
        if body["model"] == "local-18113":
            first_sent.set()
        return result

    monkeypatch.setattr(lab_flow.Session, "ask", delayed)
    board.runtime.infer = observed
    call("start", **cmd)
    result = finish()
    assert result["status"] == "delivered" and result["calls"] == result["limit"] == 4
    assert [s for s, _ in seen] == [
        group_trials.BLIND,
        group_trials.BLIND,
        group_trials.REVISE,
        group_trials.REVIEW,
    ]
    assert [m["model"] for _, m in seen] == ["local-18113", "local-18111", "local-18111", "local-18113"]
    assert call()["current"] == result and len(seen) == 4


@pytest.mark.parametrize("fault", ["wrong_model", "timeout", "cancelled"])
def test_no_review_or_retry_after_a_failed_or_cancelled_pair(tmp_path, fault):
    path, ref, board, _, call, _, finish = room(tmp_path)
    source(path, ref, TABLE)
    _, cmd = propose(call, GOAL)
    live = threading.Barrier(3, timeout=8)
    controls = []

    def infer(body, control):
        controls.append(control)
        assert group_trials.BLIND in body["messages"][0]["content"]
        live.wait()
        model = body["model"]
        if fault == "cancelled":
            # A reply arriving after cancellation must not become a successful proposal.
            assert control.stopped.wait(8)
        elif fault == "timeout" and model == "local-18111":
            raise provider.ProviderError("timeout")
        elif fault == "wrong_model" and model == "local-18113":
            model = "local-18111"
        return dict(text=encode(design(body)), finish="stop", reported_model=model)

    board.runtime.infer = infer
    ticket = call("start", **cmd)
    live.wait()
    if fault == "cancelled":
        assert call("stop", **ticket)["stopping"]
    result = finish()
    assert result["status"] == "blocked" and result["code"] == fault
    assert result["calls"] == 2 and not result["artifact"] and not result["resumable"]
    with database(path) as s:
        events = list(s.get("mission_event", str(result["id"])))
        requests = {e["id"]: e["part"] for e in events if e["action"] == "request"}
        replies = [e for e in events if e["action"] == "response"]
        assert sorted(requests.values()) == [1, 2]
        assert [requests[r["request"]] for r in replies] == {
            "wrong_model": [1],
            "timeout": [2],
            "cancelled": [],
        }[fault]
        assert not any(e["action"] == "group_decision" for e in events)
        assert len(list(s.get("mission_end", str(result["id"])))) == 1
    assert call()["current"] == result and len(controls) == 2
    if fault == "cancelled":
        assert all(c.stopped.is_set() for c in controls)


def test_invalid_recorded_second_part_blocks_the_missing_first_request(tmp_path):
    from test_group_discovery import launch

    path, _, seen, result = launch(tmp_path)
    with database(path) as s:
        run = s.by_id("mission", result["id"])
        events = group_team.historical(s, run)
    initial = [e for e in events if e["action"] in ("group_plan", "group_hypothesis")]
    ask, reply = [e for e in events if e.get("stage") == group_trials.BLIND and e["part"] == 2]

    class NoSend:
        def reserve(self, n):
            pytest.fail("scheduled work before validating the recorded reviewer's receipt")

    for saved in (
        [dict(ask, request_hash="wrong"), reply],
        [ask, dict(reply, request=ask["id"] + 1)],
        [ask, reply, reply],
        [dict(ask, part=True), reply],
    ):
        with pytest.raises(ValueError):
            group_team.execute(lab_flow.Session(run, initial + saved, NoSend()))
    with pytest.raises(missions.Halt, match="unresolved"):
        group_team.execute(lab_flow.Session(run, initial + [ask], NoSend()))
    assert len(seen) == 3


# Real process boundaries, no access to an owner's project or a model server.
CHILD = """
import sys,os,threading,json
sys.path.insert(0,sys.argv[1])
from nivri.engine import Runtime
from nivri.missions import Run,Missions
from nivri.lab_flow import Session
from nivri.store import encode
from nivri.group_trials import BLIND
path,cut=sys.argv[2:]
job=Missions(Runtime(None))
pause=threading.Event()
both=threading.Barrier(2,timeout=8)
old_ask=Session.ask
def ask(self,role,stage,*args,**kwargs):
    if cut=='one' and stage==BLIND and role==1:
        pause.wait(12)
    return old_ask(self,role,stage,*args,**kwargs)
Session.ask=ask
def infer(body,control):
    if cut!='one':both.wait()
    index=0 if body['model']=='local-18111' else 1
    if index==0 and cut=='unknown':pause.wait(12)
    answer=body['response_format']['schema']['properties']['fault']['enum'][index]
    return dict(text=encode(dict(fault=answer,shape='奇数条')),finish='stop',reported_model=body['model'])
job.runtime.infer=infer
old=Run.event
done=[]
def stop(self,kind,**data):
    receipt=old(self,kind,**data)
    if kind=='response' and data['stage']==BLIND:
        done.append(data['part'])
        if len(done)==(2 if cut=='both' else 1):os._exit(71)
    return receipt
Run.event=stop
job.command(path,json.loads(sys.stdin.buffer.read()))
job.thread.join(20)
raise RuntimeError('missed cut')
"""


@pytest.mark.parametrize("cut", ["one", "unknown", "both"])
def test_crash_after_reviewer_reply_never_duplicate_missing_receipts(tmp_path, cut):
    import subprocess
    import sys
    from pathlib import Path

    def remaining(stage, n):
        if stage == group_trials.BLIND:
            assert seen[-1][1]["model"] == "local-18111" and cut == "one"
            return design(seen[-1][1])
        assert stage == group_trials.REVIEW
        return decide(seen[-1][1])

    path, ref, _, seen, call, _, finish = room(tmp_path, remaining)
    source(path, ref, TABLE)
    _, cmd = propose(call, GOAL)
    p = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            CHILD,
            str(Path(__file__).resolve().parents[1]),
            str(path),
            cut,
        ],
        input=encode(dict(op="mission_start", **ref, **cmd)).encode(),
        cwd=tmp_path,
        check=False,
        timeout=31,
    )
    assert p.returncode == 71
    view = call()
    prior = view["current"]
    assert prior["status"] == "interrupted" and not seen
    assert prior["calls"] == (1 if cut == "one" else 2)
    responses = [e for e in prior["events"] if e["action"] == "response"]
    assert len(responses) == (2 if cut == "both" else 1) and all(
        e["sealed"] and not e["text"] for e in responses
    )
    resume = dict(stamp=view["stamp"], run=prior["id"])
    if cut == "unknown":
        assert prior["code"] == "unresolved" and not prior["resumable"]
        with pytest.raises(ValueError, match="禁止重发"):
            call("resume", **resume)
        assert not seen and not call()["current"]["artifact"]
        return
    assert prior["resumable"]
    call("resume", **resume)
    r = finish()
    assert r["status"] == "delivered" and r["calls"] == 3
    assert [s for s, _ in seen] == ([group_trials.BLIND] if cut == "one" else []) + [
        group_trials.REVIEW
    ]
    with database(path) as s:
        events = list(s.get("mission_event", str(r["id"])))
        assert sorted(e["part"] for e in events if e["action"] == "request") == [1, 2, 4]
        assert len(list(s.get("mission_end", str(r["id"])))) == 1
        assert portable.inventory(s)[-1]["state"] == "delivered"
