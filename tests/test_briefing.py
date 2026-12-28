"""No proposal, membership change or revision may detach a brief from its two originals."""

import json
import threading

import pytest
from test_goal_routing import propose, source
from test_selection_direct import room
from test_selection_team import room as team
from test_source_revisions import revise

from nivri import brief_panel as panel
from nivri import portable, provenance, staging
from nivri.store import database, encode

LEFT = "工期：五天\n风险：待核实\n归档：只在本地保存\n无关：不应转交的原文"
RIGHT = "工期：八天\n归档：只在本地保存\n无关：不应转交的原文"
GOAL = "请根据项目证据写一份交接简报。必须包含：工期、风险、归档"
TEAM = GOAL.replace("请", "请团队")
A = dict(item="K1", cite="A1", action="核对口径")
B = dict(item="K2", cite="A2", action="补录缺项")
REVIEW = dict(item="K1", cite="B1", verdict="保留不同优先项")


def sources(path, ref):
    return [source(path, ref, item, "仅本人查看的来源")["id"] for item in (LEFT, RIGHT)]


def test_binding_is_required_before_any_provider_preview(tmp_path):
    path, board, ref, call, _ = room(tmp_path, bound=True)
    for n in range(2):
        with pytest.raises(ValueError, match="两份"):
            propose(call, GOAL)
        source(path, ref, (LEFT, RIGHT)[n])
    plan, cmd = propose(call, GOAL)
    assert plan["kind"] == "brief" and not plan["limit"] and len(plan["extracts"]) == 3
    assert "不应转交" not in encode(plan)
    for external in (False, True):
        args = dict(stamp=call()["stamp"], goal=GOAL, limit=9)
        with pytest.raises(ValueError, match="原件"):
            call(
                "preview" if external else "start",
                **args,
                **({"with_chatgpt": True} if external else {}),
            )
    source(path, ref, LEFT, "无关材料")
    with pytest.raises(ValueError):
        call("start", **cmd)
    assert not board.thread and not call()["history"]


@pytest.mark.parametrize(
    "goal",
    [
        "请根据附件写一份报告",
        "请根据原文写一篇新闻稿",
        "请团队根据项目证据写一份交接简报并发布",
        "请按项目资料撰写总结",
        "请根据项目证据写一份交接简报。附带五条法律建议",
        "如果我要求你按项目证据写一份交接简报呢？",
        "请按项目证据写一份交接简报，暂缓",
        "请根据证据#2和#2写一份交接报告",
    ],
)
def test_never_fall_back_to_an_unbound_document(tmp_path, goal):
    path, board, ref, call, _ = room(tmp_path, bound=True)
    sources(path, ref)
    with pytest.raises(ValueError):
        propose(call, goal)
    assert not board.thread and not call()["history"]


def test_exact_ids_select_two_records_only_and_keep_versions_separate(tmp_path):
    path, board, ref, call, _ = room(tmp_path)
    ids = sources(path, ref)
    extra = source(path, ref, "工期：七天")
    goal = GOAL.replace("项目证据", f"证据 #{ids[0]} 和 #{ids[1]}")
    with pytest.raises(ValueError):
        propose(call, GOAL)
    plan, cmd = propose(call, goal)
    assert plan["ready"] and "七天" not in encode(plan)
    with pytest.raises(ValueError):
        propose(call, goal.replace("请", "请团队"))
    with pytest.raises(ValueError):
        call("start", goal=goal, delivery="brief", material={}, limit=0, stamp=call()["stamp"])
    ticket = call("start", **cmd)
    old = call(**ticket)["current"]
    assert old["status"] == "delivered" and old["calls"] == old["limit"] == 0 and not board.thread
    assert old["artifact"]["open"] == ["工期", "风险"] and not old["artifact"]["team"]
    assert "不应转交" not in old["artifact"]["text"] and "七天" not in old["artifact"]["text"]
    assert [x["state"] for x in old["artifact"]["rows"]] == ["差异", "缺项", "同文"]
    assert f"证据 #{ids[1]} 第 1 行原文　工期：八天" in old["artifact"]["text"]
    revise(path, ref, extra["id"], "工期：两天")
    assert call()["current"] == old
    with database(path) as s:
        withdrawal = provenance.preview(
            s, dict(op="withdraw_evidence", **ref, note=ids[1], why="来源不可靠")
        )
        assert ticket["run"] in withdrawal["linked_goals"]
        provenance.withdraw(s, withdrawal)
    now = call()["current"]
    assert not now["artifact"] and now["status"] == "superseded"
    with pytest.raises(ValueError):
        propose(call, goal)


def test_explicit_revision_stops_preview_and_reopen_preserves_earlier_truth(tmp_path):
    path, board, ref, call, _ = room(tmp_path)
    ids = sources(path, ref)
    goal = "请按项目证据整理一份交接清单"
    initial, cmd = propose(call, goal)
    ticket = call("start", **cmd)
    _, stale = propose(call, goal)
    revise(path, ref, ids[1], RIGHT.replace("八天", "五天"))
    with pytest.raises(ValueError):
        call("start", **stale)
    new, cmd = propose(call, goal)
    assert new["proof"] != initial["proof"]
    current = call(**call("start", **cmd))["current"]
    assert current["artifact"]["open"] == ["风险"] and not current["calls"]
    assert not call(**ticket)["current"]["artifact"] and not board.thread
    transfer = tmp_path / "private.jsonl"
    report = portable.export_checked(path, transfer)["deliveries"]
    assert report["states"] == {"delivered": 1, "superseded": 1} and report["files"] == 2
    assert (
        staging.stage(transfer, tmp_path / "reopen", expected=report["proof"])["deliveries"] == report
    )


@pytest.mark.parametrize(
    "note", ["事项：", "没有标明事项", "工期：三天\n工期：五天", "工期：" + "文" * 245]
)
def test_ambiguous_structure_cannot_silently_discard_lines(tmp_path, note):
    path, _, ref, call, _ = room(tmp_path)
    source(path, ref, LEFT)
    source(path, ref, note)
    with pytest.raises(ValueError):
        propose(call, GOAL)


def paired(tmp_path, replies):
    def answer(stage, n):
        item = replies[n - 1]
        return item() if callable(item) else item

    path, ref, board, seen, call, _, finish = team(tmp_path, answer)
    ids = sources(path, ref)
    plan, cmd = propose(call, TEAM)
    assert plan["limit"] == 5
    ticket = call("start", **cmd)
    return path, ref, board, seen, call, finish, ids, ticket


def test_hidden_first_views_local_correction_and_review_bound_to_original_quote(tmp_path):
    wrong = dict(A, cite="A2")
    path, ref, board, seen, call, finish, ids, ticket = paired(tmp_path, [wrong, B, A, REVIEW])
    result = finish()
    assert [s for s, _ in seen] == [panel.FIRST, panel.FIRST, panel.REPAIR, panel.REVIEW]
    assert all(
        not x["cache_prompt"] and "不应转交" not in encode(x) and "仅本人" not in encode(x)
        for _, x in seen
    )
    assert seen[0][1]["model"] != seen[1][1]["model"]
    assert seen[0][1]["messages"][1] == seen[1][1]["messages"][1]
    assert seen[0][1]["model"] == seen[2][1]["model"] and seen[1][1]["model"] == seen[3][1]["model"]
    assert all(encode(wrong) not in y["messages"][1]["content"] for _, y in seen)
    assert result["status"] == "delivered" and result["calls"] == 4 and result["reworks"] == 1
    group = result["artifact"]["team"]
    assert group["dispute"] and group["first"][0]["error"]
    assert group["author"]["cite"] == "A1" and group["critic"]["item"] == "K2"
    assert (
        "工期：八天" in result["artifact"]["text"]
        and "双方优先项一致" not in result["artifact"]["text"]
    )
    assert call(**ticket)["current"] == result and len(seen) == 4
    out = tmp_path / "handover.jsonl"
    receipt = portable.export_checked(path, out)["deliveries"]
    assert receipt == staging.stage(out, tmp_path / "new", expected=receipt["proof"])["deliveries"]
    with database(path) as s:
        prior = next(r for r in s.get("mission_event", str(result["id"])) if r["action"] == "response")
        obj = json.loads(
            s.conn.execute("select payload from entries where id=?", (prior["id"],)).fetchone()[0]
        )
        obj["text"] = encode(A)
        s.conn.execute("update entries set payload=? where id=?", (encode(obj), prior["id"]))
    changed = call()["current"]
    assert changed["status"] == "blocked" and not changed["artifact"] and len(seen) == 4


def test_request_for_revision_is_followed_by_a_new_review(tmp_path):
    reject = dict(REVIEW, verdict="退回")
    again = dict(item="K2", cite="A2", verdict="通过")
    *_, seen, call, finish, ids, ticket = paired(tmp_path, [A, B, reject, B, again])
    result = finish()
    assert result["status"] == "delivered" and result["calls"] == 5 and result["reworks"] == 1
    assert result["artifact"]["team"]["author"]["item"] == "K2"
    assert [n for n, _ in seen][-3:] == [panel.REVIEW, panel.REVISE, panel.REVIEW]
    assert len(call(**ticket)["history"]) == 1


@pytest.mark.parametrize(
    "replies",
    [
        [A, B, dict(REVIEW, item="K2", cite="A2")],
        [A, B, dict(REVIEW, cite="B2")],
        [A, B, dict(REVIEW, verdict="退回"), A],
        [A, dict(B, action="核对口径"), dict(B, action="核对口径")],
        [dict(A, cite="A2"), B, dict(A, cite="A2")],
        [dict(A, item="K3", cite="A3"), B, dict(A, item="K3", cite="A3")],
    ],
)
def test_bad_quote_unreviewed_work_or_unchanged_revision_cannot_pass(tmp_path, replies):
    _, _, _, seen, _, finish, _, _ = paired(tmp_path, replies)
    result = finish()
    assert result["status"] == "blocked" and result["code"] == panel.BAD
    assert len(seen) == len(replies) and not result["artifact"]


def test_no_release_of_one_answer_and_material_change_stops_next_request(tmp_path):
    started = threading.Event()
    done = threading.Event()

    def pause():
        started.set()
        assert done.wait(15)
        return B

    path, ref, _, seen, call, finish, ids, _ = paired(tmp_path, [A, pause])
    try:
        assert started.wait(8)
        current = call()["current"]
        assert current["status"] == "running" and not current["artifact"]
        replies = [e for e in current["events"] if e["kind"] == "response"]
        assert len(replies) == 1 and replies[0]["sealed"] and not replies[0]["text"]
        revise(path, ref, ids[0], LEFT.replace("五天", "七天"))
    finally:
        done.set()
    result = finish()
    assert not result["artifact"] and result["code"] == "brief_stale" and len(seen) == 2
