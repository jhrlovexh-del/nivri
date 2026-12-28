"""Joint disagreement requires real correction, even if the program is right."""

import subprocess
import sys
from pathlib import Path

import pytest
from test_group_calculator import assisted
from test_group_team import CHILD, GOAL, HIT, RIGHT, TABLE, WRONG, modify, propose, review, room, source

from nivri import group_data, group_team, portable
from nivri.store import database, encode


def test_repeated_falsified_choice_must_stop_before_any_final_review(tmp_path):
    _, call, seen, r = assisted(tmp_path, (WRONG, WRONG, HIT, WRONG, RIGHT, review))
    assert r["status"] == "blocked" and r["code"] == "group_unchanged"
    assert len(seen) == r["calls"] == 4
    assert not r["group_result"]["checked"] and not r["artifact"]
    assert call()["current"] == r and len(seen) == 4


PASS = (WRONG, WRONG, HIT, RIGHT, RIGHT, review)


def test_comparisons_use_their_own_errors_with_separate_receipts(tmp_path):
    table = TABLE.replace("丙,11,", "丙,12,").replace("丙,8,", "丙,7,")
    path, call, seen, r = assisted(tmp_path, PASS, table)
    assert r["status"] == "delivered" and r["calls"] == 6
    assert list(x[0] for x in seen) == [
        "算法独答",
        "算法独答",
        "开发反例",
        "算法返工",
        "试算申请",
        "程序复核",
    ]
    team = r["group_result"]["team"]
    author, critic = team["contrasts"]
    assert author["group"] == "G1" and critic["group"] == "G3"
    assert author["expected"] == "4" and critic["expected"] == "8"
    assert author["readings"] != critic["readings"]
    assert "G3" not in encode(seen[3]) and "G1" not in encode(seen[4])
    assert "return mean" not in encode(seen[3]) and "return mean" in encode(seen[4])
    assert all(x not in encode(seen) for x in ("7041", "7043", "917123", "未开放", "待处理"))
    events = {k["id"]: k for k in r["events"]}
    for seat, c, reply in (
        ("author", author, team["revision"]["receipt"]),
        ("critic", critic, team["calculation"]["selection"]),
    ):
        assert c["choice"] == team[seat]["receipt"] and c["role"] == team[seat]["role"]
        assert c["selected"] == RIGHT["algorithm"] and c["matched"]
        assert c["selection"] == reply and c["request"] < c["receipt"] < reply
        assert events[events[reply]["request"]]["parents"] == [c["receipt"]]
        assert (
            events[c["request"]]["choice"] == c["choice"]
            and events[c["receipt"]]["request"] == c["request"]
        )
        assert events[c["receipt"]]["readings"] == c["readings"]
        assert sum(x["value"] == c["expected"] for x in c["readings"]) == 1
    assert not team["calculation"]["independent"] and "在程序对照中改选" in r["artifact"]["text"]
    assert call()["current"] == r and len(seen) == 6
    assert portable.export_checked(path, tmp_path / "verified.jsonl")["deliveries"]


@pytest.mark.parametrize(
    "answer", [dict(algorithm="暂缓"), dict(algorithm="无"), dict(**RIGHT, name="漏项")]
)
@pytest.mark.parametrize("seat", ["author", "critic"])
def test_decline_and_unknown_options_cannot_select_by_default(tmp_path, answer, seat):
    replies = list(PASS)
    index = 3 if seat == "author" else 4
    replies[index] = answer
    _, call, seen, r = assisted(tmp_path, replies)
    assert r["code"] == ("group_unchanged" if index == 3 else "group_declined")
    assert (
        not r["artifact"]
        and not r["group_result"]["checked"]
        and not r["group_result"]["team"]["review"]
    )
    assert not r["group_result"]["team"]["contrasts"][-1]["matched"]
    assert call()["current"] == r and len(seen) == index + 1


def test_trial_is_not_a_review_and_no_one_can_override_holdout(tmp_path):
    _, _, seen, r = assisted(tmp_path, PASS, TABLE.replace("7043", "7044"))
    assert r["code"] == "group_mismatch" and r["group_result"]["checked"] and not r["artifact"]
    assert len(seen) == 6 and "7044" not in encode(seen)


def test_disagreement_survives_author_correction(tmp_path):
    _, _, seen, r = assisted(tmp_path, (WRONG, WRONG, HIT, RIGHT, WRONG))
    assert r["code"] == "group_different" and not r["group_result"]["checked"] and not r["artifact"]
    assert [c["matched"] for c in r["group_result"]["team"]["contrasts"]] == [True, False]
    assert len(seen) == 5


@pytest.mark.parametrize(
    "stage,field",
    [
        ("request", "inputs"),
        ("request", "choice"),
        ("request", "group"),
        ("request", "original"),
        ("request", "candidate"),
        ("request", "role"),
        ("result", "binding"),
        ("result", "request"),
        ("result", "readings"),
    ],
)
def test_modified_comparison_cannot_recreate_a_release(tmp_path, stage, field):
    path, call, seen, r = assisted(tmp_path, PASS)
    event = next(e for e in reversed(r["events"]) if e["action"] == "group_compare_" + stage)
    modify(path, event["id"], lambda d: d.update({field: "changed"}))
    state = call()["current"]
    assert state["code"] == "group_invalid" and not state["artifact"] and len(seen) == 6
    with database(path) as s, pytest.raises(ValueError):
        portable.inventory(s)


def test_archived_calculator_is_replayed_without_injecting_new_prompts(tmp_path, monkeypatch):
    original = group_team.version
    with monkeypatch.context() as patch:
        patch.setattr(
            group_team, "version", lambda limit, previous=None: original(limit, group_data.ASSISTED)
        )
        path, call, seen, r = assisted(tmp_path, PASS)
    assert (
        original(6) == group_data.CONTRAST and original(6, group_data.ASSISTED) == group_data.ASSISTED
    )
    assert "contrasts" not in r["group_result"]["team"]
    assert r["status"] == "delivered" and call()["current"] == r and len(seen) == 6
    with database(path) as s:
        assert portable.inventory(s)


@pytest.mark.parametrize("at", ["group_compare_request", "group_compare_result"])
@pytest.mark.parametrize("ordinal", [1, 2])
def test_restore_after_each_local_tool_commit_never_repeats_a_prompt(tmp_path, at, ordinal):
    def answer(stage, n):
        return review(seen[-1][1]) if stage == "程序复核" else RIGHT

    path, ref, _, seen, call, _, finish = room(tmp_path, answer)
    source(path, ref, TABLE)
    _, cmd = propose(call, GOAL, limit=6)
    fixture = CHILD.replace(
        "text=sys.argv[4]",
        'text=encode(dict(group="G1",value="2")) if "开发反例" in body["messages"][0]["content"] else encode(dict(algorithm="时延的平均")) if "算法返工" in body["messages"][0]["content"] else sys.argv[4]',
    ).replace(
        "if kind==sys.argv[3]:os._exit(71)",
        "if kind==sys.argv[3]:\n        run.breaks=getattr(run,'breaks',0)+1\n        if run.breaks=="
        + str(ordinal)
        + ":os._exit(71)",
    )
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-X",
            "utf8",
            "-c",
            fixture,
            str(Path(__file__).resolve().parents[1]),
            str(path),
            at,
            encode(WRONG),
        ],
        input=encode(dict(op="mission_start", **ref, **cmd)).encode(),
        cwd=tmp_path,
        timeout=25,
        check=False,
    )
    assert result.returncode == 71
    info = call()
    prior = info["current"]
    assert prior["status"] == "interrupted" and prior["resumable"] and not prior["artifact"]
    assert prior["calls"] == ordinal + 2
    call("resume", stamp=info["stamp"], run=prior["id"])
    r = finish()
    assert r["status"] == "delivered" and r["calls"] == 6 and prior["calls"] + len(seen) == 6
    assert [stage for stage, _ in seen] == ["算法返工", "试算申请", "程序复核"][ordinal - 1 :]


def test_two_fields_and_distinct_mistakes_only_show_each_member_their_own_alternative(tmp_path):
    import re
    from fractions import Fraction
    from statistics import mean

    def check(body):
        rows = body["messages"][1]["content"].split("另算一组输入　")[1].splitlines()[0]
        result = mean(Fraction(row.split(",")[0]) for row in re.findall(r"\(([^()]+)\)", rows))
        return dict(value=str(result), verdict="通过")

    lines = TABLE.splitlines()
    data = ["设备,时延,容量,耗时"]
    for i, row in enumerate(lines[1:], 1):
        k, a, b = row.split(",")
        data.append(f"{k},{a},{100 + i},{b}")
    author = dict(algorithm="X的中位数", left="时延", right="—")
    critic = dict(algorithm="X的最小", left="容量", right="—")
    _, _, seen, r = assisted(tmp_path, (author, critic, HIT, RIGHT, RIGHT, check), "\n".join(data))
    assert r["status"] == "delivered" and len(seen) == 6
    team = r["group_result"]["team"]
    for i, wrong in enumerate(["时延的中位数", "容量的最小"]):
        menu = seen[3 + i][1]["response_format"]["schema"]["properties"]
        assert set(menu) == {"algorithm"}
        assert set(menu["algorithm"]["enum"]) == {wrong, "时延的平均", "暂缓"}
        assert team["contrasts"][i]["matched"]


def test_a_correct_independent_proposal_never_receives_an_assisted_comparison(tmp_path):
    _, _, seen, r = assisted(tmp_path)
    assert r["status"] == "delivered" and len(seen) == 5
    assert "contrasts" not in r["group_result"]["team"]
    assert all(not e["action"].startswith("group_compare_") for e in r["events"])
