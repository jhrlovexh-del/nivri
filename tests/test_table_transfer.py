"""Data projects: independently bind the recipient, test provenance and revocation."""

import json
import subprocess
import sys
import zipfile
from base64 import b64decode
from io import BytesIO

import pytest
from test_missions import bind
from test_table_control import mistake
from test_table_projects import launch

from nivri.service import execute
from nivri.store import database, digest, encode


def test_restoring_prewithdrawal_backup_does_not_restore_consent(tmp_path):
    from nivri import table_methods
    from nivri.store import export_file, restore_file

    source = tmp_path / "first.sqlite"
    copy = tmp_path / "restored.sqlite"
    backup = tmp_path / "prior.jsonl"
    sender, log, board, ref = launch(source, share=True)
    assert sender["sharing"]
    with database(source) as s:
        export_file(s, backup)
    info = board.command(source, dict(op="mission_status", **ref))
    board.command(source, dict(op="mission_retract", **ref, stamp=info["stamp"], run=sender["id"]))
    sent = len(log)
    with database(copy) as s:
        restore_file(s, backup)
        old = s.by_id("mission", sender["id"])
        assert not table_methods.available(s, old)
        assert table_methods.stopped(s, old["id"])
    after = board.command(copy, dict(op="mission_status", **ref))["current"]
    assert not after["sharing"] and after["artifact"] == sender["artifact"]
    assert len(log) == sent
    assert not board.command(copy, dict(op="mission_status", **ref))["enabled"]
    with database(copy) as s:
        for port in (18111, 18112, 18113):
            target = dict(model=f"local-{port}", port=port, tokens=640, timeout=20)
            bind(s, dict(op="model_pause", model_key=digest(target), paused=False))
    target = transfer_project(copy)
    result, _, _, _ = launch(copy, GOAL, TABLE, share=True, ref=target, override=mistake)
    assert not any(e["kind"] == "method_repair" for e in result["events"])


GOAL = "求损失/总额的最大值"
TABLE = "地区,总额,损失\n甲,10,1\n乙,80,20\n丙,100,28"


def transfer_project(path):
    with database(path) as s:
        p = execute(
            s,
            dict(
                op="project",
                key="receiving",
                version="v1",
                goal="check costs",
                title="recipient",
                role=1,
            ),
        )
        for i in (1, 2, 3):
            m = s.last("member", str(i))
            previous = dict(model=f"local-{18110 + i}", port=18110 + i, tokens=640, timeout=20)
            bind(
                s,
                dict(
                    op="binding",
                    role=i,
                    expected=m["id"],
                    mode="model",
                    model_key=digest(previous),
                    key=p["key"],
                    project_id=p["id"],
                ),
            )
    return dict(key=p["key"], expected=p["id"])


@pytest.mark.parametrize(
    "donate,borrow,broken,permit",
    [
        (True, True, False, True),
        (True, False, False, False),
        (False, True, False, False),
        (True, True, True, False),
    ],
)
def test_cross_project_requires_two_grants_and_intact_evidence(
    tmp_path, donate, borrow, broken, permit
):
    path = tmp_path / "a.sqlite"
    sender, _, _, _ = launch(path, share=donate)
    assert sender["artifact"]
    if broken:
        with database(path) as s:
            no = sender["artifact"]["review"]
            raw = s.conn.execute("select payload from entries where id=?", (no,)).fetchone()[0]
            data = dict(json.loads(raw), text='{"verdict":"证据不足","target":"q1"}')
            s.conn.execute("update entries set payload=? where id=?", (encode(data), no))
    ref = transfer_project(path)
    result, calls, _, _ = launch(path, GOAL, TABLE, share=borrow, ref=ref, override=mistake)
    assert result["status"] == "delivered"
    assert any(e["kind"] == "method_repair" for e in result["events"]) == permit
    with database(path) as s:
        fresh = s.by_id("mission", result["id"])
        assert fresh["experience"] == {} and bool(fresh["methods"]) == permit
    assert not any(value in str(calls) for value in ["站点", "发包数", "丢包数", "时延"])


def test_offline_download_is_self_contained_and_stale_inputs_do_not_pass(tmp_path):
    result, _, _, _ = launch(tmp_path / "lab.sqlite")
    with zipfile.ZipFile(BytesIO(b64decode(result["artifact"]["archive"]))) as z:
        assert set(z.namelist()) == {"reproduce.py", "input.csv", "evidence.json", "report.md"}
        for filename in z.namelist():
            (tmp_path / filename).write_bytes(z.read(filename))
    command = [sys.executable, "-I", "-B", "-X", "utf8", "reproduce.py"]
    run = subprocess.run(command, cwd=tmp_path, capture_output=True, timeout=20, check=True)
    assert "东 南" in run.stdout.decode()
    p = tmp_path / "input.csv"
    p.write_text(p.read_text(encoding="utf8").replace("32", "38"), encoding="utf8")
    bad = subprocess.run(command, cwd=tmp_path, capture_output=True, timeout=20)
    assert bad.returncode and "发生变化" in bad.stderr.decode()


def test_bounded_repair_is_not_double_counted_on_resume(tmp_path):
    path = tmp_path / "lab.sqlite"
    result, log, board, ref = launch(path)
    assert result["artifact"]
    req = next(e for e in result["events"] if e["kind"] == "request" and e["stage"] == "核对数据")
    with database(path) as s:
        s.conn.execute("delete from entries where id>?", (req["id"],))
    state = board.command(path, dict(op="mission_status", **ref))
    cmd = dict(op="mission_resume", run=result["id"], stamp=state["stamp"], **ref)
    with pytest.raises(ValueError, match="禁止重发"):
        board.command(path, cmd)
    assert not state["current"]["resumable"] and len(log) == 6
    with database(path) as s:
        s.conn.execute("delete from entries where id=?", (req["id"],))
    board.command(path, cmd)
    board.thread.join(15)
    out = board.command(path, dict(op="mission_status", **ref))["current"]
    assert out["status"] == "delivered" and out["calls"] == 6 and len(log) == 7
    assert out["artifact"]["archive"] == result["artifact"]["archive"]
