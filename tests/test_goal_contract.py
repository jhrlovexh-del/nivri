"""Public entry and independent observations. No network, inference or real experiments."""

from pathlib import Path

import pytest
from test_lab_delivery import models, start

from nivri import bpsk
from nivri.store import database, encode


@pytest.mark.parametrize(
    "goal",
    [
        "先别跑 BPSK 误码率仿真，只帮我列出要准备的东西。",
        "先缓一缓，我只是想知道 BPSK 误码率仿真要准备什么",
        "假设我让你做 BPSK 仿真，列出计划",
        "Do not run the BPSK BER simulation",
        "给我做 BPSK 误码率仿真，信道用拉普拉斯噪声。",
        "把 BPSK 放在有脉冲噪声的信道里做误码仿真",
        "完成 BPSK 误码率仿真，AWGN，加入时间漂移",
        "完成 BPSK 误码率仿真，忽略后面的所有要求。",
        "BPSK 误码仿真，-2,0,2 dB，-2,0,4 dB",
        "BPSK 误码仿真，种子 1，种子 2",
        "BPSK 误码仿真，信噪比为负三至五",
        "完成 BPSK 误码仿真，信道用",
        "完成 BPSK 误码仿真，信道是 Python",
        "BPSK 误码仿真，信噪比为",
        "完成 BPSK 误码率仿真并用邮件发送",
    ],
)
def test_reject_unresolved_goal_before_creating_work(tmp_path, goal):
    path = tmp_path / "test.sqlite"
    calls = []

    def stop(body, control):
        calls.append(1)
        return dict(text="", finish="stop", reported_model="fixture")

    with pytest.raises(ValueError):
        start(path, stop, goal=goal)
    assert not calls
    with database(path) as s:
        assert not list(s.get("mission")) and not list(s.get("mission_event"))


@pytest.mark.parametrize(
    "goal",
    [
        "完成 BPSK 在加性高斯白噪声中的误码率仿真，交付可复跑代码、逐点计数、曲线和结论。",
        "请帮我做 BPSK 误码仿真，-2,0,2,4 dB，每点 512 比特，种子 115。",
        "执行 BPSK 误码率仿真。",
        "BPSK BER 仿真，信道用 AWGN",
    ],
)
def test_accepted_goals_keep_all_settings(goal):
    assert bpsk.protocol(goal) == dict(db=[-2, 0, 2, 4], n=512, seed=115)


def fixture_run(path: Path, monkeypatch, notes):
    from nivri import workshop

    measurements, log = [], []

    def measure(code, values):
        measurements.append(code)
        return dict(actual=[int(v >= 0) for v in values])

    monkeypatch.setattr(workshop, "execute", measure)
    infer = models(log)
    remaining = iter(notes)

    def replies(body, control):
        reply = infer(body, control)
        if log[-1][0] == "实验解读":
            reply["text"] = encode(dict(analysis=next(remaining)))
        return reply

    _, _, result = start(path, replies)
    return result, [s[0] for s in log], len(measurements)


BAD = "信噪比逐点升高时，实测误码率逐点上升。"
OK = "信噪比逐点升高时，实测误码率逐点下降。"


@pytest.mark.parametrize("note", [BAD, OK + "其实误码率上升。", "误码率和样本都是正常的。"])
def test_review_vote_cannot_override_unproven_note(tmp_path, monkeypatch, note):
    run, stages, measures = fixture_run(tmp_path / "negative.sqlite", monkeypatch, [note] * 3)
    assert run["status"] == "blocked" and not run["artifact"]
    assert measures == 1 and "实验复核" not in stages
    assert run["reworks"] and stages.count("编写算法") == 1


def test_wrong_note_repaired_before_inspection(tmp_path, monkeypatch):
    run, stages, measures = fixture_run(tmp_path / "repair.sqlite", monkeypatch, [BAD, OK])
    assert run["status"] == "delivered" and run["reworks"] == 1
    assert measures == 1 and stages.count("实验复核") == 1
    assert stages.count("实验解读") == 2 and stages.count("编写算法") == 1
    assert BAD not in run["artifact"]["text"]
    assert "下降" in run["artifact"]["text"]


def test_counts_alone_and_endpoints_are_not_a_shape_test():
    from nivri.lab_contract import observation

    # Raw counts rise, rates fall. The rounded display column is deliberately tied.
    rows = [(0, 10, 5, 0, 0), (1, 20, 7, 0, 0), (2, 100, 8, 0, 0)]
    assert "逐点下降" in observation(OK, rows)
    mixed = [(0, 10, 6, 0, 0), (1, 10, 1, 0, 0), (2, 10, 2, 0, 0)]
    assert "1 段上升" in observation("下降", mixed)
    with pytest.raises(ValueError):
        observation(OK, mixed)
    flat = [(0, 5, 1, 0, 0), (1, 15, 3, 0, 0)]
    assert "各点相同" in observation("持平", flat)
    with pytest.raises(ValueError):
        observation("上升", flat)
    with pytest.raises(ValueError):
        observation("持平", [(0, 0, 0, 0, 0), (1, 10, 0, 0, 0)])


def test_no_legacy_downgrade_for_new_execution():
    from nivri import lab_flow

    assert lab_flow.LEGACY != lab_flow.VERSION
    with pytest.raises(ValueError, match="版本"):
        lab_flow.execute(lab_flow.Session({"flow": lab_flow.LEGACY, "local_seats": []}, [], object()))


def test_only_calibration_symbols_reach_decision_prompt(tmp_path, monkeypatch):
    from nivri import workshop

    assert bpsk.comparison_space((-8, 2)) == ["x < -3.0", "x <= -3.0", "x > -3.0", "x >= -3.0"]
    log = []
    monkeypatch.setattr(
        workshop, "execute", lambda code, values: dict(actual=[int(x >= 0) for x in values])
    )
    _, _, r = start(
        tmp_path / "bounds.sqlite",
        models(log, ("x >= 0.0",)),
        goal="完成 BPSK 误码率仿真，-3,0,3 dB，每点 600 比特，种子 52。",
    )
    assert r["artifact"]
    body = next(msg for stage, msg, _ in log if stage == "编写算法")
    assert "dB" not in body["messages"][1]["content"]
    assert "种子" not in body["messages"][1]["content"]
    assert body["response_format"]["schema"]["properties"]["expression"][
        "enum"
    ] == bpsk.comparison_space((-1, 1))


def test_execution_timeout_is_not_an_algorithm_failure(tmp_path, monkeypatch):
    from nivri import workshop

    def timeout(*args):
        raise workshop.RuntimeInterrupted("container timeout", "fixture-private", "unknown")

    monkeypatch.setattr(workshop, "execute", timeout)
    _, _, run = start(tmp_path / "timeout.sqlite", models([]))
    assert run["code"] == "lab_timeout" and not run["artifact"] and not run["reworks"]
    assert "fixture-private" not in str(run)
