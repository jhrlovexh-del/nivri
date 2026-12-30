"""Run every emitted expression as a standalone program, independently of our verifier."""

import subprocess
import sys

from test_goal_routing import propose
from test_group_team import TABLE
from test_selection_direct import room

from nivri import group_compiler, group_lab, group_rules, group_runtime, portable
from nivri.store import database


def test_all_structures_are_executable_and_are_not_missing_imports(tmp_path):
    # Fixed synthetic headers only. The child cannot import application modules.
    count = 0
    for width in range(1, 5):
        for percent in (False, True):
            header = ("key", *("ABCD"[:width]), "value%" if percent else "value")
            for rule in group_rules.space(width, percent):
                prog = group_lab.make(rule, header)
                assert group_runtime.supported(prog.source)
                (tmp_path / f"program{count}.py").write_text(prog.source, encoding="utf8")
                count += 1
    child = """import sys,runpy,pathlib
programs=list(pathlib.Path.cwd().glob("program*.py"))
assert len(programs)==int(sys.argv[1])
for file in programs:
    sys.argv=[str(file),"--check"]
    runpy.run_path(str(file),run_name="__main__")
"""
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", "-c", child, str(count)],
        cwd=tmp_path,
        capture_output=True,
        check=True,
        timeout=80,
    )
    assert result.stdout.splitlines() == [b"OK"] * count


def test_old_program_hashes_are_replayed_but_missing_helpers_are_not_issued(tmp_path, monkeypatch):
    from nivri import group_flow

    db, board, ref, call, _ = room(tmp_path)
    original = group_flow.start

    def legacy(store, p, cmd):
        put = store.put

        def old_insert(kind, key, *args, **kwargs):
            if kind == "mission":
                kwargs.pop("compiler", None)
            return put(kind, key, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(store, "put", old_insert)
            return original(store, p, cmd)

    with monkeypatch.context() as patch:
        patch.setattr(group_flow, "start", legacy)
        _, cmd = propose(call, "请根据样例，生成按设备计算耗时的 Python 工具。\n" + TABLE)
        call("start", **cmd)
    current = call()["current"]
    assert (
        current["status"] == "superseded"
        and current["code"] == "group_runtime"
        and not current["artifact"]
    )
    with database(db) as s:
        run = s.by_id("mission", current["id"])
        end = s.last("mission_end", str(run["id"]))
        source = group_flow.verified(s, run, end)["source"]
        assert "return mean(c0)" in source and not group_runtime.supported(source)
        assert portable.inventory(s)
    assert not board.thread


def test_folds_are_checked_and_unaffected_programs_keep_identical_bytes():
    header = ("site", "x", "out")
    for fold in ("sum", "low", "high", "span", "median", "mean"):
        rule = ("single", fold, 0)
        with group_runtime.edition({}):
            original = group_compiler.render(header, rule, [])
        now = group_compiler.render(header, rule, [])
        assert group_runtime.supported(now)
        assert (original == now) == (fold not in ("mean", "median"))
        if original != now:
            assert not group_runtime.supported(original)
            assert not group_runtime.supported(now.replace("from statistics import mean, median", ""))
