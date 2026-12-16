"""A private correction reaches only the exact owner-approved local request."""

import threading
from datetime import datetime, timedelta, timezone

import pytest
from test_continuity import lesson, setting
from test_model import answer, fixture, wait
from test_revision import run

from nivri.engine import LocalModel, Runtime, runs
from nivri.service import execute
from nivri.store import database, encode, export_file, restore_file


def test_preview_includes_only_selected_current_facts(tmp_path):
    db, d = fixture(tmp_path)
    d.update(role=1)
    rt = Runtime(LocalModel("unit", 8011), infer=answer)
    before = rt.action(db, "personal", d)
    when = setting(db, d)
    with database(db) as s:
        origin = lesson(s)
        active = lesson(s, "47", replaces=origin, why="recalibrate")
        other = execute(
            s, dict(op="project", key="other", role=1, title="other", version="v1", goal="different")
        )
        assert (
            execute(s, dict(op="plan", role=1, kind="project", project="demo"))["available_minutes"]
            == 43
        )
        assert "available_minutes" not in execute(
            s, dict(op="plan", role=2, kind="project", project="demo")
        )
        assert "available_minutes" not in execute(s, dict(op="plan", role=1, kind="project"))
    assert rt.action(db, "personal", d)["messages"] == before["messages"]
    o = dict(op="model_options", role=1, key="demo", expected=d["expected"])
    assert {r["id"] for r in rt.action(db, "personal", o)["choices"]} == {when, active}
    assert not rt.action(db, "personal", dict(o, role=2))["choices"]
    for ids in [[origin], [when, when], [True], ["1"], [0], [1, 2, 3, 4]]:
        with pytest.raises(ValueError):
            rt.action(db, "personal", dict(d, memory_ids=ids))
    selected = dict(d, memory_ids=[when, active])
    for alt in [dict(role=2), dict(key="other", expected=other["id"], evidence=[])]:
        with pytest.raises(ValueError):
            rt.action(db, "personal", dict(selected, **alt))
    preview = rt.action(db, "personal", selected)
    wire = encode(preview["messages"])
    assert "当前提问的项目" in wire and "本人已确认的每日时间上限" in wire
    assert "项目 demo" not in wire
    assert "43 分钟" in wire and "47 ms" in wire and "83 ms" not in wire and "confidential" not in wire
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(selected, op="model_run", permit=before["permit"]))
    row = run(rt, db, selected)
    assert row["memory_ids"] == [when, active] and not row["outdated"] and "47 ms" not in encode(row)
    assert row["confirmed_minutes"] == 43 and "43" not in row["text"]
    new = setting(db, d, 17, when)
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(selected, op="model_run", permit=preview["permit"]))
    assert "17 分钟" in encode(rt.action(db, "personal", dict(d, memory_ids=[new]))["messages"])
    with database(db) as s:
        assert runs(s)[0]["memory_outdated"] and runs(s)[0]["outdated"]
        export_file(s, tmp_path / "history")
    with database(tmp_path / "restored") as s:
        restore_file(s, tmp_path / "history")
        assert runs(s)[0]["outdated"] and "confirmed_minutes" not in runs(s)[0]
    with database(db, now=datetime.now(timezone.utc) + timedelta(days=7)) as s:
        from nivri.references import choices

        assert choices(s, 1, s.last("project", "demo")) == []


def test_replaced_in_flight_is_not_a_valid_answer(tmp_path):
    db, d = fixture(tmp_path)
    d.update(role=1)
    old = setting(db, d)
    gate = threading.Event()
    entered = threading.Event()

    def delayed(body, control):
        entered.set()
        assert gate.wait(5)
        return answer(body, control)

    rt = Runtime(LocalModel("unit", 8011), infer=delayed)
    d.update(memory_ids=[old])
    p = rt.action(db, "personal", d)
    rt.action(db, "personal", dict(d, op="model_run", permit=p["permit"]))
    try:
        assert entered.wait(3)
        setting(db, d, 20, old)
    finally:
        gate.set()
    result = wait(db)
    assert result["status"] == "stale" and "text" not in result
