"""Synthetic regressions. Real tools and untrusted inputs run only in Docker."""

from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

import pytest

from nivri import forge, forge_history, forge_oracle, forge_program, forge_sources


def test_changed_nested_constant_is_not_equivalent():
    before = 'def f():\n    return "\\n\\d"\n'
    after = before.replace('return "', 'return r"')
    assert not forge_oracle.solve([[before, after]])[0][0]


def test_no_source_injection_or_path_escape():
    with pytest.raises(ValueError):
        forge_program.compile_tool([[3, "SyntaxWarning", [0, 0, "exec(x)"], 1]])
    archive = BytesIO()
    with ZipFile(archive, "w") as z:
        z.writestr("../escape.py", "pass")
    with pytest.raises(ValueError):
        forge_sources.sources(archive.getvalue())


def test_candidate_rejection_preserves_verified_output(tmp_path, monkeypatch):
    # Synthetic verifier rejection after prior success. No candidate execution.
    previous = [[1, "SyntaxWarning", [0, 0, "x"], 1]]
    prior = dict(rules=previous, sha=sha256(forge_program.compile_tool(previous).encode()).hexdigest())
    result = dict(prior=7)
    calls = []

    def apply(files, source):
        calls.append("apply")
        return {"f": "old" if len(calls) == 1 else "new"}

    def verify(files, changed):
        if changed["f"] == "new":
            raise ValueError("regression")
        return {"f": [[True, 2, 1, True, [1]]] * 2}

    monkeypatch.setattr(forge_program, "apply", apply)
    monkeypatch.setattr(forge_program, "verify", verify)
    monkeypatch.setattr(forge_program, "learn", lambda files: dict(rules=previous, attempts=5))
    assert forge.experiment(tmp_path, {"f": "start"}, prior, result, []) == previous
    assert result["retained"] == 7 and result["rejected"] == "regression"
    assert "upgrade" not in result and result["after"] == 1
    assert "+old" in (tmp_path / "changes.diff").read_text()


def test_tampered_replay_rejected_before_execution(tmp_path):
    (tmp_path / "input.whl").write_bytes(b"changed")
    with pytest.raises(ValueError, match="证据"):
        forge_history.checked(tmp_path, "input.whl", sha256(b"original").hexdigest())


def test_import_failure_is_not_success(monkeypatch):
    from nivri import forge_probe

    monkeypatch.setattr(forge_program, "sandbox", lambda *args: {"blocked": "AttributeError"})
    assert forge_probe.compare({"a.py": "x"}, {"a.py": "y"}, [1])["status"] == "uncovered"


def test_runtime_edit_uses_byte_offsets_without_changing_comments():
    from nivri.forge_recovery import rewrite

    source = "import m\n'甲'; m.attr # m.attr\n"
    plan = {"namespace": "m.child", "insert": 1, "sites": [[2, 7, "attr"]]}
    assert rewrite(source, "m", plan) == "import m\nimport m.child\n'甲'; m.child.attr # m.attr\n"
    plan["sites"][0][1] = 5
    with pytest.raises(ValueError):
        rewrite(source, "m", plan)
