"""The child is a temporary, test-owned Nivri process using scripted local replies."""

import subprocess
import sys
from pathlib import Path

import pytest
from test_selection_team import GOAL, TABLE, panel, room, suggestion

from nivri.store import database, encode

CHILD = """
import json,os,sys,threading
sys.path.insert(0,sys.argv[1])
from nivri.engine import Runtime
from nivri.missions import Missions,Run
from nivri.store import encode
path=sys.argv[2]
msg=json.loads(sys.stdin.buffer.read())
board=Missions(Runtime(None))
def fixture(body,control):
    return dict(finish="stop",reported_model=body["model"],
                text=sys.argv[4] if len(sys.argv)>4 else encode(dict(pick="乙",cell="R2C3",value="95")))
board.runtime.infer=fixture
old=Run.event
def break_after_commit(run,kind,**payload):
    result=old(run,kind,**payload)
    if kind==sys.argv[3]:os._exit(71)
    return result
Run.event=break_after_commit
board.command(path,msg)
board.thread.join()
raise RuntimeError("child did not stop at requested boundary")
"""


@pytest.mark.parametrize("at", ["request", "response"])
def test_hard_exit_after_durable_event_never_asks_an_answered_or_unreconciled_seat_twice(tmp_path, at):
    path, ref, board, calls, call, start, finish = room(tmp_path, lambda stage, n: suggestion())
    msg = dict(
        op="mission_start",
        **ref,
        stamp=call()["stamp"],
        goal=GOAL.split("。")[0],
        limit=8,
        delivery="selection",
        table=TABLE,
        option_ref=None,
    )
    rc = subprocess.run(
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
            at,
        ],
        input=encode(msg).encode(),
        cwd=tmp_path,
        timeout=25,
        check=False,
    )
    assert rc.returncode == 71
    view = call()
    r = view["current"]
    assert r["status"] == "interrupted" and not r["artifact"] and not calls
    args = dict(stamp=view["stamp"], run=r["id"])
    if at == "request":
        assert r["code"] == "unresolved" and not r["resumable"]
        with pytest.raises(ValueError, match="禁止重发"):
            call("resume", **args)
        assert not calls
    else:
        assert r["resumable"] and r["events"][-1]["sealed"]
        call("resume", **args)
        done = finish()
        assert done["status"] == "delivered" and done["artifact"]["team"]["approved"]
        assert [step for step, body in calls] == [panel.INITIAL, panel.REVIEW]
        with database(path) as s:
            events = list(s.get("mission_event", str(r["id"])))
            assert len([e for e in events if e["action"] == "request"]) == 3
            assert len([e for e in events if e["action"] == "response"]) == 3
            assert len(list(s.get("mission_end", str(r["id"])))) == 1
