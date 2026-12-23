import io
import zipfile

import pytest

from nivri import intake, portfolio, provider, readiness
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
    mock_runtime(monkeypatch)
    monkeypatch.setattr(intake, "check_runtime", lambda: dict(ready=True))

    def run(folder, digest, library, *, resume):
        assert not resume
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


def mock_runtime(monkeypatch):
    monkeypatch.setattr(w.LocalModel, "configured", lambda: provider.LocalModel("test", 17317))
    monkeypatch.setattr(provider, "infer", lambda *_: dict(text="OK"))
    monkeypatch.setattr(intake, "check_runtime", lambda: dict(ready=True))
    monkeypatch.setattr(readiness, "capacity", lambda _: dict(physical=4096, commit=4096, disk=4096))
    monkeypatch.setattr(readiness.time, "sleep", lambda _: None)


@pytest.mark.parametrize(
    "fault", ["configuration", "sandbox", "files_port", "loaded", "inference", "joint_sandbox"]
)
def test_precise_suspend(tmp_path, monkeypatch, fault):
    mock_runtime(monkeypatch)
    monkeypatch.setattr(intake, "fetch", capture)
    root = tmp_path / "campaign"
    seal = portfolio.collect(root, ["many"], 1)
    starts = []
    if fault == "configuration":
        monkeypatch.setattr(w.LocalModel, "configured", lambda: None)
    if fault == "loaded":
        monkeypatch.setattr(readiness, "capacity", lambda _: dict(commit=1 if starts else 4096))
    if fault == "inference":

        def fail(*args):
            raise provider.ProviderError("timeout")

        monkeypatch.setattr(provider, "infer", fail)
    monkeypatch.setattr(
        intake, "check_runtime", lambda: dict(ready=fault != ("joint_sandbox" if starts else "sandbox"))
    )
    [result] = portfolio.run(
        root, seal, lambda: starts.append(True), inspect_runtime=lambda: fault != "files_port"
    )
    assert result["stage"] == fault and result["state"] == "suspended"
    assert bool(starts) == (fault in ("loaded", "inference", "joint_sandbox"))
    assert not (root / "allocation.json").exists()


def test_resume_preserves_budget(tmp_path, monkeypatch):
    mock_runtime(monkeypatch)
    monkeypatch.setattr(intake, "fetch", capture)
    root = tmp_path / "campaign"
    seal = portfolio.collect(root, ["one", "many"], 2)
    calls = []

    def work(folder, digest, library, *, resume):
        calls.append((folder.name, resume))
        with pytest.raises(ValueError, match="busy"):
            list(portfolio.run(root, seal, resume=True))
        if len(calls) == 2:
            journal = folder / "study.jsonl"
            journal.touch()
            portfolio.save(
                folder / "interrupted.json",
                dict(attempt=0, journal=portfolio.checkpoint.checksum(journal)),
            )
            return 75
        return 1

    monkeypatch.setattr(intake, "run", work)
    assert list(portfolio.run(root, seal))[-1]["state"] == "interrupted"
    journal = root / "0" / "study.jsonl"
    journal.write_bytes(b"changed")
    with pytest.raises(ValueError, match="checkpoint"):
        list(portfolio.run(root, seal, resume=True))
    journal.write_bytes(b"")
    list(portfolio.run(root, seal, resume=True))
    list(portfolio.run(root, seal, resume=True, prepare=lambda: pytest.fail("restart")))
    assert calls == [("1", False), ("0", False), ("0", True)]


def test_unknown_receipt_never_retries(tmp_path, monkeypatch):
    mock_runtime(monkeypatch)
    monkeypatch.setattr(intake, "fetch", capture)
    root = tmp_path / "campaign"
    seal = portfolio.collect(root, ["one"], 1)

    def crash(*args, **kwargs):
        raise OSError()

    monkeypatch.setattr(intake, "run", crash)
    with pytest.raises(OSError):
        list(portfolio.run(root, seal))
    [status] = portfolio.run(root, seal, resume=True)
    assert status["state"] == "receipt unknown"


def test_project_scope_preview_and_idempotent_evidence(tmp_path, monkeypatch):
    from test_model import fixture

    from nivri import project_research
    from nivri.store import database

    db, d = fixture(tmp_path)
    mock_runtime(monkeypatch)
    monkeypatch.setattr(intake, "fetch", capture)
    root = tmp_path / "campaign"
    project = (db, d["key"])
    seal = portfolio.collect(root, ["many"], 1, project_binding=project_research.binding(*project))
    with pytest.raises(ValueError, match="different project"):
        list(portfolio.run(root, seal))

    def work(folder, *args, **kwargs):
        tool = {"selected": 0}
        report = dict(tool=tool, stop="candidate")
        portfolio.save(folder / "study.json", report)
        portfolio.save(
            folder / "judgment.json", dict(passed=True, report=w.digest(report), tool=w.digest(tool))
        )
        portfolio.save(folder / "verified.json", tool)
        return 0

    monkeypatch.setattr(intake, "run", work)
    [result] = portfolio.run(root, seal, project=project)
    assert not result["project"]["sent"]
    assert result["project"]["role"] == 2
    assert "confidential" not in result["project"]["request"]
    [again] = portfolio.run(root, seal, resume=True, project=project)
    assert again["project"]["note"] == result["project"]["note"]
    with database(db) as s:
        assert len(list(s.get("note", d["key"]))) == 3
        assert not list(s.get("handoff"))
        p = s.last("project", d["key"])
        assert p["stage"] == 0


def test_recheck_memory_after_sandbox_before_weight_mapping(tmp_path, monkeypatch):
    mock_runtime(monkeypatch)
    samples = iter([3224, 1821, 1821, 1821, 1821])
    monkeypatch.setattr(readiness, "capacity", lambda _: dict(physical=next(samples), commit=2100))
    status = readiness.probe(tmp_path, lambda: pytest.fail("unsafe launch"), lambda: 2497281120)
    assert status["stage"] == "before_launch" and status["state"] == "suspended"


def test_delivery_reads_without_execution_and_rejects_substitution(tmp_path, monkeypatch):
    from nivri import delivery

    mock_runtime(monkeypatch)
    monkeypatch.setattr(intake, "fetch", capture)
    root = tmp_path / "scope"
    seal = portfolio.collect(root, ["many"], 1)

    def work(folder, digest, library, *, resume):
        assert delivery.inspect(root, seal)["active_or_locked"]
        tool = dict(selected=0)
        report = dict(stop="done", tool=tool)
        portfolio.save(folder / "study.json", report)
        portfolio.save(folder / "verified.json", tool)
        portfolio.save(
            folder / "judgment.json", dict(passed=True, report=w.digest(report), tool=w.digest(tool))
        )
        return 0

    monkeypatch.setattr(intake, "run", work)
    list(portfolio.run(root, seal))
    assert delivery.inspect(root, seal)["studies"][0]["state"] == "verified"
    with pytest.raises(ValueError, match="no checked patch"):
        delivery.inspect(root, seal, export=(0, tmp_path / "x.patch"))
    (root / "0/verified.json").write_text("{}")
    with pytest.raises(ValueError, match="changed outcome"):
        delivery.inspect(root, seal)


def test_export_is_exclusive_and_bound_to_accepted_patch(tmp_path, monkeypatch):
    from nivri import delivery

    mock_runtime(monkeypatch)
    monkeypatch.setattr(intake, "fetch", capture)
    root = tmp_path / "scope"
    seal = portfolio.collect(root, ["many"], 1)
    protocol = w.load(root / "protocol.json")
    protocol["mode"] = "simplify-v1"
    material = w.load(root / "materials.json")
    material["protocol"] = protocol
    for name, data in [("materials", material), ("protocol", protocol)]:
        (root / f"{name}.json").write_text(w.pack(data))
    seal = w.digest(material)
    capture_row = material["captures"][0]
    portfolio.save(root / "allocation.json", dict(seal=seal, selected=[capture_row]))
    folder = root / "0"
    tool = dict(selected=0, diff="test diff")
    plan = w.load(folder / "plan.json")
    original = dict(stop="candidate ready for independent check", tool=tool)
    report = dict(
        original,
        mode="simplify",
        packages=[plan["files"][k]["sha256"] for k in ("prior.whl", "current.whl")],
        checks=portfolio.checkpoint.checksum(folder / "tests.zip"),
    )
    portfolio.save(folder / "study.json", report)
    portfolio.save(folder / "verified.json", tool)
    portfolio.save(folder / "judgment.json", dict(passed=True, study=w.digest(original)))
    portfolio.save(
        folder / "outcome.json",
        dict(**capture_row, seconds=1, state="verified", artifact=portfolio.artifact(folder)),
    )
    out = tmp_path / "checked.patch"
    delivery.inspect(root, seal, export=(0, out))
    assert out.read_text() == "test diff"
    with pytest.raises(FileExistsError):
        delivery.inspect(root, seal, export=(0, out))


def test_claim_must_match_original_allocation(tmp_path, monkeypatch):
    mock_runtime(monkeypatch)
    monkeypatch.setattr(intake, "fetch", capture)
    root = tmp_path / "scope"
    seal = portfolio.collect(root, ["many"], 1)
    monkeypatch.setattr(intake, "run", lambda *args, **kwargs: 1)
    list(portfolio.run(root, seal))
    claim = root / "0/started.json"
    claim.write_text("{}")
    with pytest.raises(ValueError, match="changed claim"):
        list(portfolio.run(root, seal, resume=True))
