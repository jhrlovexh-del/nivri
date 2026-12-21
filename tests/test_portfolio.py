import io
import zipfile

import pytest

from nivri import intake, portfolio
from nivri import workshop as w


def wheel(code):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as file:
        file.writestr("fixture.py", code)
    return out.getvalue()


def capture(name, folder):
    folder.mkdir()
    n = {"one": 1, "many": 14, "empty": 0}[name]
    docs = "\n".join(f"    >>> demo({i})\n    {i}" for i in range(n))
    code = 'def demo(x):\n    """Demonstration fixture.\n\n' + docs + '\n    """\n    pass\n'
    assets = {"prior.whl": wheel(""), "current.whl": wheel(code), "source": wheel("")}
    plan = dict(project=name, files={k: dict(sha256=intake.sha(v)) for k, v in assets.items()})
    portfolio.save(folder / "plan.json", plan)
    for k, v in assets.items():
        (folder / k).write_bytes(v)
    checks = wheel("")
    (folder / "tests.zip").write_bytes(checks)
    return dict(digest=w.digest([plan, intake.sha(checks)]))


def test_static_selection_and_integrity(tmp_path, monkeypatch):
    monkeypatch.setattr(intake, "fetch", capture)
    root = tmp_path / "study"
    seal = portfolio.collect(root, ["one", "empty", "many", "ONE"], 1)
    [selected] = portfolio.select(root, seal)
    assert selected["index"] == 2
    calls = []
    monkeypatch.setattr(w.LocalModel, "configured", lambda: True)
    monkeypatch.setattr(intake, "check_runtime", lambda: dict(ready=True))

    def run(folder, digest, library):
        calls.append(folder.name)
        assert digest == selected["digest"] and library == root / "tools.sqlite"
        return 75

    monkeypatch.setattr(intake, "run", run)
    [result] = portfolio.run(root, seal, lambda: calls.append("model"))
    assert calls == ["model", "2"] and result["state"] == "interrupted"
    with pytest.raises(ValueError, match="already allocated"):
        list(portfolio.run(root, seal))
    (root / "0" / "tests.zip").write_bytes(wheel("changed"))
    with pytest.raises(ValueError, match="changed study"):
        portfolio.select(root, seal)


def test_empty_portfolio_never_starts_model(tmp_path, monkeypatch):
    monkeypatch.setattr(intake, "fetch", capture)
    root = tmp_path / "work"
    seal = portfolio.collect(root, ["empty"], 1)
    assert list(portfolio.run(root, seal, lambda: pytest.fail("model"))) == [
        dict(state="no supported opportunity", excluded=[dict(index=0, reason="no supported change")])
    ]
    with pytest.raises(ValueError, match="changed portfolio"):
        portfolio.select(root, "changed")
