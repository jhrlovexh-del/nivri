"""A registered tool earns one independent local delivery, never a grant."""

from hashlib import sha256

import pytest
from test_delivery_library import ask, count, select
from test_group_reuse import files, workspace
from test_group_transfer import RAW
from test_selection_direct import room

from nivri import delivery_sources, portable
from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.store import encode


def transfer(tmp_path, *, shared_id=False, core=False):
    old, home = tmp_path / "source", tmp_path / "target"
    old.mkdir()
    home.mkdir()
    src, who, owner, first, raw = workspace(old)
    registered = (delivery_sources.reference(src, who["key"], first["id"], "旧项目"),)
    other = workspace(home) if shared_id else room(home, core=core)
    dst, dest = (other[0], other[1] if shared_id else other[2])
    board = Missions(Runtime(None), registered=registered)

    def infer(*a, **kw):
        raise AssertionError("no provider")

    board.runtime.infer = infer
    row = ask(home, registered)["rows"][-1]
    args = dict(**dest, **select(row), table=RAW)

    def call(op="preview", **change):
        return board.command(dst, dict(args, op="mission_library_" + op, **change))

    return src, dst, registered, call, args, owner, first, raw, board


def test_databases_with_colliding_ids_and_one_time_scoped_review(tmp_path):
    src, dst, registered, call, args, _, first, _, board = transfer(tmp_path, shared_id=True)
    before = sha256(src.read_bytes()).hexdigest()
    with portable.snapshot(dst) as s:
        assert s.last("mission", args["key"])["id"] == first["id"]
    info = ask(dst.parent, registered, "delivery_open", **select(args))
    assert info["offer"] == dict(fields=1, percent=False)
    n = count(dst)
    plan = call()
    assert plan["tested"] == 3 and plan["reserved"] == 2 and plan["pending"] == 1
    assert count(dst) == n
    answer = call("run", permit=plan["permit"])
    assert answer["status"] == "delivered" and answer["row"]["slot"] == 0
    assert "新 32" in answer["message"] and "917123" not in answer["message"]
    ref = dict(key=args["key"], expected=args["expected"])
    result = board.command(dst, dict(op="mission_status", **ref))["current"]
    assert result["calls"] == 0 and result["status"] == "delivered" and not result.get("reusable")
    assert files(result)["results.csv"].decode().endswith("新,32\n")
    assert str(src) not in encode([plan, answer, result])
    assert "917123" not in encode([plan, answer, result])
    with pytest.raises(ValueError):
        call("run", permit=plan["permit"])
    assert before == sha256(src.read_bytes()).hexdigest()
    with pytest.raises(ValueError):
        board.command(dst, dict(op="mission_tool_scope", **ref, run=answer["run"]))
    board.close()


def test_fresh_inputs_required_even_for_new_unlabelled_groups(tmp_path):
    _, dst, _, call, *_ = transfer(tmp_path)
    before = count(dst)
    for bad in (
        RAW.replace("新,25,\n新,39,", "新,10,\n新,20,\n新,90,"),
        RAW.replace("新,25,\n新,39,", "新,917123,"),
        RAW.replace("新,25,\n新,39,", "新,17,\n新,18,\n新,13,"),
        RAW.replace("北,13,16\n北,18,\n北,17,", "北,9,4\n北,1,\n北,2,"),
        RAW.split("新,25,")[0],
        RAW.replace("基准值", "最大高度m"),
        RAW.replace("高度m", "高度m,长度"),
        RAW.replace("北,13,16", "北,13,22"),
        "区域,高度m,基准值\nA,19,19\nB,4,4\nC,26,26\nD,810,810\nE,139,139\nF,23,",
    ):
        with pytest.raises(ValueError):
            call(table=bad)
    assert count(dst) == before


def test_binding_and_expiry_prevent_wrong_project_wrong_file_or_repeat(tmp_path):
    from dataclasses import replace

    from test_group_transfer import project

    src, dst, registered, call, args, _, _, _, board = transfer(tmp_path)
    other, _ = project(dst)
    start = count(dst)
    for change in (
        dict(slot=0),
        dict(slot=True),
        dict(number=args["number"] + 1),
        dict(check="a" * 64),
        dict(file=str(src)),
        dict(with_chatgpt=True),
        dict(limit=1),
        dict(program="sum"),
    ):
        with pytest.raises(ValueError):
            call(**change)
    for change in (
        dict(table=RAW.replace("西,58,59", "西,58,30")),
        dict(key="buyer", expected=other),
        dict(permit="guess"),
    ):
        permit = call()["permit"]
        with pytest.raises(ValueError):
            call("run", **dict({"permit": permit}, **change))
    permit = call()["permit"]
    assert permit != call()["permit"]
    with pytest.raises(ValueError):
        call("run", permit=permit)
    permit = call()["permit"]
    board.library_preview = (*board.library_preview[:2], board.library_preview[2] - 301)
    with pytest.raises(ValueError):
        call("run", permit=permit)
    permit = call()["permit"]
    board.registered = (replace(registered[0], title="另一项"),)
    with pytest.raises(ValueError):
        call("run", permit=permit)
    board.registered = registered
    permit = call()["permit"]
    board.runtime.mission_busy = True
    with pytest.raises(ValueError):
        call("run", permit=permit)
    board.runtime.mission_busy = False
    assert count(dst) == start


def test_confirmation_rechecks_source_after_preview_and_keeps_historical_download(tmp_path):
    from test_goal_routing import propose
    from test_group_reuse import CSV, USE

    _, dst, registered, call, args, owner, first, _, _ = transfer(tmp_path)
    permit = call()["permit"]
    _, cmd = propose(owner, USE + "\n" + CSV)
    assert owner("retract", run=first["id"], stamp=cmd["stamp"])["stopped"]
    with pytest.raises(ValueError):
        call("run", permit=permit)
    with pytest.raises(ValueError):
        call()
    opened = ask(dst.parent, registered, "delivery_open", **select(args))
    assert opened["text"] and "offer" not in opened
    assert len(ask(dst.parent, registered)["rows"]) == 1


def test_wrong_holdout_delivers_nothing_and_cannot_try_another_split(tmp_path):
    _, dst, registered, call, _, _, _, _, _ = transfer(tmp_path)
    ok = call()
    altered = RAW.replace("西,58,59", "西,58,52")
    bad = call(table=altered)
    assert bad.pop("permit") != ok.pop("permit") and bad == ok
    permit = call(table=altered)["permit"]
    outcome = call("run", table=altered, permit=permit)
    assert outcome["status"] == "blocked" and not outcome["row"]["ready"]
    assert "「西」" in outcome["message"] and "参考值是 52，公式算得 59" in outcome["message"]
    with pytest.raises(ValueError):
        ask(dst.parent, registered, "delivery_download", **select(outcome["row"]))
    with pytest.raises(ValueError, match="未通过留出核验"):
        call()


def test_no_transitive_authority_and_local_delivery_is_portable(tmp_path):
    from nivri import staging

    src, dst, registered, call, args, _, _, _, _ = transfer(tmp_path)
    outcome = call("run", permit=call()["permit"])
    local = select(outcome["row"])
    download = ask(dst.parent, registered, "delivery_download", **local)
    assert "offer" not in ask(dst.parent, registered, "delivery_open", **local)
    new = delivery_sources.reference(dst, args["key"], outcome["run"], "另一工具")
    other = ask(src.parent, (new,))["rows"][-1]
    assert "offer" not in ask(src.parent, (new,), "delivery_open", **select(other))
    src.rename(tmp_path / "unmounted")
    assert download == ask(dst.parent, (), "delivery_download", **local)
    dest = tmp_path / "proof.jsonl"
    report = portable.export_checked(dst, dest)["deliveries"]
    assert staging.stage(dest, tmp_path / "copy", expected=report["proof"])["deliveries"] == report
    assert download == ask(tmp_path / "copy", (), "delivery_download", **local)
    raw = dest.read_text("utf8")
    assert all(
        word not in raw for word in ("917123", "未开放甲", "分组原始记录", str(src.parent), "旧项目")
    )


def test_read_only_scopes_and_request_origin_remain_enforced(tmp_path):
    import asyncio

    import httpx
    from test_missions import URL

    from nivri.web import app_for

    _, dst, registered, _, args, *_ = transfer(tmp_path)
    app = app_for(dst.parent, runtime=Runtime(None), registered=registered)

    async def make():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=URL) as client:
            cmd = dict(op="mission_library_preview", **args)
            assert (await client.post("/api/personal", json=cmd)).status_code == 403
            auth = (await client.get("/api/personal")).json()["token"]
            client.headers.update({"origin": URL, "x-nivri": auth})
            assert (await client.post("/api/demo", json=cmd)).status_code == 422
            preview = await client.post("/api/personal", json=cmd)
            assert preview.status_code == 200
            request = dict(cmd, op="mission_library_run", permit=preview.json()["result"]["permit"])
            done = await client.post("/api/personal", json=request)
            assert done.json()["result"]["status"] == "delivered"
            assert (await client.post("/api/personal", json=request)).status_code == 422

    asyncio.run(make())


def test_self_reference_and_core_practice_are_never_transfer_targets(tmp_path):
    _, dst, _, call, args, _, _, _, _ = transfer(tmp_path, core=True)
    with pytest.raises(ValueError, match="独立练习"):
        call()
    path, who, _, first, _ = workspace(tmp_path)
    one = (delivery_sources.reference(path, who["key"], first["id"], "同一库"),)
    external = ask(tmp_path, one)["rows"][-1]
    assert "offer" not in ask(tmp_path, one, "delivery_open", **select(external))
    with pytest.raises(ValueError):
        Missions(Runtime(None), registered=one).command(
            path, dict(op="mission_library_preview", **who, **select(external), table=RAW)
        )
