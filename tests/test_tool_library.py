import pytest

from nivri import tool_library as lib
from nivri import workshop as w


def version(label):
    return dict(
        image=w.IMAGE, selected=0, history=[dict(source=label)], examples=[[0, 1]], conjectures=[]
    )


def test_retire_only_from_independent_evidence(tmp_path, monkeypatch):
    path = tmp_path / "versions.db"
    monkeypatch.setattr(
        w, "execute", lambda code, x: dict(actual=0 if code == "b" and x > 2 else x + 1)
    )
    with lib.library(path) as db:
        a = lib.assess(db, [[1, 2]], version("a"))["selected"]
        b = lib.assess(db, [[2, 3]], version("b"))["selected"]
        assert lib.select(db, [[3, 4]]) == version("a")
        assert len(list(lib.candidates(db))) == 2
    with pytest.raises(ValueError, match="observed"), lib.library(path) as db:
        lib.assess(db, [[3, 4]])
    with lib.library(path) as db:
        assert lib.assess(db, [[4, 5]]) == dict(selected=a, disabled=[b])
        assert lib.select(db, [[5, 6]]) == version("a")
    with pytest.raises(ValueError, match="known version"), lib.library(path) as db:
        lib.assess(db, [[6, 7]], version("b"))


def test_failed_engine_preserves_version(tmp_path, monkeypatch):
    path = tmp_path / "versions.db"
    monkeypatch.setattr(w, "execute", lambda code, x: dict(actual=x + 1))
    with lib.library(path) as db:
        lib.assess(db, [[1, 2]], version("a"))

    def unavailable(*args):
        raise RuntimeError

    monkeypatch.setattr(w, "execute", unavailable)
    with pytest.raises(RuntimeError), lib.library(path) as db:
        lib.assess(db, [[2, 3]])
    with lib.library(path) as db:
        assert len(list(lib.candidates(db))) == 1


def test_serialized_duplicate_does_not_trigger_repairs():
    rows = [[[1, 3], [2]]]
    assert w.probe_quality(["[1, 3]", "[2]"], rows) == "serialized_public_input"
    assert w.probe_quality([[8], [3]], rows) == "novel"


def test_cli_admission_returns_success_and_reuses_offline(tmp_path, monkeypatch):
    import sys

    path = tmp_path / "versions.db"
    artifact = tmp_path / "tool"
    suite = tmp_path / "suite"
    request = tmp_path / "request"
    output = tmp_path / "out"
    artifact.write_text(w.pack(version("a")))
    suite.write_text("[[1,2]]")
    request.write_text(w.pack(dict(goal="new request", examples=[[2, 3]])))
    monkeypatch.setattr(w, "execute", lambda code, x: dict(actual=x + 1))
    monkeypatch.setattr(
        sys, "argv", ["library", str(path), "admit", "--artifact", str(artifact), "--suite", str(suite)]
    )
    assert lib.main() == 0
    monkeypatch.setattr(w.LocalModel, "configured", lambda: pytest.fail("unexpected model access"))
    monkeypatch.setattr(
        sys, "argv", ["workshop", "develop", str(output), str(request), "--library", str(path)]
    )
    assert w.main() == 0
    assert w.load(output)["calls"] == 0
    suite.write_text("[[2,3]]")
    monkeypatch.setattr(sys, "argv", ["workshop", "verify", str(output), str(suite)])
    with pytest.raises(SystemExit):
        w.main()
