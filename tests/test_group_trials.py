"""Explicit operators belong to the goal. Workers choose concrete tests, never the answer."""

import ast
import base64
import io
import re
import subprocess
import sys
import zipfile
from fractions import Fraction as F
from pathlib import Path

import pytest
from test_document_trace import modify
from test_goal_routing import propose, source
from test_group_team import TABLE
from test_selection_interruption import CHILD
from test_selection_team import room

from nivri import group_data as data
from nivri import group_examples as examples
from nivri import group_lab as lab
from nivri import group_named as named
from nivri import group_trials as trials
from nivri import portable, staging
from nivri.store import database, encode

GOAL = "请本机团队根据项目样例，生成按设备计算平均时延的 Python 工具。"
RAW = TABLE.replace("时延,耗时", "时延,平均时延")
AUTHOR = dict(fault="合计", shape="重复读数")
CRITIC = dict(fault="中位数", shape="奇数条")


def sign(body, wrong=False):
    text = body["messages"][1]["content"]
    readings = re.findall(r"([甲乙])　(.+?)　算得 ([^\n]+)", text)
    assert len(readings) == 2
    choice, _, value = next(row for row in readings if (row[1] == "时延的平均") != wrong)
    return dict(choice=choice, value=value, verdict="通过")


def trial_room(tmp, replies):
    path, ref, board, seen, call, start, finish = room(tmp)

    def answer(body, control):
        stage = body["messages"][0]["content"].split("】")[0][1:]
        seen.append((stage, body))
        index = len(seen) - 1
        if stage == trials.BLIND:
            index = {"local-18111": 0, "local-18113": 1}[control.config.model]
        item = replies[index]
        answer = item(body) if callable(item) else item
        return dict(
            text=encode(answer),
            finish="stop",
            reported_model=control.config.model,
            prompt_tokens=48,
            completion_tokens=12,
        )

    board.runtime.infer = answer
    return path, ref, board, seen, call, start, finish


def run(tmp, replies=(AUTHOR, CRITIC, sign), raw=RAW):

    path, ref, board, seen, call, _, finish = trial_room(tmp, replies)
    source(path, ref, raw)
    plan, cmd = propose(call, GOAL)
    assert plan["limit"] == 4 and "团队设计反例" in plan["title"] and not seen
    call("start", **cmd)
    result = finish()
    assert call()["current"] == result
    return path, seen, result, call


def test_distinct_blind_mistakes_are_real_selfchecks_that_kill_wrong_implementations(tmp_path):
    path, seen, r, call = run(tmp_path)
    assert r["status"] == "delivered", r["reason"]
    assert [s for s, _ in seen] == [trials.BLIND, trials.BLIND, trials.REVIEW]
    assert seen[0][1]["messages"] == seen[1][1]["messages"]
    assert {body["model"] for _, body in seen[:2]} == {"local-18111", "local-18113"}
    assert seen[-1][1]["model"] == "local-18113"
    assert all(not body["cache_prompt"] for _, body in seen)
    assert all(
        x not in encode(seen)
        for x in ("未开放甲", "7041", "7043", "7045", "917123", "仅本人", "待处理")
    )
    result = r["group_result"]
    t = result["trials"]
    assert t["review"]["accepted"] and t["review"]["proof"] == result["proof"]
    assert [x["fault"] for x in t["examples"]] == ["合计", "中位数"]
    assert [x["receipt"] for x in t["examples"]] == [t["author"]["receipt"], t["critic"]["receipt"]]
    assert "算法来自明确目标" in r["artifact"]["text"]
    assert "未调用模型" not in r["artifact"]["text"]
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(r["artifact"]["archive"]))) as z:
        src = z.read("tool.py").decode()
        test = z.read("example.csv")
        expected = z.read("expected.csv")
        assert all(f"g{i},".encode() in expected for i in (4, 5))
    checks = next(
        ast.literal_eval(node.value)
        for node in ast.parse(src).body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "EXAMPLES"
    )
    assert len(checks) == 5
    tool = tmp_path / "generated.py"
    tool.write_text(src, "utf8")
    cmd = [sys.executable, "-I", "-B", str(tool)]
    assert subprocess.check_output(cmd, input=test, timeout=6) == expected
    for (rows, value), case, operation in zip(
        checks[3:], t["examples"], ("sum", "median"), strict=True
    ):
        assert [list(row) for row in rows] == case["input"] and value == case["value"] != case[
            "altered"
        ]
        changed = src.replace("return mean(c0)", "return " + operation + "(c0)")
        assert changed != src
        mutant = tmp_path / (operation + ".py")
        mutant.write_text(changed, "utf8")
        test_run = subprocess.run(
            [sys.executable, "-I", "-B", str(mutant), "--check"],
            capture_output=True,
            check=False,
            timeout=6,
        )
        assert test_run.returncode and b"self-check failed" in test_run.stderr
    dest = tmp_path / "trials.jsonl"
    inventory = portable.export_checked(path, dest)["deliveries"]
    assert (
        staging.stage(dest, tmp_path / "copy", expected=inventory["proof"])["deliveries"] == inventory
    )
    assert call()["current"]["artifact"]["archive"] == r["artifact"]["archive"] and len(seen) == 3


def test_duplicate_objection_triggers_one_actual_reassignment(tmp_path):
    _, seen, result, _ = run(tmp_path, (AUTHOR, AUTHOR, CRITIC, sign))
    assert result["status"] == "delivered" and result["calls"] == 4 and result["reworks"] == 1
    assert [stage for stage, _ in seen] == [trials.BLIND, trials.BLIND, trials.REVISE, trials.REVIEW]
    assert "合计" not in seen[2][1]["response_format"]["schema"]["properties"]["fault"]["enum"]
    t = result["group_result"]["trials"]
    assert t["author"]["fault"] == t["critic"]["fault"] == "合计"
    assert t["examples"][0]["receipt"] == t["revision"]["receipt"] != t["author"]["receipt"]
    assert t["examples"][1]["receipt"] == t["critic"]["receipt"]


@pytest.mark.parametrize(
    "replies,reason",
    [
        ((AUTHOR, AUTHOR, AUTHOR), "trial_missing"),
        ((dict(fault="平均", shape="单个大值"), CRITIC), "trial_missing"),
        ((AUTHOR, dict(fault="暂缓", shape="偶数条")), "trial_missing"),
        ((AUTHOR, CRITIC, lambda b: sign(b, True)), "trial_incorrect"),
        ((AUTHOR, CRITIC, lambda b: dict(sign(b), value=sign(b, True)["value"])), "trial_incorrect"),
        ((AUTHOR, CRITIC, dict(verdict="通过")), "trial_unsigned"),
        ((AUTHOR, CRITIC, lambda b: dict(sign(b), verdict="退回")), "trial_rejected"),
        ((AUTHOR, CRITIC, lambda b: dict(sign(b), verdict="暂缓")), "trial_rejected"),
    ],
)
def test_empty_duplicate_or_superficial_review_never_opens_tests(tmp_path, replies, reason):
    path, seen, r, _ = run(tmp_path, replies)
    assert r["code"] == "group_" + reason and not r["artifact"] and not r["group_result"]["checked"]
    assert len(seen) == len(replies)
    with database(path) as s:
        assert portable.inventory(s)


@pytest.mark.parametrize("team", [True, False])
def test_conflicting_measurement_is_not_reinterpreted_as_another_algorithm(tmp_path, team):
    _, _, board, seen, call, _, _ = room(tmp_path)
    goal = GOAL if team else GOAL.replace("本机团队", "")
    with pytest.raises(ValueError, match="第 2、3、4 行算得 4，参考值为 3"):
        propose(call, goal + "\n" + RAW.replace("甲,1,4", "甲,1,3"))
    assert not seen and not board.thread and not call()["current"]


def test_explicit_requirement_does_not_weaken_holdout(tmp_path):
    path, seen, r, _ = run(tmp_path, raw=RAW.replace("7043", "7044"))
    assert r["code"] == "group_mismatch" and r["group_result"]["checked"] and not r["artifact"]
    assert "7044" not in encode(seen)


@pytest.mark.parametrize(
    "stage,field",
    [("group_case_request", "operator"), ("group_case_result", "request"), ("group_freeze", "proof")],
)
def test_mutant_records_cannot_be_spliced(tmp_path, stage, field):
    path, seen, r, call = run(tmp_path)
    action = next(e for e in r["events"] if e["action"] == stage)
    modify(path, action["id"], lambda payload: payload.update({field: "other"}))
    current = call()["current"]
    assert current["status"] == "blocked" and not current["artifact"] and len(seen) == 3


@pytest.mark.parametrize(
    "name,target,expected",
    [
        ("时延", "中位时延", "median"),
        ("功率mW", "平均功率", "mean"),
        ("费用", "费用合计", "sum"),
        ("温度", "最低温度", "low"),
        ("温度", "最高温度", "high"),
        ("电压", "电压峰峰值", "span"),
        ("数量", "中位距离", None),
        ("A", "平均化指数", None),
        ("A", "最大可能", None),
    ],
)
def test_only_explicit_matching_names(name, target, expected):
    sheet = data.Sheet(("测点", name, target), (), (), ())
    rule = named.declared(sheet)
    assert (rule[1] if rule else None) == expected


@pytest.mark.parametrize(
    "field,target", [("功率mW", "平均功率W"), ("时延ms", "时延平均值s"), ("电压", "最高电压mV")]
)
def test_incompatible_marked_units_are_not_guessed(field, target):
    with pytest.raises(ValueError, match="单位"):
        named.declared(data.Sheet(("设备", field, target), (), (), ()))


def test_every_supported_fault_is_distinguishable_for_every_test_shape():
    sheet = data.read(RAW, "设备", "平均时延")
    for fold in named.TERMS:
        program = lab.make(("single", fold, 0), sheet.header)
        for fault, other in examples.FAULTS.items():
            if other == program.rule:
                continue
            for shape in examples.SHAPES:
                item = examples.design(dict(fault=fault, shape=shape), sheet, program)
                assert item and item["value"] != item["altered"]
                inputs = tuple(tuple(F(n) for n in r) for r in item["input"])
                assert tuple(sorted(inputs)) not in {
                    tuple(sorted(c.rows)) for c in (*sheet.development, *sheet.reserved, *sheet.pending)
                }


def interrupt_trial(path, ref, cmd, when):
    child = CHILD.replace(
        "text=sys.argv[4]", "text=(sys.argv[4] if body['model'].endswith('1') else sys.argv[5])"
    )
    proc = subprocess.run(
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
            when,
            encode(AUTHOR),
            encode(CRITIC),
        ],
        cwd=path.parent,
        input=encode(dict(op="mission_start", **ref, **cmd)).encode(),
        check=False,
        timeout=28,
    )
    assert proc.returncode == 71


@pytest.mark.parametrize("when", ["group_case_request", "group_case_result", "group_freeze"])
def test_durable_case_replay_does_not_resend_assigned_work(tmp_path, when):
    path, ref, board, seen, call, _, finish = room(tmp_path, lambda stage, n: sign(seen[-1][1]))
    source(path, ref, RAW)
    _, cmd = propose(call, GOAL)
    interrupt_trial(path, ref, cmd, when)
    info = call()
    prior = info["current"]
    assert prior["resumable"] and prior["calls"] == 2
    call("resume", run=prior["id"], stamp=info["stamp"])
    r = finish()
    assert r["status"] == "delivered" and r["calls"] == 3 and len(seen) == 1
    assert seen[0][0] == trials.REVIEW
