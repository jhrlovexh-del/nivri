"""First-round deliberation, exact constraint witnesses and deliberate refusal to overrule the table."""

from itertools import product

import pytest
from test_document_trace import modify
from test_selection_data import GOAL, TABLE
from test_selection_ruling import linked

from nivri import selection_constraints as tool
from nivri import selection_data as data
from nivri.store import database, digest, encode


def witness(task, name="甲"):
    return tool.check(task, data.certified(task), dict(id=21, answer=dict(pick=name)))


def test_every_inequality_equality_and_strict_boundary_uses_exact_units():
    for op, (low, equal, high) in {
        "<": (True, False, False),
        "<=": (True, True, False),
        ">": (False, False, True),
        ">=": (False, True, True),
        "=": (False, True, False),
    }.items():
        for a, b in product(range(3), repeat=2):
            values = ["59.999999", "60", "60.000001"]
            task = data.prepare(
                f"选出时长{op}1分钟且得分最高的方案",
                f"方案,来源,时长(秒),得分(分)\n甲,一,{values[a]},91\n乙,二,{values[b]},89",
            )
            sheet = witness(task)
            ok = (low, equal, high)
            if ok[a]:
                assert sheet is None
            else:
                assert sheet["options"] == (["乙"] if ok[b] else [])
                assert sheet["violations"][0]["relation"] == ("<", "=", ">")[a]
                assert sheet["violations"][0]["required"] == op
                assert f"{values[a]}秒" in tool.lines(sheet)[0]
                assert "1分钟" in tool.lines(sheet)[0]


def test_missing_and_conflicting_support_never_turn_into_zero_or_complete_candidates():
    task = data.prepare(
        GOAL, TABLE.replace("5,301", "6,301").replace("5,300", "?,300") + "\n丙,另一处,4,265,88"
    )
    sheet = witness(task)
    assert sheet["options"] == [] and sheet["uncertain"] == {"乙": ["工期"], "丙": ["费用"]}
    assert [r["cell"] for r in sheet["violations"]] == ["R1C1", "R1C2"]
    assert "301元 > 300元" in tool.lines(sheet)[1]
    assert sheet["proof"] == digest({k: v for k, v in sheet.items() if k != "proof"})
    _, extra, form = tool.prepare(task, sheet, reviewing=False, other=None)
    assert "待补证｜R2C1=?" in form["properties"]["proposal"]["enum"]
    assert "推荐" not in extra and "建议选择" not in extra
    assert not any(
        x.startswith(("甲｜", "乙｜", "丙｜")) for x in form["properties"]["proposal"]["enum"]
    )


def test_no_answer_key_or_sorted_list_and_disagreement_with_the_other_check_is_fatal():
    task = data.prepare(GOAL, TABLE.replace("260,88", "260,96"))
    truth = data.certified(task)
    assert truth["decision"] == "丙"
    sheet = witness(task)
    assert sheet["options"] == ["乙", "丙"] and "decision" not in sheet
    assert "丙" not in tool.lines(sheet)[0] and "乙、丙" in tool.lines(sheet)[1]
    with pytest.raises(ValueError, match="不一致"):
        tool.check(task, dict(truth, reserve=[]), dict(id=9, answer=dict(pick="甲")))


def test_a_program_report_is_separate_from_member_replies_and_never_leaked_early(tmp_path):
    path, log, call, start, finish = linked(tmp_path)
    start(strategy="linked")
    old = finish()
    before = log[:]
    log.clear()
    ticket = start(strategy="screened")
    row = finish()
    assert row["status"] == "delivered", row.get("reason")
    team = row["artifact"]["team"]
    sheet = team["constraints"]
    assert len(log) == len(before) == 8 and team["approved"]
    assert team["early"] == [team["first"][1]["id"]]
    for (_, old_request), (_, new_request) in zip(before[:6], log[:6], strict=True):
        assert old_request == new_request
        assert "301元 > 300元" not in encode(new_request)
    for _, body in log[6:]:
        assert "301元 > 300元" in encode(body) and "未排序" in encode(body)
        assert "建议选择" not in encode(body)
    assert sheet["proposal"] == team["responses"][0]["id"]
    assert team["revision"]["assisted"] == team["review"]["assisted"] == sheet["proof"]
    assert row["selection"]["constraints"]["applied"] and tool.NOTICE in row["artifact"]["text"]
    assert row["pairing"]["assistance"]["receipt"] == team["constraint_receipt"]
    assert row["pairing"]["assistance"]["unassisted"] == [r["id"] for r in team["first"]]
    assert row["pairing"]["contract"]["screen"] == tool.VERSION
    assert old["selection"]["constraints"]["label"] == tool.AFTER
    assert "constraints" not in old["artifact"]["team"] and tool.AFTER not in old["artifact"]["text"]
    assert call(run=old["id"])["current"]["artifact"]["seal"] == old["artifact"]["seal"]
    with database(path) as store:
        task = store.by_id("mission", ticket["run"])
        events = list(store.get("mission_event", str(task["id"])))
        proofs = [e for e in events if e["action"] == "selection_constraints"]
        assert len(proofs) == 1 and proofs[0]["sheet"] == sheet
        assert proofs[0]["id"] < team["revision"]["id"] < team["review"]["id"]
    assert len(log) == 8


PASS = dict(ruling="通过｜乙｜R2C3=95")
GOOD = dict(proposal="乙｜R2C3=95")


@pytest.mark.parametrize(
    "proposal,ruling,valid",
    [
        (dict(proposal="异议｜甲｜R1C2=301"), dict(ruling="通过｜甲｜R1C2=301"), False),
        (dict(proposal="异议｜甲｜R1C2=301"), dict(ruling="退回｜乙｜R2C3=95"), True),
        (dict(proposal="甲｜R1C2=301"), PASS, False),
        (dict(proposal="乙｜R1C2=301"), PASS, False),
        (dict(proposal="乙｜R2C3=98"), PASS, False),
        (dict(proposal="丙｜R3C3=88"), dict(ruling="通过｜丙｜R3C3=88"), True),
        (GOOD, dict(ruling="通过｜丙｜R3C3=88"), False),
        (GOOD, dict(ruling="通过｜乙｜R3C3=88"), False),
        (GOOD, dict(ruling="暂缓｜乙｜R2C3=95"), True),
        (GOOD, dict(PASS, fix=True), False),
        (GOOD, dict(ruling="退回｜丙｜R3C3=88"), True),
    ],
)
def test_dissent_wrong_rank_wrong_quote_or_unsupported_review_cannot_win(
    tmp_path, proposal, ruling, valid
):
    _, log, _, start, finish = linked(tmp_path, proposal, ruling)
    start(strategy="screened")
    row = finish()
    assert row["status"] == "delivered", row.get("reason")
    team = row["artifact"]["team"]
    assert not team["approved"] and not row["pairing"]["official"]
    assert bool(team["review"]["answer"]) == valid
    if proposal["proposal"].startswith("异议"):
        assert (
            team["revision"]["answer"]["dissent"] and "保留对排除依据的异议" in row["artifact"]["text"]
        )
        assert not any(
            x.startswith("通过")
            for x in log[-1][1]["response_format"]["schema"]["properties"]["ruling"]["enum"]
        )
    if valid and ruling["ruling"].startswith("通过"):
        assert team["reason"] == "veto" and row["pairing"]["comparison"]["misapproval"]
    assert len(log) == 8 and row["artifact"]["computed"]["decision"] == "乙"


@pytest.mark.parametrize("part", ["sheet", "commitment", "raw", "parent"])
def test_tool_proof_and_observed_sources_are_verified_at_readback(tmp_path, part):
    path, log, call, start, finish = linked(tmp_path)
    run = start(strategy="screened")
    row = finish()
    team = row["artifact"]["team"]
    if part == "sheet":
        modify(
            path, team["constraint_receipt"], lambda e: e["sheet"]["violations"][0].update(required=">")
        )
    elif part == "parent":
        modify(path, team["constraint_receipt"], lambda e: e.update(parents=[]))
    elif part == "commitment":
        modify(path, run["run"], lambda e: e["pairing"].update(screen="other"))
    else:
        modify(
            path, team["revision"]["id"], lambda e: e.update(text=encode(dict(proposal="丙｜R3C3=88")))
        )
    after = call()["current"]
    assert after["status"] == "blocked" and not after["artifact"]
    assert not after.get("selection") and "assistance" not in after["pairing"]
    assert len(log) == 8
