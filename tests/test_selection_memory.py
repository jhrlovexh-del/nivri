"""Only local scripted replies. The preview itself must not generate a response."""

from types import SimpleNamespace

import pytest
from test_document_trace import modify
from test_selection_data import GOAL, TABLE
from test_selection_team import room

from nivri import selection_data as data
from nivri import selection_flow
from nivri import selection_memory as memory
from nivri import selection_panel as panel
from nivri import selection_recall as recall
from nivri.store import database, encode, export_file, restore_file

A = TABLE.replace("账单A", "原始私表")
B = TABLE.replace("账单A", "对照表").replace("260,88", "261,87")
C = TABLE.replace("账单A", "盲测表").replace("260,88", "275,85")
D = TABLE.replace("260,88", "267,82")
PAIR = "请两名本机成员独立选型，" + GOAL[1:]


def experiment(tmp_path):
    db, ref, board, log, cmd, _, finish = room(tmp_path)
    settings = dict(initial="both", change=True)

    def infer(body, control):
        stage = body["messages"][0]["content"].split("】")[0][1:]
        log.append((stage, body))
        judge = body["model"].endswith("113")
        valid = dict(pick="乙", cell="R2C3", value="95")
        bad = dict(pick="甲", cell="R1C3", value="98")
        if stage == panel.INITIAL:
            correct = settings["initial"] == "pass" or (judge and settings["initial"] == "mixed")
            reply = valid if correct else bad
            if settings["initial"] == "empty":
                reply = {}
        elif stage == panel.QUERY:
            reply = dict(cell="R1C2", angle="约束")
        elif stage == panel.ANSWER:
            reply = dict(valid if settings["change"] else bad, askedValue="301")
        elif stage == panel.REWORK:
            reply = dict(proposal="乙｜R2C3=95")
        else:
            reply = (
                dict(ruling="通过｜乙", quote="R2C3=95")
                if settings["change"]
                else dict(ruling="通过｜乙｜R2C3=95")
            )
        return dict(
            finish="stop",
            reported_model=body["model"],
            text=encode(reply),
            prompt_tokens=31,
            completion_tokens=21,
        )

    board.runtime.infer = infer

    def preview(table, goal=PAIR):
        request = dict(goal=goal + "\n" + table, stamp=cmd()["stamp"], limit=8, source_ref=None)
        result = cmd("route", **request)
        assert result["ready"]
        return result, dict(**request, proof=result["proof"])

    def run(table, mode="both"):
        settings["initial"] = mode
        view, req = preview(table)
        i = len(log)
        launched = cmd("start", **req, delivery="auto")
        row = finish()
        assert row["id"] == launched["run"] and row["status"] == "delivered", row.get("reason")
        return view, row, log[i:]

    return SimpleNamespace(**locals())


@pytest.mark.parametrize("nextmode", ["pass", "both", "mixed", "empty"])
def test_history_changes_only_the_next_matching_question_and_withdraws_on_fresh_data(
    tmp_path, nextmode
):
    w = experiment(tmp_path)
    first, old, initial = w.run(A)
    assert "crosscheck" not in first and len(initial) == 7
    offer, second, logs = w.run(B)
    state = offer["crosscheck"]
    team = second["artifact"]["team"]
    seen = team["crosscheck"]
    assert state["previous"] == old["id"] and state["phase"] == "remind"
    assert (
        seen["given"]
        and seen["repeat"]
        and seen["before_supported"] == 0
        and seen["after_supported"] == 2
    )
    assert seen["learned_from"] == [e["id"] for e in old["artifact"]["team"]["first"]]
    assert len(logs) == 7 and seen["final"] and seen["receipt"] > max(seen["before"])
    for stage, body in logs:
        material = encode(body)
        assert "原始私表" not in material
        assert ("程序核对本次原件" in material) == (stage in (panel.QUERY, panel.ANSWER))
        if stage in (panel.QUERY, panel.ANSWER):
            assert "301元 > 300元" in material and "对照表" in material
            assert "建议选择" not in material
    assert second["pairing"]["crosscheck"] == seen
    assert second["pairing"]["contract"]["crosscheck"]["phase"] == "remind"
    offer, third, logs = w.run(C, nextmode)
    assert offer["crosscheck"]["phase"] == "withdraw"
    test = third["artifact"]["team"]["crosscheck"]
    assert test["before_supported"] == {"pass": 2, "mixed": 1, "both": 0, "empty": 0}[nextmode]
    assert test["complete"] == (nextmode != "empty")
    assert test["repeat"] == (nextmode == "both") and not test["given"]
    assert "撤去" in third["artifact"]["text"] and "程序核对本次原件" not in encode(logs)
    assert "原始私表" not in encode(logs) and "对照表" not in encode(logs)
    assert w.cmd("status", run=old["id"])["current"]["artifact"] == old["artifact"]
    assert w.cmd("status", run=second["id"])["current"]["artifact"] == second["artifact"]
    assert len(w.log) == 21


@pytest.mark.parametrize("mode", ["pass", "mixed", "empty"])
def test_do_not_train_from_an_individual_failure_or_invalid_reply(tmp_path, mode):
    w = experiment(tmp_path)
    w.run(A, mode)
    assert "crosscheck" not in w.preview(B)[0] and len(w.log) == 7


def test_no_repeat_no_prompt_or_credit(tmp_path):
    w = experiment(tmp_path)
    w.run(A)
    _, result, logs = w.run(B, "mixed")
    check = result["artifact"]["team"]["crosscheck"]
    assert not check["given"] and not check["repeat"] and check["before_supported"] == 1
    assert "程序核对本次原件" not in encode(logs)
    assert "crosscheck" not in w.preview(C)[0]


def test_exclude_inapplicable_conditions_renamed_data_changed_seats_and_program_only_goals(tmp_path):
    w = experiment(tmp_path)
    w.run(A)
    assert "crosscheck" not in w.preview(B, GOAL)[0]
    assert (
        "crosscheck"
        not in w.preview(
            B, PAIR.replace("不超过", "小于").replace("5天", "6天").replace("300元", "301元")
        )[0]
    )
    reordered = "\n".join([TABLE.splitlines()[0], *reversed(TABLE.splitlines()[1:])]).replace(
        "301", "301.0"
    )
    assert "crosscheck" not in w.preview(reordered)[0]
    assert "crosscheck" not in w.preview(TABLE.replace("账单A", "改名"))[0]
    hours = TABLE.replace("工期(天)", "工期(小时)").replace(",5,", ",120,").replace(",4,", ",96,")
    assert memory.sample(data.prepare(GOAL, hours)) == memory.sample(data.prepare(GOAL, TABLE))
    with database(w.db) as s:
        p = s.last("project", "team")
        run = s.last("mission", "team")
        seats = run["local_seats"]
        altered = [dict(seats[0], binding=999), *seats[1:]]
        for args in [(dict(p, id=p["id"] + 1), 1, 3, seats), (p, 3, 1, seats), (p, 1, 3, altered)]:
            project, lead, review, roles = args
            assert recall._find(s, project, data.prepare(GOAL, B), lead, review, roles, None, 0) == (
                None,
                None,
            )
    assert len(w.log) == 7


def test_owner_pause_resume_cannot_reuse_a_preview_and_does_not_modify_history(tmp_path):
    w = experiment(tmp_path)
    _, old, _ = w.run(A)
    offer, req = w.preview(B)
    prior = offer["crosscheck"]["previous"]
    w.cmd("selection_memory", **req, previous=prior, enabled=False)
    with pytest.raises(ValueError):
        w.cmd("start", **req, delivery="auto")
    off, new = w.preview(B)
    assert not off["crosscheck"]["enabled"]
    w.cmd("selection_memory", **new, previous=prior, enabled=True)
    with pytest.raises(ValueError):
        w.cmd("start", **req, delivery="auto")
    assert w.preview(B)[0]["crosscheck"]["enabled"] and len(w.log) == 7
    _, second, _ = w.run(B)
    offer, new = w.preview(C)
    w.cmd("selection_memory", **new, previous=prior, enabled=False)
    assert w.cmd()["current"]["artifact"] == second["artifact"]
    with database(w.db) as s:
        assert not recall.live(s, s.last("mission", "team"))
    _, third, logs = w.run(C)
    assert "crosscheck" not in third["artifact"]["team"] and "程序核对本次原件" not in encode(logs)
    assert w.cmd("status", run=old["id"])["current"]["artifact"] == old["artifact"]


@pytest.mark.parametrize(
    "where", ["origin", "after", "commit", "evidence", "raw", "version", "unknown"]
)
def test_tamper_source_or_criterion_fails_closed_in_a_later_job(tmp_path, where):
    w = experiment(tmp_path)
    _, old, _ = w.run(A)
    _, second, _ = w.run(B)
    _, third, _ = w.run(C, "pass")
    stage = second["artifact"]["team"]["crosscheck"]
    if where == "origin":
        modify(w.db, old["id"], lambda r: r.update(goal=GOAL))
    if where == "commit":
        modify(w.db, second["id"], lambda r: r["pairing"]["crosscheck"].update(phase="withdraw"))
    if where == "evidence":
        modify(w.db, stage["receipt"], lambda r: r["review"]["evidence"].update(cell="R2C2"))
    if where == "after":
        modify(w.db, second["id"], lambda r: r["crosscheck"].update(origin=third["id"]))
    if where == "raw":
        modify(w.db, stage["learned_from"][0], lambda r: r.update(text="{}"))
    if where == "version":
        modify(w.db, second["id"], lambda r: r["crosscheck"].update(version="selection-memory/1"))
    if where == "unknown":
        modify(w.db, second["id"], lambda r: r["crosscheck"].update(version="selection-memory/3"))
    for num in (second["id"], third["id"]):
        now = w.cmd("status", run=num)["current"]
        assert now["status"] == "blocked" and not now["artifact"]
    assert len(w.log) == 21


def test_legacy_report_replays_verbatim_but_its_live_explanation_distinguishes_operators(
    tmp_path, monkeypatch
):
    w = experiment(tmp_path)
    with monkeypatch.context() as old:
        old.setattr(memory, "VERSION", "selection-memory/1")
        w.run(A)
        _, prior, _ = w.run(B)
    assert "且违反同类硬条件" in prior["artifact"]["text"]
    count = len(w.log)
    reopened = w.cmd("status", run=prior["id"])["current"]
    assert reopened["artifact"] == prior["artifact"] and len(w.log) == count
    notes = " ".join(reopened["selection"]["crosscheck"])
    assert "同类硬条件" not in notes and "比较符号都是「<=」" in notes
    _, current, _ = w.run(C, "pass")
    assert current["pairing"]["contract"]["crosscheck"]["version"] == "selection-memory/2"
    assert "没有共同选中" in current["artifact"]["text"]
    assert "同类硬条件" not in current["artifact"]["text"]
    assert w.cmd("status", run=current["id"])["current"]["artifact"] == current["artifact"]


def test_restore_keeps_delivery_and_turns_off_reuse(tmp_path):
    w = experiment(tmp_path)
    w.run(A)
    _, second, _ = w.run(B)
    archive = tmp_path / "sealed.jsonl"
    with database(w.db) as s:
        export_file(s, archive)
    with database(tmp_path / "other.sqlite3") as s:
        restore_file(s, archive)
        run = s.last("mission", "team")
        assert not recall.live(s, run) and s.last("selection_reset", str(run["project_id"]))
        projection = selection_flow.verified(s, run, s.last("mission_end", str(run["id"])))
        assert projection["seal"] == second["artifact"]["seal"]
        p = s.last("project", "team")
        assert recall._find(
            s, p, data.prepare(GOAL, C), run["lead"], run["reviewer"], run["local_seats"], None, 0
        ) == (None, None)
