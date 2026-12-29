"""A project inspection can lead to an authorized, independently checked candidate."""

import subprocess
import sys
from threading import Event

import pytest
from test_document_trace import modify
from test_goal_routing import propose, source
from test_group_discovery import decide, design, launch, other
from test_group_gap import AGREE, GOAL, INSPECT, SUM, TABLE, setup_gap
from test_group_reuse import deliver, files
from test_group_trials import interrupt_trial, trial_room
from test_source_revisions import revise

from nivri import delivery_library, group_checker, group_reuse, portable
from nivri.store import database, encode

PROGRAM = "请根据本项目工具偏差生成候选工具"
TEAM = "请本机团队根据本项目工具偏差生成候选工具"
USE = "请用项目工具，按设备计算耗时。\n设备,时延\n甲,71\n甲,83"


def team_gap(tmp_path, replies=(design, other, decide), table=TABLE):
    path, ref, board, seen, call, _, finish = trial_room(tmp_path, replies)
    source(path, ref, SUM)
    baseline = deliver(call, GOAL)
    note = source(path, ref, table)
    return path, ref, board, seen, call, finish, baseline, note


def test_inspection_suggests_one_frozen_program_without_launching_it(tmp_path):
    path, board, _, call, old, _, note = setup_gap(tmp_path)
    before = path.read_bytes()
    inspection, _ = propose(call, INSPECT)
    assert not inspection["ready"] and not inspection.get("proof")
    assert inspection["context"]["suggestion"]["goal"] == PROGRAM
    preview, cmd = propose(call, PROGRAM)
    assert preview["ready"] and preview["limit"] == 0
    assert preview["source"]["id"] == note["id"]
    proposal = preview["challenge"]
    assert proposal["origin"] == old["id"]
    assert "合计" in proposal["previous"] and "平均" in proposal["candidate"]
    assert proposal["corrected"] == 3 and proposal["reserved"] == 2
    assert not proposal["field_evidence"]
    assert "候选" in preview["message"] and "原工具" in preview["message"]
    assert not any(term in encode(preview) for term in ("7041", "未开放", "917123"))
    assert propose(call, PROGRAM)[0]["proof"] == cmd["proof"]
    assert path.read_bytes() == before and not board.thread


def test_authorized_candidate_is_downloadable_replayable_and_never_activated(tmp_path):
    path, board, ref, call, old, _, note = setup_gap(tmp_path)
    preview, cmd = propose(call, PROGRAM)
    run = call("start", **cmd)["run"]
    current = call()["current"]
    assert current["id"] == run and current["status"] == "delivered" and not board.thread
    assert current["calls"] == current["limit"] == 0 and not current.get("reusable")
    assessment = current["group_result"]["comparison"]
    assert assessment["origin"] == old["id"] and assessment["source"] == note["id"]
    assert assessment["candidate"] == preview["challenge"]["candidate"]
    assert not assessment["field_evidence"] and not assessment["activated"]
    assert assessment["development"]["corrected"] == 3
    assert assessment["reserved"] == dict(corrected=2, retained=0, regressed=0, unresolved=0)
    assert len(assessment["observations"]) == 5
    assert all(x["lines"] and x["candidate"] == x["reference"] for x in assessment["observations"])
    content = files(current)
    assert content["tool.py"] != files(old)["tool.py"]
    assert "候选" in content["report.md"].decode()
    script = tmp_path / "isolated.py"
    script.write_bytes(content["tool.py"])
    python = [sys.executable, "-I", "-B", str(script)]
    assert b"OK" in subprocess.check_output([*python, "--check"], timeout=6)
    assert b"Z,77\n" in subprocess.check_output(
        python, input="设备,时延\nZ,71\nZ,83\n".encode(), timeout=6
    ).replace(b"\r", b"")
    assert not propose(call, PROGRAM)[0]["ready"]
    with pytest.raises(ValueError):
        call("start", **cmd)
    with pytest.raises(ValueError):
        call("tool_scope", run=run)
    assert propose(call, USE)[0]["reuse"]["origin"] == old["id"]
    with database(path) as s:
        assert [r["state"] for r in portable.inventory(s)] == ["delivered", "delivered"]
        assert group_reuse.enabled(s, s.by_id("mission", old["id"]))
        assert not group_reuse.enabled(s, s.by_id("mission", run))
        assert len(list(s.get("mission"))) == 2
    call("retract", run=old["id"], stamp=call()["stamp"])
    with pytest.raises(ValueError):
        propose(call, USE)
    assert files(call()["current"]) == content


def test_team_uses_two_blind_designs_and_an_independent_final_review(tmp_path):
    path, ref, board, seen, call, finish, old, note = team_gap(tmp_path)
    inspection, _ = propose(call, INSPECT)
    assert inspection["context"]["team_suggestion"]["goal"] == TEAM
    preview, cmd = propose(call, TEAM, limit=4)
    assert preview["ready"] and preview["limit"] == 4 and not seen and not board.thread
    call("start", **cmd)
    result = finish()
    assert result["status"] == "delivered" and result["calls"] == len(seen) == 3
    assert len({body["model"] for _, body in seen[:2]}) == 2
    assert seen[0][1]["messages"] == seen[1][1]["messages"]
    assert not any(text in encode(seen) for text in ("917123", "7041", "7043", "未开放甲", "待处理"))
    study = result["group_result"]
    assert study["comparison"]["reserved"]["corrected"] == 2
    assert len(study["trials"]["examples"]) == 2 and study["trials"]["review"]["accepted"]
    assert study["comparison"]["origin"] == old["id"]
    assert result == call()["current"] and not result.get("reusable")
    with database(path) as s:
        assert [r["state"] for r in portable.inventory(s)] == ["delivered", "delivered"]
    assert len(seen) == 3


def test_reviewer_veto_keeps_the_holdout_closed(tmp_path, monkeypatch):
    *_, seen, call, finish, old, note = team_gap(
        tmp_path, (design, other, lambda body: decide(body, wrong=True))
    )
    real = group_checker.predict

    def guarded(expr, rows):
        assert not any(x in (7041, 7045, 917123) for r in rows for x in r)
        return real(expr, rows)

    monkeypatch.setattr(group_checker, "predict", guarded)
    preview, cmd = propose(call, TEAM)
    assert preview["ready"]
    call("start", **cmd)
    result = finish()
    assert result["status"] == "blocked" and result["artifact"] is None and len(seen) == 3
    assert not result["group_result"]["checked"]
    assert "comparison" not in result["group_result"] and not propose(call, TEAM)[0]["ready"]


def pause(call, goal):
    ticket = call("judge", goal=goal)["ticket"]
    call("label", goal=goal, ticket=ticket, label="hold", days=7)
    assert call("judge", goal=goal)["decision"] == "hold"


def test_owner_pause_on_request_cancels_review_after_dispatch(tmp_path):
    _, _, board, seen, call, finish, _, _ = team_gap(tmp_path)
    entered, release = Event(), Event()
    infer = board.runtime.infer

    def delayed(body, control):
        reply = infer(body, control)
        entered.set()
        assert release.wait(15)
        return reply

    board.runtime.infer = delayed
    _, cmd = propose(call, TEAM, limit=4)
    call("start", **cmd)
    try:
        assert entered.wait(10)
        pause(call, TEAM)
    finally:
        release.set()
    result = finish()
    assert result["status"] == "blocked" and result["code"] == "owner_hold"
    assert not result["artifact"] and all(stage != "对照程序复核" for stage, _ in seen)


@pytest.mark.parametrize("change", ["original", "inner", "retired", "conflict", "none"])
def test_challenge_resume_checks_both_goals_and_the_unique_live_basis(tmp_path, change):
    path, ref, _, seen, call, finish, old, _ = team_gap(tmp_path, replies=(decide,))
    goal = TEAM + "。"
    _, cmd = propose(call, goal, limit=4)
    interrupt_trial(path, ref, cmd, "group_freeze")
    prior = call()["current"]
    assert prior["resumable"] and prior["calls"] == 2
    if change in ("original", "inner"):
        pause(call, goal if change == "original" else prior["goal"])
    elif change == "retired":
        call("retract", run=old["id"], stamp=call()["stamp"])
    elif change == "conflict":
        source(path, ref, AGREE)
    info = call()
    if change == "none":
        call("resume", run=prior["id"], stamp=info["stamp"])
        assert finish()["status"] == "delivered" and len(seen) == 1
    else:
        assert not info["current"]["resumable"]
        with pytest.raises(ValueError):
            call("resume", run=prior["id"], stamp=info["stamp"])
        assert not seen


@pytest.mark.parametrize("key", ["分组", "设备分组", "很长" * 11 + "分组"])
def test_program_roundtrips_literal_group_column(tmp_path, key):
    path, call, _, old = launch(tmp_path, table=TABLE.replace("设备", key))
    with database(path) as s:
        p = s.by_id("project", s.by_id("mission", old["id"])["project_id"])
    source(path, dict(key=p["key"], expected=p["id"]), SUM.replace("设备", key))
    preview, _ = propose(call, PROGRAM)
    assert preview["ready"], preview["message"]
    result = deliver(call, PROGRAM)
    assert result["group_result"]["comparison"]["origin"] == old["id"]
    assert key in files(result)["tool.py"].decode()


def test_delivery_list_marks_the_candidate_as_inactive(tmp_path):
    _, _, _, call, old, _, _ = setup_gap(tmp_path)
    new = deliver(call, PROGRAM)
    rows = delivery_library.action(tmp_path, {"op": "delivery_list"})["rows"]
    shelf = {row["number"]: row for row in rows}
    assert "候选" not in shelf[old["id"]]["title"]
    assert "候选" in shelf[new["id"]]["title"]
    assert "未启用" in shelf[new["id"]]["outcome"]


@pytest.mark.parametrize("op", ["source", "disabled", "edited", "extra", "tamper", "team", "cap"])
def test_proof_is_scoped_to_the_current_finding_and_budget(tmp_path, op):
    path, ref, board, seen, call, _, old, note = team_gap(tmp_path)
    plan, cmd = propose(call, PROGRAM)
    assert plan["ready"]
    if op == "source":
        revise(path, ref, note["id"], AGREE)
    elif op == "disabled":
        call("retract", run=old["id"], stamp=cmd["stamp"])
    elif op == "edited":
        modify(path, old["id"], lambda r: r.update(table=SUM.replace(",17,", ",10,")))
    elif op == "extra":
        source(path, ref, AGREE)
    elif op == "tamper":
        cmd["challenge"] = plan["challenge"]
    elif op == "team":
        cmd["goal"] = TEAM
    else:
        cmd["limit"] += 1
    with pytest.raises(ValueError):
        call("start", **cmd)
    assert not seen and not board.thread
    with database(path) as s:
        assert len(list(s.get("mission"))) == 1


@pytest.mark.parametrize(
    "goal",
    [TEAM, "暂不" + PROGRAM, PROGRAM + "并发送到外部", PROGRAM + "？", "举例说“" + PROGRAM + "”"],
)
def test_no_fallback_into_another_delivery_or_member_path(tmp_path, goal):
    path, board, _, call, *_ = setup_gap(tmp_path)
    try:
        preview, cmd = propose(call, goal)
    except ValueError:
        pass
    else:
        assert not preview["ready"]
        with pytest.raises(ValueError):
            call("start", **cmd)
    assert not board.thread and len(call()["history"]) == 1


@pytest.mark.parametrize(
    "fresh,regressed,unresolved",
    [
        (TABLE.replace("7043", "14086"), 1, 0),
        (TABLE.replace("7043", "77777"), 0, 1),
        (
            TABLE.replace("未开放甲,7041,7043\n未开放甲,7045,", "未开放甲,91,91").replace(
                "未开放乙,100,250\n未开放乙,200,\n未开放乙,300,\n未开放乙,400,", "未开放乙,92,92"
            ),
            0,
            0,
        ),
    ],
)
def test_no_delivery_for_regression_unexplained_or_uninformative_holdouts(
    tmp_path, fresh, regressed, unresolved
):
    _, _, _, call, old, *_ = setup_gap(tmp_path, fresh)
    preview, cmd = propose(call, PROGRAM)
    assert preview["ready"] and "平均" in preview["challenge"]["candidate"]
    call("start", **cmd)
    current = call()["current"]
    assert current["status"] == "blocked" and not current["artifact"]
    counts = current["group_result"]["comparison"]["reserved"]
    assert counts["regressed"] == regressed and counts["unresolved"] == unresolved
    assert counts["retained"] == (0 if regressed or unresolved else 2)
    assert not propose(call, PROGRAM)[0]["ready"]
    assert propose(call, USE)[0]["reuse"]["origin"] == old["id"]


def test_tied_algorithms_cannot_be_selected_using_hidden_values(tmp_path):
    table = (
        "设备,时延,耗时\nA,30,23\nA,16,\nB,11,21\nB,31,\nC,52,36\nC,20,\nD,6,8\nD,10,\nE,47,28\nE,9,"
    )
    path, _, _, call, *_ = setup_gap(tmp_path, table)
    view, cmd = propose(call, PROGRAM)
    assert not view["ready"] and "区分" in view["message"]
    assert not cmd.get("proof") and len(call()["history"]) == 1


def test_already_disclosed_old_version_and_trial_receipt_are_checked_on_read(tmp_path):
    path, _, _, call, old, *_ = setup_gap(tmp_path)
    result = deliver(call, PROGRAM)
    modify(path, old["id"], lambda r: r.update(table=SUM.replace("东", "西") + "\n新增,88,"))
    assert call()["current"]["status"] != "delivered" and not call()["current"]["artifact"]
    assert result["group_result"]["comparison"]["origin"] == old["id"]


def test_quoted_csv_headers_follow_the_same_provenance_to_delivery(tmp_path):
    table = TABLE.replace("设备,时延,耗时", '"设备","时延","耗时"')
    _, _, _, call, old, _, note = setup_gap(tmp_path, table)
    gap = propose(call, INSPECT)[0]["context"]["tool_gap"]
    view, _ = propose(call, PROGRAM)
    assert view["ready"] and gap["source"] == view["source"]["id"] == note["id"]
    assert deliver(call, PROGRAM)["group_result"]["comparison"]["origin"] == old["id"]


def test_candidate_cannot_act_as_a_library_grant_or_replayed_parent(tmp_path):
    from nivri import group_grants, library_transfer

    path, _, ref, call, *_ = setup_gap(tmp_path)
    result = deliver(call, PROGRAM)
    with database(path) as s:
        run = s.by_id("mission", result["id"])
        assert not library_transfer.eligible(s, run)
        with pytest.raises(ValueError):
            group_grants.original(s, run)
        with pytest.raises(ValueError):
            group_reuse.parent(
                s,
                dict(
                    reuse=dict(origin=run["id"]),
                    id=run["id"] + 10,
                    key=ref["key"],
                    project_id=ref["expected"],
                ),
            )


def test_another_project_rule_can_instead_move_from_average_to_total(tmp_path):
    from test_selection_direct import room

    path, _, ref, call, _ = room(tmp_path)
    source(path, ref, TABLE)
    old = deliver(call, GOAL)
    source(path, ref, SUM)
    preview, _ = propose(call, PROGRAM)
    assert "平均" in preview["challenge"]["previous"] and "合计" in preview["challenge"]["candidate"]
    result = deliver(call, PROGRAM)
    assert result["group_result"]["rule"] == ["single", "sum", 0]
    assert result["group_result"]["comparison"]["origin"] == old["id"]


@pytest.mark.parametrize("team", [False, True])
def test_neither_preview_can_call_the_judge_on_a_held_out_group(tmp_path, monkeypatch, team):
    from nivri import group_rules

    *_, seen, call, finish, old, note = team_gap(tmp_path, table=TABLE.replace("7043", "111111"))

    def watch(fn):
        def check(rule, rows, *args):
            assert all(v not in (7041, 7045, 917123) for row in rows for v in row)
            return fn(rule, rows, *args)

        return check

    monkeypatch.setattr(group_checker, "predict", watch(group_checker.predict))
    monkeypatch.setattr(group_rules, "calculate", watch(group_rules.calculate))
    preview, _ = propose(call, TEAM if team else PROGRAM)
    assert preview["ready"] and "111111" not in encode(preview) and not seen


def test_no_trial_retry_after_uninformative_or_failed_holdout(tmp_path):
    _, _, _, seen, call, finish, _, _ = team_gap(tmp_path, table=TABLE.replace("7043", "14086"))
    _, cmd = propose(call, TEAM)
    call("start", **cmd)
    result = finish()
    assert result["status"] == "blocked" and not result["artifact"]
    assert result["group_result"]["comparison"]["reserved"]["regressed"] == 1
    assert len(seen) == 3 and not propose(call, TEAM)[0]["ready"]
    with pytest.raises(ValueError):
        call("start", **cmd)
    assert len(seen) == 3


@pytest.mark.parametrize("mark", ["baseline", "proposal", "source"])
def test_a_changed_challenge_receipt_cannot_reopen_for_download(tmp_path, mark):
    path, _, _, call, old, _, note = setup_gap(tmp_path)
    run = deliver(call, PROGRAM)

    def tamper(row):
        if mark == "baseline":
            row["challenge"]["baseline"]["receipt"] = "f" * 64
        elif mark == "proposal":
            row["challenge"]["proposal"] = "e" * 64
        else:
            row["challenge"]["baseline"]["source"] = old["id"]

    modify(path, run["id"], tamper)
    now = call()["current"]
    assert now["status"] != "delivered" and not now["artifact"]
