"""Only owner-set writing duties, inside the eligible crew and the approved scope."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest
from test_document_trace import modify
from test_missions import GOAL, PLAN, bind, board_for, scripted, start, wait
from test_task_models import sample as sample
from test_writer_transfer import BAD1, BAD2, NEXT, send, shifts, writers

from nivri import connections, mission_flow, missions, team, writer_fit
from nivri.service import execute
from nivri.store import database, digest, encode


def setup(tmp_path, infer, duties):
    board, cmd = board_for(tmp_path, infer)
    path = tmp_path / "personal.sqlite3"
    configure(path, duties)
    return path, board, cmd


def configure(path, duties):
    with database(path) as s:
        for role, duty in enumerate(duties, 1):
            old = team.member(s, role)
            row = team.configure(
                s,
                dict(
                    role=role,
                    name=old["name"],
                    lens=0,
                    mission=duty,
                    expected=old["id"],
                    authority="owner",
                    why="specialize",
                ),
            )
            target = s.last("binding", str(role))["target"]
            bind(
                s,
                dict(
                    op="binding",
                    role=role,
                    expected=row["id"],
                    mode="model",
                    model_key=digest(target),
                    key="team",
                    project_id=s.last("project", "team")["id"],
                ),
            )


def parts(run):
    return {
        r["part"]: r["role"]
        for r in run["events"]
        if r.get("stage") == "执行" and r["kind"] == "request"
    }


@pytest.mark.parametrize("opening", [1, 2])
def test_duties_follow_people_not_numbers(tmp_path, opening):
    log = []
    duties = ["负责讨论问题。仅限本机", "负责开场白。仅限本机"]
    if opening == 1:
        duties.reverse()
    path, board, cmd = setup(tmp_path, scripted(log), duties)
    start(cmd)
    run = wait(board, cmd)
    assert run["status"] == "delivered" and run["calls"] == 7
    assert parts(run) == {1: opening, 2: 3 - opening}
    assert all(port == 18113 for stage, _, port in log if stage == "复核")
    assert "仅限本机" not in encode([log, cmd()])
    with database(path) as s:
        record = s.last("mission", "team")
        assert "仅限本机" not in encode([record, *s.get("mission_event")])
        author = team.member(s, opening)
        bind(s, dict(op="binding", role=opening, expected=author["id"], mode="off"))
    assert cmd()["current"]["artifact"] == run["artifact"]
    start(cmd)
    assert parts(wait(board, cmd)) == {1: 3 - opening, 2: 3 - opening}


def test_history_rejects_modified_assignment_source(tmp_path):
    log = []
    path, board, cmd = setup(tmp_path, scripted(log), ["讨论问题", "开场白"])
    start(cmd)
    run = wait(board, cmd)
    with database(path) as s:
        number = team.member(s, 2)["id"]
    modify(path, number, lambda m: m.update(mission="开场白和短剧"))
    assert cmd()["current"]["code"] == "document_mismatch"
    assert len(log) == run["calls"]


def test_section_transfer_still_targets_actual_failed_writer(tmp_path):
    log, infer = writers([BAD1, BAD2, BAD2])
    _, board, cmd = setup(tmp_path, infer, ["负责实践", "负责入场"])
    _, blocked = send(board, cmd, keep_writers=True)
    assert parts(blocked) == {1: 2, 2: 1}
    assert not shifts(blocked) and blocked["status"] == "blocked"
    log, board.runtime.infer = writers()
    preview, run = send(board, cmd, NEXT)
    assert preview["writers"]["hint"]["from_role"] == 2
    assert shifts(run)[0]["to_role"] == 1
    assert run["status"] == "delivered" and log[-1]["port"] == 18113


def test_model_plan_cannot_assign_itself():
    for field in ("specialty", "mission", "role", "skills"):
        with pytest.raises(ValueError):
            mission_flow.parse_plan(
                encode(dict(tasks=[dict(PLAN["tasks"][0], **{field: "开场"}), PLAN["tasks"][1]]))
            )


def test_keep_a_specialist_for_the_next_task_and_balance_each_round(tmp_path):
    path, _, _ = setup(tmp_path, scripted([]), ["负责预算规划", "负责排版。不要负责预算规划"])
    with database(path) as s:
        p = s.last("project", "team")
        chosen = missions.choose(p, missions.roster(s, p, None))
        crew, _ = writer_fit.prepare(s, chosen[2])
    tasks = [
        dict(task=text, after=i)
        for i, text in enumerate(("介绍参与人群", "预算规划明细", "预算规划复盘"))
    ]
    assert [r["role"] for r in mission_flow.allocate(tasks, crew)] == [2, 1, 1]
    assert [r["after"] for r in tasks] == [0, 1, 2]
    assert not writer_fit.topics("不负责预算规划")


def test_old_assignments_survive_with_the_same_custom_members_and_no_new_calls(tmp_path):
    log = []
    path, board, cmd = setup(tmp_path, scripted(log), ["讨论问题", "开场白"])
    with patch.object(writer_fit, "prepare", side_effect=lambda s, crew: (crew, None)):
        start(cmd)
        old = wait(board, cmd)
    assert parts(old) == {1: 1, 2: 2}
    assert cmd()["current"]["artifact"] == old["artifact"] and len(log) == 7
    start(cmd)
    new = wait(board, cmd)
    assert parts(new) == {1: 2, 2: 1}
    assert cmd(run=old["id"])["current"]["artifact"] == old["artifact"]
    modify(path, new["id"], lambda row: row.pop("writer_fit"))
    assert cmd()["current"]["code"] == "document_mismatch"


def test_binding_and_duty_change_invalidate_preview(tmp_path):
    log = []
    path, _, cmd = setup(tmp_path, scripted(log), ["讨论问题", "开场白"])
    values = dict(goal=GOAL, stamp=cmd()["stamp"], limit=8)
    with pytest.raises(ValueError):
        cmd("start", **values, writer_fit={"version": "forged"})
    configure(path, ["新的职责"])
    with pytest.raises(ValueError):
        cmd("start", **values)
    assert not log


def test_neither_the_other_project_nor_the_reviewer_can_supply_a_specialist(tmp_path):
    log = []
    path, board, cmd = setup(tmp_path, scripted(log), ["排版", "开场白", "开场白和讨论问题"])
    with database(path) as s:
        p = execute(s, dict(op="project", role=2, key="other", title="B", goal="B only", version="v1"))
        bind(
            s,
            dict(
                op="binding",
                role=2,
                expected=team.member(s, 2)["id"],
                mode="model",
                model_key=digest(s.last("binding", "2")["target"]),
                key="other",
                project_id=p["id"],
            ),
        )
    assert {seat["role"] for seat in cmd()["seats"]} == {1, 3}
    start(cmd)
    run = wait(board, cmd)
    assert run["status"] == "delivered" and parts(run) == {1: 1, 2: 1}
    assert all(port == (18113 if stage == "复核" else 18111) for stage, _, port in log)


def test_subscription_keeps_previous_allocator_and_excludes_profiles(sample, monkeypatch):
    configure(sample.path, ["讨论问题，仅供本人", "开场白，仅供本人"])
    log = []
    reply = scripted(log)

    def infer(body, control):
        control.before_send()
        return reply(body, SimpleNamespace(config=SimpleNamespace(model=control.config.model, port=0)))

    monkeypatch.setattr(connections, "infer", infer)
    sample.cmd("start", **sample.check())
    run = wait(sample.board, lambda: sample.cmd("status"))
    assert run["status"] == "delivered" and parts(run) == {1: 1, 2: 2}
    assert "仅供本人" not in encode(log)
    with database(sample.path) as s:
        assert "writer_fit" not in s.last("mission", "team")


def test_resume_after_planning_does_not_pay_for_a_second_plan(tmp_path):
    log = []
    path, board, cmd = setup(tmp_path, scripted(log), ["讨论问题", "开场白"])
    start(cmd)
    run = wait(board, cmd)
    cut = next(e["id"] for e in run["events"] if e["kind"] == "response" and e["stage"] == "拆解")
    copy = tmp_path / "interrupted.sqlite"
    with database(path) as s, database(copy) as other:
        other.conn.executemany(
            "insert into entries values(?,?,?,?,?)",
            s.conn.execute("select * from entries where id<=? order by id", (cut,)),
        )
        project = other.last("project", "team")

    def call(op="status", **kw):
        return board.command(copy, dict(op="mission_" + op, key="team", expected=project["id"], **kw))

    state = call()
    assert state["current"]["resumable"]
    call("resume", stamp=state["stamp"], run=run["id"])
    resumed = wait(board, call)
    assert resumed["status"] == "delivered" and parts(resumed) == {1: 2, 2: 1}
    assert [stage for stage, _, _ in log].count("拆解") == 1
    assert len(log) == 13 and resumed["calls"] == 7
