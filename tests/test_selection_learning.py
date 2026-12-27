"""Per-member findings, using synthetic sealed selection records and no model service."""

import pytest
from test_selection_memory import PAIR, A, B, C, experiment

from nivri import selection_flow
from nivri import selection_panel as panel
from nivri.store import database, encode, export_file, restore_file


def test_withdrawal_shows_individual_recurrence_even_after_a_team_pass(tmp_path):
    w = experiment(tmp_path)
    _, old, _ = w.run(A)
    _, prompted, _ = w.run(B)
    _, current, messages = w.run(C, "mixed")
    team = current["artifact"]["team"]
    assert not team["crosscheck"]["repeat"] and team["approved"]
    notes = current["selection"]["crosscheck"]
    lead, critic = team["first"]
    lead_note = next(line for line in notes if f"首答 #{lead['id']}" in line)
    assert "费用" in lead_note and "R1C2" in lead_note and "301元" in lead_note
    assert f"旧首答 #{old['artifact']['team']['first'][0]['id']}" in lead_note
    cue = prompted["artifact"]["team"]["responses"][0]["id"]
    assert f"上次提示后 #{cue} 建议和依据通过" in lead_note
    assert f"交叉后 #{team['responses'][0]['id']} 建议和依据通过" in lead_note
    assert f"首答 #{critic['id']} 建议和依据通过" in encode(notes)
    assert "原始私表" not in encode(notes) and "对照表" not in encode(notes)
    assert "旧首答" not in encode(messages) and "旧首答" not in current["artifact"]["text"]
    reopened = w.cmd("status", run=current["id"])["current"]
    assert reopened["selection"]["crosscheck"] == notes and reopened["artifact"] == current["artifact"]
    assert len(w.log) == 21


def override(w, stage, answer, *, judge=True):
    original = w.board.runtime.infer

    def infer(body, control):
        reply = original(body, control)
        if (
            body["messages"][0]["content"].startswith("【" + stage + "】")
            and body["model"].endswith("113") == judge
        ):
            reply["text"] = encode(answer)
        return reply

    w.board.runtime.infer = infer


@pytest.mark.parametrize("strict", [False, True])
def test_different_violators_are_diagnosed_by_the_actual_cell_and_operator(tmp_path, strict):
    w = experiment(tmp_path)
    w.run(A)
    override(w, panel.INITIAL, dict(pick="丙", cell="R3C3", value="87"))
    goal = PAIR.replace("工期不超过5天", "工期小于6天") if strict else PAIR
    table = B.replace("丙,测量B,4,", "丙,测量B,6,")
    _, request = w.preview(table, goal)
    w.cmd("start", **request, delivery="auto")
    current = w.finish()
    team = current["artifact"]["team"]
    assert not team["crosscheck"]["repeat"] and not team["crosscheck"]["given"]
    summary = current["selection"]["crosscheck"]
    lead, critic = team["first"]
    a, b = (next(line for line in summary if f"本次首答 #{r['id']}" in line) for r in (lead, critic))
    assert "R1C2" in a and "301元" in a and "R3C1" not in a
    assert "R3C1" in b and "工期为6天" in b
    assert ("违反其他条件" in b) == strict
    assert ("要求 < 6天" if strict else "要求 <= 5天") in b
    assert "程序核对本次原件" not in encode(w.log)
    assert "crosscheck" not in w.preview(C)[0]


@pytest.mark.parametrize(
    ("table", "answer", "expected"),
    [
        (B, {}, "回件无效，无法判断"),
        (B, dict(pick="乙", cell="R2C3", value="98"), "引用值与原件不符"),
        (B, dict(pick="乙", cell="R3C3", value="87"), "建议相符但依据不足"),
        (B, dict(pick="均不满足", cell="R1C2", value="301"), "误排了全部可行方案"),
        (B.replace("261,87", "?,99"), dict(pick="乙", cell="R2C3", value="95"), "缺件或冲突"),
    ],
)
def test_unknowns_and_wrong_rejections_do_not_count_as_success(tmp_path, table, answer, expected):
    w = experiment(tmp_path)
    w.run(A)
    override(w, panel.INITIAL, answer)
    _, current, _ = w.run(table)
    team = current["artifact"]["team"]
    row = team["first"][1]
    note = next(v for v in current["selection"]["crosscheck"] if f"本次首答 #{row['id']}" in v)
    assert expected in note and not row["grounded"]
    assert not team["crosscheck"]["given"]


@pytest.mark.parametrize("unanswered", [True, False])
def test_veto_requires_a_supported_draft_and_resolved_questions_before_flagging(tmp_path, unanswered):
    w = experiment(tmp_path)
    w.run(A)
    if unanswered:
        override(w, panel.QUERY, {})
    override(w, panel.REVIEW, dict(ruling="退回｜乙", quote="R2C3=95"))
    _, current, _ = w.run(B, "pass")
    team = current["artifact"]["team"]
    assert bool(team["unanswered"]) == unanswered and not team["approved"]
    note = next(line for line in current["selection"]["crosscheck"] if "末稿 #" in line)
    assert ("不能认定误退" if unanswered else "请核对是否误退") in note
    assert f"复核 #{team['review']['id']}" in note


def test_restored_copy_does_not_relink_past_assisted_answers(tmp_path):
    w = experiment(tmp_path)
    w.run(A)
    w.run(B)
    _, current, _ = w.run(C, "mixed")
    archive = tmp_path / "isolated.jsonl"
    with database(w.db) as s:
        export_file(s, archive)
    with database(tmp_path / "restored.sqlite3") as s:
        restore_file(s, archive)
        run = s.last("mission", "team")
        proof = selection_flow.verified(s, run, s.last("mission_end", str(run["id"])))
        view = selection_flow.explain(run, proof, s)
        assert proof["seal"] == current["artifact"]["seal"]
        assert "上次提示后 #" not in encode(view["crosscheck"])
        assert "旧首答" in encode(view["crosscheck"])
