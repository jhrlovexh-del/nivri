import json

from nivri.cli import run


def test_database_commands_survive_next_dispatch(tmp_path, monkeypatch):
    monkeypatch.setenv("NIVRI_HOME", str(tmp_path))
    run(["init", "--names", "One", "Two"])
    file = tmp_path / "request.json"
    file.write_text(
        json.dumps(dict(op="project", key="case", role=1, title="Case", goal="Check", version="v1"))
    )
    assert run(["run", str(file)]) is not None
    assert run(["next", "case"]) is not None
    assert run(["context", "1", "--project", "case"]) is not None
    assert run(["tick"]) is not None
