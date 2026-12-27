"""One bounded goal, automatic schema, local proposals to test the inferred rule."""

import re

import pytest
from test_document_trace import modify
from test_group_rules import RAW, UNIQUE
from test_group_trials import TABLE, propose, room, source

from nivri import delivery_library, group_reuse, group_trials, portable
from nivri import group_data as data
from nivri.store import database, encode

GOAL = "找出计算规律，做成以后能用的工具。"


def test_discover_the_question_from_the_only_table_without_asking_for_a_column_or_a_model_choice(
    tmp_path,
):
    path, ref, board, seen, call, _, _ = room(tmp_path)
    row = source(path, ref, TABLE)
    plan, _ = propose(call, GOAL)
    assert plan["ready"] and plan["kind"] == "group_tool" and plan["limit"] == 4
    assert plan["source"]["id"] == row["id"]
    assert all(field in plan["message"] for field in ("设备", "时延", "耗时", "两人"))
    assert not seen and not board.thread


def design(body, index=0):
    return dict(
        fault=body["response_format"]["schema"]["properties"]["fault"]["enum"][index], shape="奇数条"
    )


def test_exact_four_call_authority_is_enough_and_never_spills_to_other_work(tmp_path):
    path, ref, board, seen, call, _, _ = room(tmp_path)
    source(path, ref, TABLE)
    plan, args = propose(call, GOAL, limit=4)
    assert plan["ready"] and plan["limit"] == args["limit"] == 4
    for value in (True, 3, 4.0):
        with pytest.raises(ValueError):
            propose(call, GOAL, limit=value)
    for other in (
        "请生成一篇读书会短文。",
        "请本机团队根据项目样例，生成按设备计算耗时的 Python 工具。",
    ):
        with pytest.raises(ValueError):
            propose(call, other, limit=4)
    with pytest.raises(ValueError):
        call("start", **dict(args, limit=5))
    assert not seen and board.thread is None and not call()["current"]


def decide(body, wrong=False):
    text = body["messages"][1]["content"]
    expected = re.search("参考值为 ([^。]+)", text)[1]
    items = re.findall(r"([甲乙])　.+?　开发读数 (\S+)　自检读数 ([^\n]+)", text)
    assert len(items) == 2 and items[0][1] != items[1][1] and items[0][2] != items[1][2]
    pick = next(row for row in items if (row[1] == expected) != wrong)
    reply = dict(choice=pick[0], value=pick[2], verdict="通过")
    schema = body["response_format"]["schema"]
    if "a_fit" in schema["properties"]:
        direct = "record" in schema["properties"]
        assert schema["required"] == [
            "a_fit",
            "b_fit",
            *(["record"] if direct else ["choice", "value"]),
            "verdict",
        ]
        if direct:
            quotes = [s for s in text.splitlines() if "　开发读数 " in s and "　自检读数 " in s]
            assert len(quotes) == 2 and schema["properties"]["record"]["enum"] == [*quotes, "暂缓"]
            selected = next(s for s in quotes if s.startswith(pick[0] + "　"))
            assert selected.endswith("　自检读数 " + pick[2])
            reply = dict(record=selected, verdict="通过")
        assert all(
            schema["properties"][field]["enum"] == ["相符", "不符", "暂缓"]
            for field in ("a_fit", "b_fit")
        )
        readings = {row[0]: row[1] for row in items}
        reply.update(
            a_fit="相符" if readings["甲"] == expected else "不符",
            b_fit="相符" if readings["乙"] == expected else "不符",
        )
    return reply


def other(body):
    return design(body, 1)


def launch(tmp_path, table=TABLE, replies=(design, other, decide), *, goal=GOAL, inline=False):
    def reply(stage, n):
        item = replies[n - 1]
        return item(seen[-1][1]) if callable(item) else item

    path, ref, _, seen, call, _, finish = room(tmp_path, reply)
    if inline:
        goal += "\n" + table
    else:
        source(path, ref, table)
    plan, args = propose(call, goal)
    assert plan["ready"] and not seen, plan["message"]
    call("start", **args)
    result = finish()
    assert result == call()["current"]
    return path, call, seen, result


PERCENT = UNIQUE.replace("有效速率", "有效速率(%)")
PERCENT = "\n".join((row + "00" if row[-1].isdigit() else row) for row in PERCENT.splitlines())


@pytest.mark.parametrize(
    "table,rule",
    [
        (TABLE, ["single", "mean", 0]),
        (UNIQUE, ["group", "sum", 0, "/", 1]),
        (PERCENT, ["group", "sum", 0, "/", 1]),
    ],
)
def test_blind_tests_compare_actual_readings_and_download_recovers_both_checks(tmp_path, table, rule):
    path, call, seen, r = launch(tmp_path, table)
    assert r["status"] == "delivered" and r["calls"] == 3, r["reason"]
    assert r["goal"].rstrip("。") == GOAL.rstrip("。") and r["limit"] == 4
    study = r["group_result"]
    trials = study["trials"]
    assert trials["inferred"] and study["rule"] == rule and study["checked"]
    assert trials["review"]["accepted"] and trials["review"]["proof"] == study["proof"]
    report = trials["review"]
    assert not report["disputed"] and report["judgments"][report["choice"]] == "相符"
    assert "逐项判断" in r["artifact"]["text"]
    assert (
        report["record"] in r["artifact"]["text"]
        and report["record"] in seen[-1][1]["messages"][1]["content"]
    )
    assert report["comparison"][report["choice"]]["delta"] == "0"
    assert "本机独立复算" in r["artifact"]["text"]
    assert (
        seen[0][1]["messages"] == seen[1][1]["messages"] and seen[0][1]["model"] != seen[1][1]["model"]
    )
    assert "程序从开发样例" in r["artifact"]["text"] and "算法来自明确目标" not in r["artifact"]["text"]
    assert all(x not in encode(seen) for x in ("未开放", "7041", "7043", "917123", "待处理"))
    assert len(trials["examples"]) == len({e["fault"] for e in trials["examples"]}) == 2
    for e in trials["examples"]:
        assert e["witness"]["expected"] != e["witness"]["wrong"] and e["value"] != e["altered"]
        assert e["alternate"] != rule and all(len(x) == len(study["header"]) - 2 for x in e["input"])
    with database(path) as s:
        run = s.by_id("mission", r["id"])
        assert run["flow"] == data.DISCOVERY
        program, info = group_reuse.recover(s, run, s.last("mission_end", str(run["id"])))
        assert info["member_tests"] == 2 and len(program.checks) == 5
        assert program.source == r["artifact"]["source"] and portable.inventory(s)
    assert call()["current"] == r and len(seen) == 3


@pytest.mark.parametrize(
    "goal",
    [
        "请从这张表里找出计算规律，做成可复用的 Python 小工具。",
        "帮我把这张表的计算规律做成可反复使用的工具",
        "用项目数据推导公式并生成脚本",
        "请本机团队根据项目样例，归纳计算规则，写成一个可复算的程序。",
    ],
)
def test_simple_paraphrases_read_one_project_table_and_never_launch(tmp_path, goal):
    path, ref, board, seen, call, _, _ = room(tmp_path)
    source(path, ref, TABLE)
    plan, _ = propose(call, goal)
    assert plan["kind"] == "group_tool" and plan["limit"] == 4 and plan["ready"]
    assert not seen and not board.thread


def test_new_review_recomputes_both_readings_and_is_invariant_to_label_order():
    from copy import deepcopy

    from nivri import group_discovery as discovery
    from nivri import group_examples, group_lab

    sheet = data.read(TABLE, None, None)
    _, program = group_lab.train(sheet)
    name, selected = next(iter(discovery.rivals(sheet, program).items()))
    first = group_examples.design(dict(fault=name, shape="奇数条", **selected), sheet, program)
    alt = group_examples.alternate(first)
    other = group_lab.make(alt, sheet.header)
    methods = [(program.name, first["value"]), (other.name, first["altered"])]
    for correct, pair in (("甲", methods), ("乙", methods[::-1])):
        options = dict(zip(("甲", "乙"), pair, strict=True))
        packet, totals = discovery.paired(first, sheet, program, alt, options)
        assert totals[correct]["matched"] == totals[correct]["total"] == 3
        assert totals[correct]["delta"] == "0"
        rival = "乙" if correct == "甲" else "甲"
        assert totals[rival]["matched"] < 3 and totals[rival]["delta"] != "0"
        assert "7043" not in packet and "917123" not in packet
        assert program.proof not in packet
        for field in ("expected", "wrong", "rows", "group"):
            lied = deepcopy(first)
            lied["witness"][field] = "G999"
            with pytest.raises(ValueError):
                discovery.paired(lied, sheet, program, alt, options)
        with pytest.raises(ValueError):
            discovery.paired(dict(first, value="9999"), sheet, program, alt, options)


@pytest.mark.parametrize("previous", [data.DISCOVERY_V1, data.DISCOVERY_V2, data.DISCOVERY_V3])
def test_old_discovery_replays_without_upgrading_prompts_or_recontacting_members(
    tmp_path, monkeypatch, previous
):
    from nivri import group_team

    current = group_team.protocol
    with monkeypatch.context() as mock:
        mock.setattr(group_team, "protocol", lambda *args, **kwargs: previous)
        path, call, seen, result = launch(tmp_path)
    assert current(GOAL, 4) == data.DISCOVERY
    assert current(GOAL, 4, previous) == previous
    report = result["group_result"]["trials"]["review"]
    assert ("comparison" in report) == (previous != data.DISCOVERY_V1)
    assert ("组相符" in encode(seen)) == (previous == data.DISCOVERY_V2)
    assert result["status"] == "delivered" and "record" not in report
    assert (
        ("a_fit" in encode(seen))
        == ("judgments" in report)
        == ("逐项判断" in result["artifact"]["text"])
        == (previous == data.DISCOVERY_V3)
    )
    before = list(seen)
    assert call()["current"] == result and seen == before
    with database(path) as s:
        assert portable.inventory(s)[-1]["state"] == "delivered"


@pytest.mark.parametrize(
    "goal",
    [
        "请只讨论能否找出计算规律，做成以后能用的工具。",
        "先别找出计算规律，做成以后能用的工具。",
        "如何找出计算规律，做成以后能用的工具？",
        "找出计算规律，做成以后能用的工具并上传。",
        "找出计算规律，做成以后能用的工具，改写后删除文件。",
        "找出计算规律，做成以后能用的工具并运行陌生程序",
        "假设要找出计算规律，做成以后能用的工具。",
        "找出计算规律，做成以后能用的工具，使用订阅。",
    ],
)
def test_questions_deferral_and_extra_operations_never_get_an_enabling_proof(tmp_path, goal):
    path, ref, board, seen, call, _, _ = room(tmp_path)
    source(path, ref, TABLE)
    assert not data.discovering(goal)
    with pytest.raises(ValueError):
        propose(call, goal)
    assert not seen and not board.thread and not call()["current"]


def test_distinguish_equally_good_formulas_before_opening_cases(tmp_path):
    path, ref, board, seen, call, _, _ = room(tmp_path)
    source(path, ref, RAW)
    plan, args = propose(call, GOAL)
    assert not plan["ready"] and not args["proof"] and "留出组尚未开启" in plan["message"]
    assert "例如按 流量、时长" in plan["message"] and plan["message"].count(" 得 ") == 2
    with pytest.raises(ValueError):
        call("start", **args)
    assert not seen and not board.thread and not call()["current"]


def test_different_tables_require_a_choice_even_if_only_one_is_explainable(tmp_path):
    path, ref, board, seen, call, _, _ = room(tmp_path)
    source(path, ref, RAW, "未定")
    row = source(path, ref, TABLE, "已知")
    plan, args = propose(call, GOAL)
    assert not plan["ready"] and not args["proof"] and len(plan["choices"]) == 2
    ref1 = next(k["hash"] for k in plan["choices"] if k["id"] == row["id"])
    plan, args = propose(call, GOAL, source_ref=ref1)
    assert plan["ready"] and plan["source"]["id"] == row["id"]
    with pytest.raises(ValueError):
        call("start", **dict(args, source_ref=None))
    assert not seen and not board.thread


def test_duplicate_assignments_revise_only_one_test_and_keep_the_other(tmp_path):
    _, _, seen, r = launch(tmp_path, inline=True, replies=(design, design, design, decide))
    assert r["status"] == "delivered" and r["calls"] == 4
    assert [s[0] for s in seen] == ["独立设计测试", "独立设计测试", "补充不同反例", "对照程序复核"]
    t = r["group_result"]["trials"]
    assert t["revision"]["fault"] != t["author"]["fault"] == t["critic"]["fault"]
    assert t["examples"][0]["receipt"] == t["revision"]["receipt"]
    assert t["examples"][1]["receipt"] == t["critic"]["receipt"]


def mixed(body):
    # Both judgments and the choice are correct. The readback belongs to the other trace.
    reply = decide(body)
    rival = decide(body, True)
    if "record" in reply:
        prefix, sep, _ = reply["record"].rpartition("　自检读数 ")
        reply["record"] = prefix + sep + rival["record"].rpartition(sep)[2]
    else:
        reply["value"] = rival["value"]
    return reply


def test_old_split_record_can_still_be_diagnosed_but_not_reapproved(tmp_path, monkeypatch):
    from nivri import group_team

    with monkeypatch.context() as mock:
        mock.setattr(group_team, "protocol", lambda *args, **kwargs: data.DISCOVERY_V3)
        _, call, seen, result = launch(tmp_path, replies=(design, design, other, mixed))
    assert result["code"] == "group_trial_incorrect" and not result["artifact"]
    report = result["group_result"]["trials"]["review"]
    assert (
        not report["disputed"]
        and report["choice"] == report["expected"]
        and report["value"] != report["result"]
    )
    assert not result["group_result"]["checked"] and call()["current"] == result and len(seen) == 4


@pytest.mark.parametrize(
    "responses,reason",
    [
        ((design, dict(fault="暂缓", shape="暂缓")), "missing"),
        ((design, other, lambda b: decide(b, True)), "incorrect"),
        ((design, other, mixed), "unsigned"),
        ((design, other, lambda b: dict(decide(b), record="暂缓")), "incorrect"),
        ((design, other, lambda b: dict(decide(b), record=decide(b)["record"][0])), "unsigned"),
        ((design, other, lambda b: dict(decide(b), record=decide(b)["record"] + "0")), "unsigned"),
        ((design, other, lambda b: dict(decide(b), value="0")), "unsigned"),
        ((design, other, lambda b: dict(decide(b), verdict="退回")), "rejected"),
        ((design, other, lambda b: dict(decide(b), verdict="暂缓")), "rejected"),
        ((design, other, dict(verdict="通过")), "unsigned"),
        ((design, other, lambda b: dict(decide(b), a_fit="相符", b_fit="相符")), "conflict"),
        ((design, other, lambda b: dict(decide(b), a_fit="不符", b_fit="不符")), "conflict"),
        ((design, other, lambda b: dict(decide(b), a_fit="暂缓")), "conflict"),
        (
            (
                design,
                other,
                lambda b: {k: v for k, v in decide(b).items() if k not in ("a_fit", "b_fit")},
            ),
            "unsigned",
        ),
    ],
)
def test_superficial_and_invalid_approvals_do_not_unlock_the_holdout(tmp_path, responses, reason):
    _, _, seen, r = launch(tmp_path, replies=responses)
    assert not r["artifact"] and not r["group_result"]["checked"]
    assert r["code"] == "group_trial_" + reason and len(seen) == len(responses)
    if reason == "conflict":
        v = r["group_result"]["trials"]["review"]
        assert v["choice"] == v["expected"] and v["value"] == v["result"] and v["verdict"] == "通过"
        assert v["disputed"] and not v["accepted"]
    (row,) = delivery_library.action(tmp_path, {"op": "delivery_list"})["rows"]
    assert row["diagnosis"] == group_trials.REASONS[r["code"]]
    assert not row["ready"] and not row["outcome"] and "filename" not in row
    assert "7043" not in encode(row) and "review" not in row and "comparison" not in row
    for op in ("delivery_open", "delivery_download"):
        with pytest.raises(ValueError):
            delivery_library.action(
                tmp_path, dict(op=op, **{k: row[k] for k in ("slot", "number", "check")})
            )
    assert len(seen) == len(responses)


def test_no_guessing_a_declared_operation_from_conflicting_values(tmp_path):
    _, _, _, seen, call, _, _ = room(tmp_path)
    with pytest.raises(ValueError, match="参考值"):
        propose(call, GOAL + "\n" + TABLE.replace("时延,耗时", "时延,最大时延"))
    assert not seen


def test_wrong_unseen_label_blocks_even_a_fully_approved_program(tmp_path):
    _, _, seen, r = launch(tmp_path, TABLE.replace("7043", "7044"))
    assert r["code"] == "group_mismatch" and not r["artifact"] and r["group_result"]["checked"]
    assert "7044" not in encode(seen)
    (row,) = delivery_library.action(tmp_path, {"op": "delivery_list"})["rows"]
    assert "没有通过留出核对" in row["diagnosis"] and "7044" not in encode(row)


@pytest.mark.parametrize(
    "action,key",
    [
        ("group_hypothesis", "options"),
        ("group_hypothesis", "proof"),
        ("group_case_request", "operator"),
        ("group_case_result", "result"),
        ("group_freeze", "proof"),
    ],
)
def test_modified_evidence_disables_retrieval_without_calls(tmp_path, action, key):
    path, call, seen, r = launch(tmp_path)
    row = next(e for e in r["events"] if e["action"] == action)
    modify(path, row["id"], lambda e: e.update({key: "tampered"}))
    after = call()["current"]
    assert after["code"] == "group_invalid" and not after["artifact"] and len(seen) == 3
    with database(path) as s, pytest.raises(ValueError):
        portable.inventory(s)


def test_new_data_can_use_the_exact_discovered_tool_without_another_prompt(tmp_path):
    from test_group_reuse import CSV, files

    path, call, seen, r = launch(tmp_path)
    preview, args = propose(call, "按设备计算耗时。\n" + CSV)
    assert preview["reuse"]["origin"] == r["id"] and preview["limit"] == 0
    call("start", **args)
    result = call()["current"]
    assert result["status"] == "delivered" and result["calls"] == 0
    assert len(seen) == 3 and result["reuse"]["member_tests"] == 2
    assert [e["value"] for e in result["group_result"]["observations"]] == ["19/4", "93/10"]
    new, old = files(result), files(r)
    for name in ("tool.py", "example.csv", "expected.csv"):
        assert new[name] == old[name]
    with database(path) as s:
        assert len(portable.inventory(s)) == 2


@pytest.mark.parametrize("at", ["group_hypothesis", "group_case_request", "group_freeze"])
def test_a_durable_resumption_does_not_repeat_the_original_blind_cases(tmp_path, at):
    import subprocess
    import sys
    from pathlib import Path

    from test_group_trials import AUTHOR, CHILD, CRITIC

    def fixture(stage, n):
        if stage == "对照程序复核":
            return decide(seen[-1][1])
        return AUTHOR if n == 1 else CRITIC

    path, ref, _, seen, call, _, finish = room(tmp_path, fixture)
    source(path, ref, TABLE)
    _, cmd = propose(call, GOAL)
    child = CHILD.replace(
        "text=sys.argv[4]", "text=(sys.argv[4] if body['model'].endswith('1') else sys.argv[5])"
    )
    rc = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            child,
            str(Path(__file__).resolve().parents[1]),
            str(path),
            at,
            encode(AUTHOR),
            encode(CRITIC),
        ],
        input=encode(dict(op="mission_start", **ref, **cmd)).encode(),
        cwd=tmp_path,
        check=False,
        timeout=28,
    )
    assert rc.returncode == 71
    status = call()
    prior = status["current"]
    assert prior["resumable"] and prior["calls"] == (0 if at == "group_hypothesis" else 2)
    call("resume", run=prior["id"], stamp=status["stamp"])
    result = finish()
    assert result["status"] == "delivered" and result["calls"] == prior["calls"] + len(seen) == 3
    assert seen[-1][0] == "对照程序复核"


def test_an_absent_reviewer_never_becomes_a_self_review(tmp_path):
    path, ref, board, seen, call, _, _ = room(tmp_path, same=True)
    source(path, ref, TABLE)
    with pytest.raises(ValueError, match="不同本机模型"):
        propose(call, GOAL)
    assert not seen and not board.thread


def test_preview_fails_after_one_source_correction(tmp_path):
    from test_source_revisions import revise

    path, ref, board, seen, call, _, _ = room(tmp_path)
    row = source(path, ref, TABLE)
    _, cmd = propose(call, GOAL)
    revise(path, ref, row["id"], TABLE.replace("7043", "7000"))
    with pytest.raises(ValueError):
        call("start", **cmd)
    assert not seen and not board.thread and not call()["current"]


def test_fields_and_rows_may_not_relax_previous_negative_cases(tmp_path):
    _, _, board, seen, call, _, _ = room(tmp_path)
    for table in (
        TABLE.replace("设备,时延,耗时", "设备,时延,时延"),
        TABLE.replace("7041", "=1+2"),
        "类型,数值\n一,2",
    ):
        with pytest.raises(ValueError):
            propose(call, GOAL + "\n" + table)
    assert not seen and not board.thread
