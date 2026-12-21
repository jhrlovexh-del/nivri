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
