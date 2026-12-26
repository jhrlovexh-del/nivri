"""Offline orchestration contracts. Scripted replies test protocol only."""

import asyncio
from threading import Barrier, Event

import httpx
import pytest
from test_web import URL

from nivri.engine import Runtime
from nivri.mission_flow import _deliverable, join_sections, parse_plan, verdict
from nivri.missions import Missions
from nivri.owner import OwnerChanges
from nivri.provider import ProviderError
from nivri.service import execute
from nivri.store import database, encode
from nivri.team import setup
from nivri.web import app_for

GOAL = "请给新生写一份读书会提纲。必须包含：开场、讨论"
PLAN = dict(tasks=[dict(task="写可直接使用的开场白", after=0), dict(task="给出具体讨论问题", after=0)])
DRAFT = "开场：请介绍最近的一本书。\n讨论：你最喜欢的角色是谁？"
FINAL = "开场：请介绍最近的一本书。\n讨论：哪句话最打动你，为什么？请引用原文。"


def bind(s, change):
    gate = OwnerChanges()
    permit = gate.action(s, "personal", dict(op="owner_preview", change=change))["permit"]
    return gate.action(s, "personal", dict(op="owner_confirm", change=change, permit=permit))


def workspace(path, *, same=False, separate=True):
    with database(path) as s:
        setup(s, ["Planner", "Writer", "Examiner"])
        p = execute(
            s,
            dict(
                op="project",
                key="team",
                version="v1",
                goal="do not silently send",
                title="test",
                role=1,
            ),
        )
        for n in (1, 2, 3):
            port = 18110 + (1 if n == 2 and not separate else n)
            target = dict(model="same" if same else f"local-{port}", port=port, tokens=640, timeout=20)
            from nivri.store import digest

            if not s.last("local_target", digest(target)):
                bind(s, dict(op="model_add", **target))
            m = s.last("member", str(n))
            bind(
                s,
                dict(
                    op="binding",
                    role=n,
                    expected=m["id"],
                    mode="model",
                    model_key=digest(target),
                    key="team",
                    project_id=p["id"],
                ),
            )
        return dict(key="team", expected=p["id"])


def scripted(log, *, invalid=False, fail=False):
    def infer(body, control):
        prompt = body["messages"]
        step = prompt[0]["content"].split("】")[0][1:]
        log.append((step, body, control.config.port))
        if fail:
            raise ProviderError("timeout")
        text = {
            "拆解": encode(PLAN),
            "执行": "请引用作者原话，再说明你的理解。",
            "整合": DRAFT,
            "返工": FINAL,
        }.get(step)
        if step == "复核":
            accepted = FINAL.splitlines()[1] in prompt[-1]["content"]
            text = encode(
                dict(
                    line=2,
                    reason="提出了具体的问题，要求引用原文。"
                    if accepted
                    else "请补上依据原文解释理由的要求。",
                    verdict="pass" if accepted else "revise",
                )
            )
            if invalid:
                text = "通过"
        assert text, step
        return dict(
            text=text,
            finish="stop",
            reported_model=control.config.model,
            prompt_tokens=10,
            completion_tokens=20,
        )

    return infer


def test_one_goal_runs_the_entire_team_without_per_step_commands(tmp_path):
    ref = workspace(tmp_path / "personal.sqlite3")
    log = []
    app = app_for(tmp_path, runtime=Runtime(None, infer=scripted(log)))

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=URL) as client:
            doc = (await client.get("/api/personal")).json()
            client.headers.update({"origin": URL, "x-nivri": doc["token"]})

            async def post(op, **kw):
                return await client.post("/api/personal", json=dict(op="mission_" + op, **ref, **kw))

            assert (
                await client.post("/api/demo", json=dict(op="mission_status", **ref))
            ).status_code == 422
            status = await post("status")
            assert status.status_code == 200, status.text[:150]
            grant = status.json()["result"]["stamp"]
            assert not log
            first = await post("start", goal=GOAL, stamp=grant, limit=10)
            assert first.status_code == 200, first.text[:130]
            assert (await post("start", goal=GOAL, stamp=grant, limit=10)).status_code == 422
            for _ in range(200):
                snapshot = (await post("status")).json()["result"]
                if snapshot["current"]["status"] != "running":
                    break
                await asyncio.sleep(0.02)
            current = snapshot["current"]
            assert current["status"] == "delivered", current
            assert current["artifact"]["text"] == FINAL
            assert current["calls"] == 7 and current["reworks"] == 1
            assert current["artifact"]["review"] > current["artifact"]["draft"]
            assert [t for t, _, _ in log] == ["拆解", "执行", "执行", "整合", "复核", "返工", "复核"]
            assert len({port for step, body, port in log if step == "执行"}) == 2
            for step, body, port in log:
                assert (step == "复核") == (port == 18113)
                assert "do not silently send" not in encode(body)
                if step == "复核":
                    assert "请补上依据原文" not in encode(body)
            assert "请补上依据原文" in encode(log[5])
            assert "请引用作者原话" in encode(log[3])
            with database(tmp_path / "personal.sqlite3") as s:
                assert not list(s.get("review")) and not list(s.get("handoff_accept"))
                assert s.last("project", "team")["stage"] == 0

    asyncio.run(exercise())


def board_for(tmp_path, infer, **opts):
    path = tmp_path / "personal.sqlite3"
    ref = workspace(path, **opts)
    board = Missions(Runtime(None, infer=infer))

    def command(op="status", **kw):
        return board.command(path, dict(op="mission_" + op, **ref, **kw))

    return board, command


def start(command, limit=12):
    return command("start", goal=GOAL, stamp=command()["stamp"], limit=limit)


def wait(board, command):
    board.thread.join(timeout=8)
    assert not board.thread.is_alive()
    return command()["current"]


def test_read_receipt_for_a_specific_job_without_replay(tmp_path):
    calls = []
    board, cmd = board_for(tmp_path, scripted(calls))
    first = start(cmd)
    delivered = wait(board, cmd)
    second = start(cmd)
    latest = wait(board, cmd)
    assert first != second and latest["id"] == second["run"]
    count = len(calls)
    earlier = cmd(**first)["current"]
    assert earlier["id"] == first["run"] and earlier == delivered
    assert earlier["closed"] is latest["closed"] is True
    with pytest.raises(ValueError):
        cmd(run=latest["id"] + 1000)
    assert cmd(**second)["current"] == latest and len(calls) == count


def result(body, text, finish="stop"):
    return dict(text=text, finish=finish, reported_model=body["model"])


@pytest.mark.parametrize(
    "raw",
    [
        '{"tasks":[{"task":"先做这件事","after":1},{"task":"再做另一件","after":0}]}',
        '{"tasks":[{"task":"完全重复的事","after":0},{"task":"完全重复的事！","after":0}]}',
        '{"tasks":[{"task":"任务内容甲","after":0},{"task":"任务内容乙","after":true}]}',
        '{"tasks":[],"tasks":[]}',
        '{"tasks":[],"port":18012}',
        "[]",
        "plain",
    ],
)
def test_refuse_bad_graphs_or_model_authorization(raw):
    with pytest.raises(ValueError):
        parse_plan(raw)


def test_distinct_model_required_and_scope_cannot_be_expanded(tmp_path):
    board, command = board_for(tmp_path, scripted([]), same=True)
    assert not command()["enabled"]
    with pytest.raises(ValueError):
        start(command)
    with pytest.raises(ValueError):
        command("start", goal=GOAL, model="external", stamp=command()["stamp"], limit=5)
    assert not board.active


@pytest.mark.parametrize(
    ("failure", "reason", "calls"),
    [
        ("truncated", "truncated", 1),
        ("timeout", "timeout", 1),
        ("bad_model", "wrong_model", 1),
        ("plan", "bad_plan", 2),
        ("invalid", "bad_review", 6),
        ("uncertain", "uncertain", 5),
        ("limit", "budget", 5),
        ("same", "stalled", 6),
    ],
)
def test_blocks_faults_without_replaying_uncertain_sends(tmp_path, failure, reason, calls):
    log = []
    base = scripted(log, invalid=failure == "invalid", fail=failure == "timeout")

    def infer(body, ctl):
        reply = base(body, ctl)
        if failure == "truncated":
            reply["finish"] = "length"
        if failure == "bad_model":
            reply["reported_model"] = "other"
        if failure == "plan":
            reply["text"] = '{"tasks":[]}'
        if failure == "uncertain" and log[-1][0] == "复核":
            reply["text"] = encode(dict(verdict="unknown", line=1, reason="缺少可信的外部资料"))
        if failure == "same" and log[-1][0] == "返工":
            reply["text"] = DRAFT
        return reply

    board, cmd = board_for(tmp_path, infer, separate=False)
    start(cmd, limit=5 if failure == "limit" else 12)
    r = wait(board, cmd)
    assert r["code"] == reason and r["calls"] == calls == len(log)
    assert r["status"] == "blocked" and not r["artifact"]
    assert cmd()["current"] == r and len(log) == calls


@pytest.mark.parametrize("stop", [True, False])
def test_inflight_cancel_or_provider_pause_discards_late_text(tmp_path, stop):
    arrived, release = Event(), Event()

    def infer(body, ctl):
        arrived.set()
        assert release.wait(4)
        return result(body, encode(PLAN))

    board, cmd = board_for(tmp_path, infer)
    job = start(cmd)
    assert arrived.wait(3)
    active = cmd(**job)["current"]
    assert active["status"] == "running" and active["closed"] is False
    with pytest.raises(ValueError):
        start(cmd)
    if stop:
        cmd("stop", **job)
    else:
        with database(tmp_path / "personal.sqlite3") as s:
            target = s.last("local_target", None)
            bind(s, dict(op="model_pause", model_key=target["key"], paused=True))
    release.set()
    r = wait(board, cmd)
    assert r["code"] == ("cancelled" if stop else "stale")
    assert r["closed"] is True
    assert [e["kind"] for e in r["events"]] == ["request"] and not r["artifact"]


def test_parallel_workers_and_dependency_receipts_are_real(tmp_path):
    sync = Barrier(2)
    graph = dict(tasks=[*PLAN["tasks"], dict(task="结合开场材料列出补充问题", after=1)])
    seen = []

    def infer(body, ctl):
        text = body["messages"][-1]["content"]
        step = body["messages"][0]["content"].split("】")[0][1:]
        if step == "拆解":
            return result(body, encode(graph))
        if step == "执行":
            if "补充问题" in text:
                assert "先说书名" in text and "隐藏的另一份结果" not in text
                seen.append("dependent")
                return result(body, "补充问题回件")
            sync.wait(timeout=2)
            return result(body, "先说书名" if "开场白" in text else "隐藏的另一份结果")
        if step == "复核":
            assert "补充问题回件" not in text and "隐藏的另一份结果" not in text
            return result(body, encode(dict(line=2, reason="引用原文能帮助讨论", verdict="通过")))
        assert all(token in text for token in ("先说书名", "隐藏的另一份结果", "补充问题回件"))
        return result(body, FINAL)

    board, cmd = board_for(tmp_path, infer)
    start(cmd)
    assert wait(board, cmd)["artifact"]["text"] == FINAL and seen == ["dependent"]


def test_complementary_repair_is_reviewed_on_the_new_bytes(tmp_path):
    a = "开场：请说出最近的一本书。"
    b = "讨论：读完之后你会如何评价这本书？"
    assert join_sections(GOAL, b, a) == a + "\n\n" + b
    assert join_sections(GOAL, a, a) is None
    assert join_sections(GOAL, a, "讨论：待补") is None
    assert join_sections(GOAL, a, "随便说说") is None
    drafts = []
    log = []

    def infer(body, ctl):
        answer = scripted(log)(body, ctl)
        step = log[-1][0]
        if step == "整合":
            return result(body, a)
        if step == "返工":
            return result(body, b)
        if step == "复核":
            drafts.append(body["messages"][1]["content"])
            return result(
                body, encode(dict(line=1, reason="用最近的一本书作为引子便于参与", verdict="通过"))
            )
        return answer

    board, cmd = board_for(tmp_path, infer, separate=False)
    start(cmd)
    r = wait(board, cmd)
    assert len(drafts) == 2 and b not in drafts[0] and a in drafts[1] and b in drafts[1]
    assert r["artifact"]["text"] == a + "\n\n" + b
    decisions = [e for e in r["events"] if e["kind"] == "decision"]
    assert decisions[0]["defect"] and not decisions[1]["defect"]
    assert decisions[1]["sha256"] == r["artifact"]["sha256"] != decisions[0]["sha256"]


def test_bad_review_never_silently_becomes_approval():
    for line, reason in [
        (0, "不应通过"),
        (1, "完全没问题非常好"),
        (1, "开场：请介绍最近的一本书。"),
        (1, "请介绍最近的一本书。"),
        (1, "开场不符合原始要求。"),
    ]:
        with pytest.raises(ValueError):
            verdict(encode(dict(line=line, reason=reason, verdict="pass")), DRAFT)


def test_reviewer_must_use_the_draft_and_the_correct_line():
    for reason in ("最喜欢的角色是谁这一问题便于互动", "开场部分符合新生读书会提纲的目标"):
        with pytest.raises(ValueError):
            verdict(encode(dict(line=1, reason=reason, verdict="通过")), DRAFT, GOAL)


def test_literal_review_cannot_attribute_a_quote_to_an_unrelated_line():
    goal = "原样保留「每人两本」"
    draft = "欢迎来到校园书展。\n请在前台登记，每人两本。"
    for data in (
        dict(line=1, reason="校园书展清楚交代了“每人两本”的要求"),
        dict(quote=draft.splitlines()[0], reason="欢迎体现了礼貌"),
    ):
        with pytest.raises(ValueError):
            verdict(encode(dict(**data, verdict="通过")), draft, goal, quoted="quote" in data)
    for v in ("通过", "返工", "证据不足"):
        assert (
            verdict(
                encode(dict(quote=draft.splitlines()[1], reason="前台登记给出了明确的地点", verdict=v)),
                draft,
                goal,
                quoted=True,
            )["line"]
            == 2
        )


def test_retry_quote_points_to_this_exact_draft(tmp_path):
    log = []
    line = FINAL.splitlines()[1]
    response = encode(dict(quote=line, reason="要求引用原文，利于核实现场说法", verdict="通过"))
    assert verdict(response, FINAL, GOAL, quoted=True)["line"] == 2
    for old in (DRAFT, FINAL + "\n" + line):
        with pytest.raises(ValueError):
            verdict(response, old, GOAL, quoted=True)

    def infer(body, ctl):
        reply = scripted(log)(body, ctl)
        step = log[-1][0]
        if step == "整合":
            return result(body, FINAL)
        if step == "复核":
            props = body["response_format"]["schema"]["properties"]
            if "quote" not in props:
                return result(
                    body,
                    encode(dict(line=1, reason="请引用原文明确支持打动你的观点和看法", verdict="通过")),
                )
            assert props["quote"]["enum"] == FINAL.splitlines()
            return result(body, response)
        return reply

    board, cmd = board_for(tmp_path, infer, separate=False)
    start(cmd)
    run = wait(board, cmd)
    assert run["status"] == "delivered" and run["calls"] == 6
    assert run["events"][-1]["check"]["line"] == 2
    assert sum(e["kind"] == "invalid" for e in run["events"]) == 1


def test_explicit_section_constraints_override_reviewer_optimism():
    goal = "准备采访。必须包含：引言、访谈、结语。每部分写一句话，访谈时给出两个可供选择的具体问题。"
    draft = "引言：欢迎来宾！\n访谈：你的目标是什么？\n选择这个目标的原因是什么？\n结语：谢谢分享。"
    assert not _deliverable(goal, draft)
    assert "引言" in _deliverable(goal, draft.replace("！", "！你好。"))
    assert "访谈" in _deliverable(goal, draft.replace("选择这个目标的原因", "你的目标"))
    assert "访谈" in _deliverable(goal, draft.replace("选择这个目标的原因是什么？", ""))
    assert "结语" in _deliverable(goal, draft + "下次再会！")
    assert not _deliverable(goal.replace("两个", "2个"), draft)
    assert not _deliverable("只要一篇自由格式的短文。", draft)


def test_unique_fault_reopens_only_writer_and_descendants(tmp_path):
    graph = dict(tasks=[*PLAN["tasks"], dict(task="结合开场材料列出补充问题", after=1)])
    seen = []

    def infer(body, ctl):
        text = body["messages"][-1]["content"]
        step = body["messages"][0]["content"].split("】")[0][1:]
        if step == "拆解":
            return result(body, encode(graph))
        if step == "执行":
            if "补充问题" in text:
                seen.append("new" if "新开场" in text else "old")
                return result(body, "补充问题" + seen[-1])
            if "开场白" in text:
                return result(body, DRAFT.splitlines()[0])
            seen.append("sibling")
            return result(body, "另一位执行者的回件")
        if step == "局部返工":
            assert "请先问书名" in text and "另一位执行者" not in text
            return result(body, "新开场")
        if step == "复核":
            if "引用原文" in text:
                return result(
                    body, encode(dict(line=2, reason="引用原文便于查证书中细节", verdict="通过"))
                )
            return result(
                body, encode(dict(line=1, reason="请先问书名，避免不清楚是哪一本书。", verdict="返工"))
            )
        if step == "返工":
            assert "补充问题new" in text and "补充问题old" not in text
            return result(body, FINAL)
        assert step == "整合"
        return result(body, DRAFT)

    board, cmd = board_for(tmp_path, infer, separate=False)
    start(cmd)
    r = wait(board, cmd)
    assert r["status"] == "delivered" and r["calls"] == 10
    assert [e["affected"] for e in r["events"] if e["kind"] == "return"] == [[1, 3]]
    assert seen == ["sibling", "old", "new"]
