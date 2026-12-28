"""No team, no service, no simulated votes. Authorizing a calculation cannot authorize a request."""

import itertools

import pytest
from test_missions import workspace
from test_selection_data import GOAL, TABLE
from test_source_revisions import revise

from nivri import selection_data as data
from nivri import selection_direct as direct
from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.service import execute
from nivri.store import database
from nivri.team import setup


def room(tmp_path, *, bound=False, core=False):
    path = tmp_path / "personal.sqlite3"
    if bound:
        ref = workspace(path)
    else:
        with database(path) as s:
            setup(s, ["Owner"])
            project = execute(
                s, dict(op="project", key="team", role=1, version="v1", goal="核算资料", title="记录")
            )
            if core:
                project = execute(
                    s,
                    dict(
                        op="project",
                        mode="core",
                        role=1,
                        key="practice",
                        version="v1",
                        goal="自己做",
                        title="练习",
                    ),
                )
            ref = dict(key="practice" if core else "team", expected=project["id"])
    board = Missions(Runtime(None))

    def forbidden(*args, **kwargs):
        raise AssertionError("must never start inference")

    board.runtime.infer = forbidden

    def call(action="status", **kwargs):
        return board.command(path, dict(op="mission_" + action, **ref, **kwargs))

    def run(**changes):
        command = dict(
            delivery="selection",
            strategy="calculation",
            goal=GOAL,
            table=TABLE,
            option_ref=None,
            limit=0,
            stamp=call()["stamp"],
        )
        return call("start", **(command | changes))

    return path, board, ref, call, run


def test_core_practice_never_auto_completes(tmp_path):
    _, board, _, call, run = room(tmp_path, core=True)
    assert not call()["can_compute"]
    with pytest.raises(ValueError):
        run()
    assert not call()["history"] and not board.thread


@pytest.mark.parametrize("bound", [False, True])
def test_compute_without_leasing_members_and_do_not_change_authority(tmp_path, bound):
    path, board, ref, call, run = room(tmp_path, bound=bound)
    status = call()
    assert status["enabled"] is bound and status["can_compute"]
    returned = run()
    current = call()["current"]
    assert current["status"] == "delivered" and current["id"] == returned["run"]
    assert current["lead"] is current["reviewer"] is None and not current["subscription"]
    assert current["limit"] == current["calls"] == 0 and not current["reworks"]
    assert all(e["kind"] == "selection_calculation" for e in current["events"])
    assert board.thread is board.active is None and not board.runtime.mission_busy
    art = current["artifact"]
    assert art["computed"]["decision"] == "乙"
    assert not art["team"]["approved"] and not art["team"]["first"] and not art["team"]["early"]
    assert art["counter"]["cells"] == ["R1C2"] and "初选甲" in art["text"]
    assert art["examples"][0]["alternative"] == ["甲"]
    assert art["examples"][0]["observed"] == "301元"
    assert art["examples"][0]["assume"] == "300元"
    assert all(not x["roles"] for x in art["graph"])
    assert "假设" in art["text"] and "5,301,98" in art["text"]
    with database(path) as s:
        original = s.last("mission", ref["key"])
        assert original["table"] == TABLE and not original["roster"] and not original["local_seats"]
    with pytest.raises(ValueError):
        run(stamp=status["stamp"])
    call(
        "selection_decide",
        run=current["id"],
        seal=art["seal"],
        prior=None,
        choice="暂缓",
        reason="对照",
        reopen="取得原件",
    )
    assert call()["current"]["decisions"][0]["choice"] == "暂缓"
    assert call()["current"]["artifact"] == art


def test_ambiguous_revision_cannot_reuse_the_wrong_source(tmp_path):
    path, board, ref, call, run = room(tmp_path)
    with database(path) as s:
        for label in ["一", "二"]:
            s.put(
                "note",
                ref["key"],
                project_id=ref["expected"],
                role=1,
                note_type="evidence",
                version="v1",
                message=TABLE,
                source=label,
            )
    sources = call("selection_sources")["sources"]
    with pytest.raises(ValueError):
        run(table="")
    run(table="", option_ref=sources[0]["hash"])
    current = call()["current"]
    assert current["selection"]["evidence"]["id"] == sources[0]["id"]
    revise(path, ref, sources[0]["id"], TABLE.replace("301", "300"))
    assert call()["current"]["status"] == "superseded" and not call()["current"]["artifact"]
    with pytest.raises(ValueError):
        run(table="", option_ref=sources[0]["hash"])
    with pytest.raises(ValueError):
        call(
            "selection_decide",
            run=current["id"],
            seal=current["artifact"]["seal"],
            prior=None,
            choice="采纳",
            reason="按原件",
            reopen="再看",
        )
    assert not board.thread


def test_strict_limits_and_intent_do_not_open_a_paid_or_eight_turn_route(tmp_path):
    path, board, ref, call, run = room(tmp_path)
    for changes in [
        dict(limit=False),
        dict(limit=8),
        dict(limit=1),
        dict(strategy="member"),
        dict(with_chatgpt=True),
        dict(subscription_permit="oops"),
        dict(option_ref="old"),
        dict(goal="先别做，" + GOAL),
        dict(goal=GOAL + "可以吗？"),
        dict(goal=GOAL + "再让成员复核"),
        dict(delivery="text"),
        dict(share=True),
        dict(stamp="stale"),
    ]:
        with pytest.raises(ValueError):
            run(**changes)
    with pytest.raises(ValueError):
        call(
            "start",
            stamp=call()["stamp"],
            delivery="selection",
            goal=GOAL,
            table=TABLE,
            option_ref=None,
            limit=8,
        )
    board.runtime.mission_busy = True
    with pytest.raises(ValueError):
        run()
    board.runtime.mission_busy = False
    assert call()["current"] is None and not board.thread


def test_partial_write_rolls_back_and_unverified_receipts_never_release(tmp_path, monkeypatch):
    path, board, ref, call, run = room(tmp_path)

    def stop(*_):
        raise RuntimeError("interrupted before acceptance")

    with monkeypatch.context() as patch:
        patch.setattr(direct, "verified", stop)
        with pytest.raises(RuntimeError):
            run()
    assert not call()["history"]
    ticket = run()
    assert call()["current"]["status"] == "delivered"
    with database(path) as s:
        s.put("mission_event", str(ticket["run"]), action="model")
    assert call()["current"]["status"] == "blocked" and not call()["current"]["artifact"]


def test_closed_boundaries_in_other_units_only_when_the_winner_changes():
    base = "方案,来源,时延(毫秒),有效率(%)\n北,手册,2000,90\n南,补充,2010,90\n西,实测,2110,89"
    goal = "请选出时延不超过2秒且有效率最高的方案。"

    def check(table, g=goal):
        task = data.prepare(g, table)
        before = data.certified(task)
        changes = direct.turning_points(task, before)
        assert data.certified(task) == before == data.certified(data.prepare(g, table))
        return changes

    alt = check(base)
    assert len(alt) == 1 and alt[0]["observed"] == "2010毫秒" and alt[0]["assume"] == "2秒"
    assert alt[0]["alternative"] == ["北", "南"]
    assert not check(base + "\n南,手册,2010,90")
    assert not check(base + "\n南,手册,1999,90")
    assert not check(base.replace("2010,90", "2010,?"))
    assert not check(base, goal.replace("不超过2秒", "小于2.001秒"))


def test_boundary_sweep_against_hand_enumerated_alternatives():
    for cap, cost, rate, other, other_rate in itertools.product(
        [4, 8], range(3, 11), [79, 80, 81], [3, 4], [79, 80, 81]
    ):
        raw = f"方案,来源,花费(元),达标率(%)\n桥,记录一,{cost},{rate}\n湖,记录二,{other},{other_rate}"
        t = data.prepare(f"请选出花费不高于{cap}元且达标率最高的方案", raw)
        truth = data.certified(t)
        out = direct.turning_points(t, truth)
        assert bool(out) == (cost > cap and rate >= other_rate)
        if out:
            assert out[0]["alternative"] == (["桥", "湖"] if rate == other_rate else ["桥"])
