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


def test_local_refutation_rolls_back_only_for_affected_interface(tmp_path, monkeypatch):
    from nivri import transfer

    path = tmp_path / "versions.db"

    def execute(source, x, *, batch=False):
        if batch:
            return dict(actual=[execute(source, a) for a in x])
        return dict(actual=x + 1)

    monkeypatch.setattr(w, "execute", execute)
    with lib.library(path) as db:
        for key in ("older", "latest"):
            db.execute(
                "INSERT INTO versions(tool,report,state) VALUES(?,?,'ready')",
                (w.digest(key), w.pack(version(key))),
            )
    meta, tool, _ = transfer.choose(path, [[1, 2], [2, 3]], "goal", "first.api")
    assert meta["parent"] == w.digest("latest")
    with lib.library(path) as db:
        result = transfer.register(db, meta, tool, [[101, 999]], False, refuted=True)
        assert result["skipped_on"] == "first.api"
    assert transfer.choose(path, [[3, 4]], "goal", "first.api")[0]["parent"] == w.digest("older")
    assert transfer.choose(path, [[3, 4]], "goal", "other.api")[0]["parent"] == w.digest("latest")
    with lib.library(path) as db:
        assert len(list(lib.candidates(db))) == 2
        with pytest.raises(ValueError, match="refuted"):
            transfer.validate(db, meta)


def test_adaptation_requires_independent_gain(tmp_path, monkeypatch):
    from nivri import transfer

    path = tmp_path / "versions.db"

    def execute(source, x, *, batch=False):
        if batch:
            return dict(actual=[execute(source, a) for a in x])
        return dict(actual=x if source == "old" and x % 4 == 0 else x + 1)

    monkeypatch.setattr(w, "execute", execute)
    with lib.library(path) as db:
        db.execute(
            "INSERT INTO versions(tool,report,state) VALUES(?,?,'ready')",
            (w.digest("old"), w.pack(version("old"))),
        )
    meta, tool, seed = transfer.choose(path, [[1, 2], [2, 3], [4, 5]], "goal", "project.api")
    assert not tool and seed["case"] == [4, 5]
    candidate = version("new")
    candidate["history"].insert(0, dict(source="old", parent=seed["parent"]))
    candidate["selected"] = 1
    with lib.library(path) as db:
        assert not transfer.register(db, meta, candidate, [[5, 6]], True)["registered"]
        assert transfer.register(db, meta, candidate, [[8, 9]], True)["registered"]
        assert len(list(lib.candidates(db))) == 2
