"""A live writing team and its historical replay must agree on the same scope."""

from types import SimpleNamespace

import pytest
from test_document_trace import modify
from test_missions import FINAL, GOAL, bind, board_for, scripted, start, wait
from test_subscriptions import team

from nivri import connections, document_trace
from nivri.engine import Runtime
from nivri.missions import Missions, roster
from nivri.service import execute
from nivri.store import database, digest
from nivri.team import configure


def advance(s, stage, version="v1", *, key="team"):
    return execute(
        s,
        dict(
            op="advance",
            key=key,
            role=1,
            expected=s.last("project", key)["id"],
            version=version,
            stage=stage,
            reason="新一轮",
            proof="本机合成验证",
            value="验证交付",
            alternative="手动记录",
            displaced="其他任务",
            why_now="固定阶段",
            stop="前提变化",
            salvage="保留原稿",
            cost="本机",
            test="重开原稿",
            minutes=10,
        ),
    )


def toggle(s, paused):
    key = digest(s.last("binding", "2")["target"])
    return bind(s, dict(op="model_pause", model_key=key, paused=paused))


def command(board, path, ref):
    def send(op="status", **kw):
        return board.command(path, dict(op="mission_" + op, **ref, **kw))

    return send


@pytest.mark.parametrize("change", ["advance", "resume"])
def test_current_team_can_deliver_and_replay_after_normal_changes(tmp_path, change):
    path = tmp_path / "personal.sqlite3"
    calls = []
    board, cmd = board_for(tmp_path, scripted(calls))
    old = cmd()["stamp"]
    if change == "advance":
        with database(path) as s:
            advance(s, 1)
            p = advance(s, 2)

        cmd = command(board, path, dict(key="team", expected=p["id"]))
    else:
        with database(path) as s:
            toggle(s, True)
        assert 2 not in {seat["role"] for seat in cmd()["seats"]}
        with database(path) as s:
            toggle(s, False)
    assert {seat["role"] for seat in cmd()["seats"]} == {1, 2, 3}
    with pytest.raises(ValueError):
        cmd("start", goal=GOAL, stamp=old, limit=10)
    assert not calls
    start(cmd)
    result = wait(board, cmd)
    assert result["status"] == "delivered", (result["code"], len(calls))
    assert len(calls) == 7
    with database(path) as s:
        toggle(s, True)
    assert cmd()["current"]["artifact"] == result["artifact"]
    assert len(calls) == 7


def test_resumed_subscription_requires_new_preview_and_retains_old_delivery(tmp_path, monkeypatch):
    path = tmp_path / "personal.sqlite3"
    ref, models = team(path)
    calls = []
    infer = scripted(calls)

    def reply(body, control):
        control.before_send()
        return infer(body, SimpleNamespace(config=SimpleNamespace(port=0, model=body["model"])))

    monkeypatch.setattr(connections, "check_subscription", lambda models: {"used": [0]})
    monkeypatch.setattr(connections, "infer", reply)
    board = Missions(Runtime(None))
    cmd = command(board, path, ref)

    def grant():
        opts = dict(with_chatgpt=True, goal=GOAL, limit=8, stamp=cmd(with_chatgpt=True)["stamp"])
        return dict(**opts, subscription_permit=cmd("preview", **opts)["permit"])

    prior = grant()
    with database(path) as s:
        for paused in (True, False):
            bind(s, dict(op="model_pause", model_key=models[1].key, paused=paused))
    with pytest.raises(ValueError):
        cmd("start", **prior)
    assert not calls
    cmd("start", **grant())
    result = wait(board, cmd)
    assert result["status"] == "delivered" and result["artifact"]["text"] == FINAL
    with database(path) as s:
        bind(s, dict(op="model_pause", model_key=models[1].key, paused=True))
    assert cmd()["current"]["artifact"] == result["artifact"] and len(calls) == 7


def test_reset_and_return_to_label_never_revives_a_team(tmp_path):
    path = tmp_path / "personal.sqlite3"
    calls = []
    board, _ = board_for(tmp_path, scripted(calls))
    with database(path) as s:
        advance(s, 1)
        advance(s, 0, "v2")
        project = advance(s, 1)
    cmd = command(board, path, dict(key="team", expected=project["id"]))
    assert not cmd()["seats"]
    with pytest.raises(ValueError):
        start(cmd)
    assert not calls


@pytest.mark.parametrize("change", ["unchanged", "scope", "member", "binding", "model"])
def test_replay_rejects_valid_but_superseded_identity_at_dispatch(tmp_path, change):
    path = tmp_path / "personal.sqlite3"
    calls = []
    board_for(tmp_path, scripted(calls))
    with database(path) as s:
        original = s.last("project", "team")
        before = s.last("binding", "2")
        seats = [seat for seat in roster(s, original, None) if seat["role"] == 2]
        assert len(seats) == 1
        if change == "scope":
            advance(s, 1)
        elif change == "model":
            toggle(s, True)
            toggle(s, False)
        elif change == "binding":
            bind(s, dict(op="binding", role=2, expected=before["member_id"], mode="off"))
        elif change == "member":
            configure(
                s,
                dict(
                    role=2, name="新成员", expected=before["member_id"], authority="owner", why="test"
                ),
            )
        # Construct the old roster stamp for a new task. No provider participates in replay.
        s.put(
            "mission",
            "team",
            project_id=original["id"],
            roster=[
                dict(
                    role=2,
                    member=before["member_id"],
                    binding=before["id"],
                    revision=before["model_revision"],
                )
            ],
            stamp=digest([original["id"], seats, None]),
        )
        task = s.last("mission", "team")
        if change == "unchanged":
            assert document_trace.archived_seats(s, task) == (original, seats)
        else:
            with pytest.raises(ValueError):
                document_trace.archived_seats(s, task)
    assert not calls


def test_changed_activation_cannot_back_an_old_receipt(tmp_path):
    calls = []
    path = tmp_path / "personal.sqlite3"
    board, cmd = board_for(tmp_path, scripted(calls))
    with database(path) as s:
        toggle(s, True)
        activation = toggle(s, False)
    start(cmd)
    assert wait(board, cmd)["status"] == "delivered"
    modify(path, activation["id"], lambda d: d.update(paused=True))
    current = cmd()["current"]
    assert current["code"] == "document_mismatch" and not current["artifact"] and len(calls) == 7
