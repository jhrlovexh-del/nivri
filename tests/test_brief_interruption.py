"""An isolated child exits itself after committing the relevant operation."""

import subprocess
import sys
from pathlib import Path

import pytest
from test_briefing import REVIEW, TEAM, A, B, propose, sources, team
from test_selection_interruption import CHILD

from nivri.store import encode


@pytest.mark.parametrize("at", ["request", "response"])
def test_recovery_uses_committed_answer_and_does_not_duplicate_unknown_calls(tmp_path, at):
    path, ref, board, calls, call, _, finish = team(tmp_path, lambda stage, n: [B, REVIEW][n - 1])
    sources(path, ref)
    _, cmd = propose(call, TEAM)
    message = dict(op="mission_start", **ref, **cmd)
    child = subprocess.run(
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
            encode(A),
        ],
        input=encode(message).encode(),
        cwd=tmp_path,
        check=False,
        timeout=25,
    )
    assert child.returncode == 71
    info = call()
    run = info["current"]
    assert run["status"] == "interrupted" and not run["artifact"]
    args = dict(stamp=info["stamp"], run=run["id"])
    if at == "request":
        assert run["code"] == "unresolved" and not run["resumable"]
        with pytest.raises(ValueError, match="禁止重发"):
            call("resume", **args)
        assert not calls and not board.thread
    else:
        assert run["resumable"] and run["events"][-1]["sealed"]
        call("resume", **args)
        result = finish()
        assert result["status"] == "delivered" and result["calls"] == 3
        assert [stage for stage, _ in calls] == ["原件独答", "交接复核"]
        assert all(body["model"] != run["events"][-1]["model"] for _, body in calls)
