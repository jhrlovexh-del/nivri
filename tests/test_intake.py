import io
import json
import tarfile
import zipfile

import pytest

from nivri import intake


def test_limited_source_archive_no_extraction(tmp_path):
    stream = io.BytesIO()
    source = b"assert False"
    with tarfile.open(mode="w:gz", fileobj=stream) as tar:
        entry = tarfile.TarInfo("../../test_fake.py")
        entry.size = len(source)
        tar.addfile(entry, io.BytesIO(source))
        pointer = tarfile.TarInfo("test_alias.py")
        pointer.type = tarfile.SYMTYPE
        pointer.linkname = "test_fake.py"
        tar.addfile(pointer)
    with zipfile.ZipFile(io.BytesIO(intake.source_tests(stream.getvalue()))) as archive:
        assert archive.namelist() == ["test_0.py"]
        assert archive.read("test_0.py") == source


def test_freeze_before_fetch_and_detect_changes(tmp_path, monkeypatch):
    path = tmp_path / "pilot"
    wheel = b"content"
    tests = b"PKtest"

    def file(version, sdist=False):
        name = "pkg-" + version + (".zip" if sdist else "-py3-none-any.whl")
        data = tests if sdist else wheel
        return dict(
            filename=name,
            url="https://files.pythonhosted.org/packages/" + name,
            size=len(data),
            digests=dict(sha256=intake.sha(data)),
            packagetype="sdist" if sdist else "bdist_wheel",
        )

    metadata = dict(
        info=dict(name="pkg"),
        releases={v: [file(v), file(v, True)] for v in ("1.2.3", "1.3.0", "1.3.1", "1.4.0rc1")},
    )

    def download(url):
        if url == "https://pypi.org/pypi/pkg/json":
            return json.dumps(metadata).encode()
        assert (path / "plan.json").is_file()
        return tests if url.endswith(".zip") else wheel

    monkeypatch.setattr(intake, "download", download)
    result = intake.fetch("Pkg", path)
    assert result["versions"] == ["1.2.3", "1.3.1"]
    with pytest.raises(ValueError, match="material"):
        intake.run(path, "wrong")
    (path / "prior.whl").write_bytes(b"different")
    with pytest.raises(ValueError, match="changed release"):
        intake.run(path, result["digest"])
    with pytest.raises(ValueError, match="name"):
        intake.fetch("other/host", tmp_path / "bad")
    metadata["releases"]["1.3.1"][0]["url"] = "https://example.org/packages/pkg.whl"
    with pytest.raises(ValueError, match="location"):
        intake.fetch("pkg", tmp_path / "blocked")


def test_watch_skips_duplicate_packages_and_never_retries_reserved_version(tmp_path, monkeypatch):
    calls = []
    checks = []
    fingerprint = ["same"]
    monkeypatch.setattr(intake.investigate.LocalModel, "configured", lambda: True)

    def proposal(project):
        checks.append(project)
        return dict(
            versions=["1.0", "1.1"],
            project=project,
            files={k: dict(sha256=fingerprint[0]) for k in ("current.whl", "source")},
        )

    def materialize(plan, folder):
        (folder / "plan.json").write_text(json.dumps(plan))
        if plan["project"] == "interrupted":
            raise OSError("disconnected")
        return dict(digest="test", versions=plan["versions"])

    def run(folder, digest, library):
        calls.append(library)
        (folder / "verified.json").write_text("{}")
        return 0

    monkeypatch.setattr(intake, "proposal", proposal)
    monkeypatch.setattr(intake, "materialize", materialize)
    monkeypatch.setattr(intake, "run", run)

    def tick():
        return [
            e["state"]
            for e in intake.watch(
                tmp_path, ["one", "One", "interrupted", "two"], budget=2, polls=1, interval=900
            )
        ]

    assert tick() == ["verified", "unavailable"]
    assert checks == ["one", "interrupted"]
    assert tick() == ["unchanged", "reserved", "verified"]
    assert calls == [tmp_path / "tools.sqlite"] * 2
    fingerprint[0] = "new"
    assert tick() == ["changed_artifact", "reserved", "changed_artifact"]
    count = len(checks)
    (tmp_path / "STOP").touch()
    assert tick() == [] and len(checks) == count
    with pytest.raises(ValueError):
        list(intake.watch(tmp_path, ["one", "https://other"], polls=1, budget=1, interval=900))
    assert len(checks) == count


def test_watch_freezes_local_consumer_separately(tmp_path, monkeypatch):
    src = tmp_path / "user.zip"
    src.write_bytes(b"local")
    monkeypatch.setattr(intake.investigate.LocalModel, "configured", lambda: True)
    monkeypatch.setattr(intake, "proposal", lambda name: dict(versions=["1.0", "1.1"]))

    def materialize(plan, folder):
        src.write_bytes(b"new")
        return dict(digest="frozen")

    monkeypatch.setattr(intake, "materialize", materialize)

    def run(folder, digest, lib, preserve):
        assert preserve.read_bytes() == b"local"
        return 1

    monkeypatch.setattr(intake, "run", run)
    options = dict(polls=1, budget=1, interval=900, preserve=src)
    with pytest.raises(ValueError, match="one package"):
        list(intake.watch(tmp_path, ["a", "b"], **options))
    result = list(intake.watch(tmp_path, ["a"], **options))[0]
    assert result["consumer"] == intake.sha(b"local") and result["state"] == "unverified"
