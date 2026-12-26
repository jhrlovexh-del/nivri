"""A manifest is data, never project code, and every delivery must point back to that data."""

import json
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

from nivri import brief_material, cli
from nivri import manifest_fields as fields
from nivri import manifest_source as source
from nivri import release_handover as release
from nivri.store import database

FIRST = b'[project]\nname="sample"\nversion="1.0"\nrequires-python=">=3.11"\ndependencies=["Ab.C>=2,<4","gone==2"]\n'
LAST = FIRST.replace(b"1.0", b"1.1").replace(b'Ab.C>=2,<4","gone==2', b'ab-c<4,>=2","extra>=1')
JS = b'{"name":"client","version":"1.0.0","dependencies":{"demo":"^1"},"scripts":{"install":"unused-private-value"}}'


def git(repo, *args, data=None):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    return (
        subprocess.run(
            [
                "git",
                "-c",
                "user.name=fixture",
                "-c",
                "user.email=local",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "core.autocrlf=false",
                *args,
            ],
            cwd=repo,
            env=env,
            input=data,
            capture_output=True,
            check=True,
        )
        .stdout.decode("ascii")
        .strip()
    )


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    root = tmp_path_factory.mktemp("two versions")
    git(root, "init", "-q")
    (root / "ui").mkdir()
    revisions = []
    for py, js in ((FIRST, JS), (LAST, JS.replace(b"^1", b"^2"))):
        (root / "pyproject.toml").write_bytes(py)
        (root / "ui/package.json").write_bytes(js)
        git(root, "add", "--", "pyproject.toml", "ui/package.json")
        git(root, "commit", "-qm", "demo")
        revisions.append(git(root, "rev-parse", "HEAD"))
    (root / "pyproject.toml").write_text("working-copy-is-not-a-commit", encoding="utf8")
    obj = git(root, "hash-object", "-w", "--stdin", data=b"outside")
    git(root, "update-index", "--add", "--cacheinfo", f"120000,{obj},package.json")
    git(root, "commit", "-qm", "invalid link")
    return root, *revisions, git(root, "rev-parse", "HEAD"), obj


def test_commits_are_immutable_and_never_run_project_code(repo, monkeypatch):
    folder, first, last, _, _ = repo
    run = subprocess.run
    calls = []

    def audit(cmd, **kwargs):
        assert isinstance(cmd, list) and Path(cmd[0]).stem.lower() == "git"
        assert "--no-lazy-fetch" in cmd and "--no-replace-objects" in cmd
        assert not kwargs.get("shell") and kwargs["cwd"] == folder.resolve()
        env = kwargs["env"]
        assert env["GIT_ALLOW_PROTOCOL"] == "" and env["GIT_TERMINAL_PROMPT"] == "0"
        assert "GIT_DIR" not in env and "NIVRI_PRIVATE_TEST" not in env
        part = cmd[cmd.index("gc.auto=0") + 1 :]
        assert part[0] in {"rev-parse", "cat-file", "ls-tree"}
        calls.append(part)
        return run(cmd, **kwargs)

    monkeypatch.setenv("GIT_DIR", "not-this-repository")
    monkeypatch.setenv("NIVRI_PRIVATE_TEST", "hidden")
    monkeypatch.setattr(subprocess, "run", audit)
    bundle = release.compare(folder, first[:10].upper(), last[:10])
    assert [v["commit"] for v in bundle["versions"]] == [first, last]
    assert [c["field"] for c in bundle["changes"]] == [
        "project.dependencies/extra",
        "project.dependencies/gone",
        "project.version",
        "dependencies/demo",
    ]
    assert bundle["changes"][0]["before"] is None and bundle["changes"][1]["after"] is None
    assert len([c for c in calls if c[:2] == ["cat-file", "blob"]]) == 4
    assert "unused-private-value" not in json.dumps(bundle)
    assert "working-copy" not in json.dumps(bundle)
    assert "ab-c" in release.observed(bundle["versions"][1])


@pytest.fixture(scope="module")
def completed(repo, tmp_path_factory):
    root, a, b, *_ = repo
    path = tmp_path_factory.mktemp("private output") / "project"
    meta = cli.run(["compare-releases", str(root), a, b, str(path)])
    return path, meta


def test_compare_and_check_with_no_daily_home_access(repo, completed, tmp_path, monkeypatch):
    folder, first, last, *_ = repo
    path, meta = completed
    monkeypatch.setenv("NIVRI_HOME", str(tmp_path / "daily"))
    proof = meta["proof"]
    cmd = ["check-releases", str(folder), str(path), "--expect", proof]
    assert cli.run(cmd) == dict(verified=True, commits=[first, last], changes=4, proof=proof)
    brief = (path / release.BRIEF).read_text("utf8")
    assert first in brief and last in brief and "本机模型调用 0 次" in brief and "兼容性" in brief
    assert "未声明 → extra>=1" in (path / release.DETAIL).read_text("utf8")
    with database(path / "personal.sqlite3") as s:
        assert len(list(s.get("mission"))) == 1
        assert not any(e["action"] == "request" for e in s.get("mission_event"))
    assert not (tmp_path / "daily").exists()
    with pytest.raises(ValueError):
        release.build(folder, first, last, path)
    with pytest.raises(ValueError):
        release.verify(folder, path, "0" * 64)
    from nivri import web

    opens = []
    monkeypatch.setattr(web, "serve_local", lambda *args, **kw: opens.append((args, kw)))
    cli.run([*cmd, "--open", "--port", "8012"])
    assert opens == [((path.resolve(), 8012, True), dict(personal=True))]
    with pytest.raises(ValueError):
        cli.run([*cmd[:-1], "0" * 64, "--open"])
    assert len(opens) == 1


@pytest.mark.parametrize(
    "name",
    [release.BRIEF, release.DETAIL, release.CARD, release.CATALOG, release.BACKUP, "personal.sqlite3"],
)
def test_altered_output_never_passes(repo, completed, tmp_path, name, monkeypatch):
    source_dir, meta = completed
    path = tmp_path / "moved"
    shutil.copytree(source_dir, path)
    saved = json.loads((path / release.CATALOG).read_text("utf8"))
    monkeypatch.setattr(release, "compare", lambda *args: saved)
    if name == "personal.sqlite3":
        conn = sqlite3.connect(path / name)
        try:
            conn.execute("update entries set stamp='changed' where kind='note'")
            conn.commit()
        finally:
            conn.close()
    else:
        with (path / name).open("ab") as f:
            f.write(b"corrupt")
    with pytest.raises(ValueError):
        release.verify(repo[0], path, meta["proof"])


def test_stops_on_link_non_commit_and_identical_revision(repo, tmp_path):
    folder, first, last, bad, obj = repo
    for pair in ((first, first), (bad, last), (obj, last)):
        with pytest.raises(ValueError):
            release.build(folder, *pair, tmp_path / "output")
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError):
        source.repository(folder / "ui")


@pytest.mark.parametrize(
    "value", ["HEAD", "-c", "../x", "12345", "a" * 65, "abcdef0~2", "abcdef0:x", None, False]
)
def test_reject_expressions_before_calling_git(value):
    with pytest.raises(ValueError):
        source.commit(lambda *_: pytest.fail("raw expression sent to git"), value)


def test_explicit_remote_paths_do_not_trigger_file_access(tmp_path):
    path = "//remote.invalid/share/workspace"
    for action in (
        lambda: source.repository(path),
        lambda: release.verify(tmp_path, path, "0" * 64),
        lambda: release.build(tmp_path, "a" * 40, "b" * 40, path),
    ):
        with pytest.raises(ValueError, match="本机路径"):
            action()


def test_multiple_matches_missing_blobs_and_oversized_objects():
    with pytest.raises(ValueError):
        source.commit(lambda *_: b"a" * 40 + b"\n" + b"a" * 39 + b"b", "a" * 9)
    for size in ("-", str(source.CAP + 1), "0"):

        def fake(*args):
            assert args[0] == "ls-tree"
            return f"100644 blob {'a' * 40} {size}\tpackage.json\0".encode()

        with pytest.raises(ValueError):
            source.snapshot(fake, "a" * 40)
    with pytest.raises(ValueError):
        source.snapshot(lambda *_: b"", "a" * 40)


@pytest.mark.parametrize(
    "raw",
    [
        b'{"name":"a","name":"b"}',
        b'{"name":"a","version":false}',
        b'{"name":"a","dependencies":{"demo":"../outside"}}',
        b'{"name":"a","dependencies":{"x":"file:private"}}',
        b'{"name":"a","dependencies":{"x":"git+private"}}',
        b'{"name":"a","dependencies":{"x":"   "}}',
        b'{"name":"a","engines":{"node":"https://outside.invalid"}}',
        b'{"name":"demo","unused":NaN}',
        b'{"version":"1.0","scripts":{"x":"a","x":"b"}}',
        b'{"name":false}',
        b"{}",
        b"\xff",
    ],
)
def test_unsupported_node_fields_or_duplicate_keys_do_not_leak(raw):
    with pytest.raises(ValueError) as exc:
        fields.extract("package.json", raw)
    assert "private" not in str(exc.value) and "outside" not in str(exc.value)


@pytest.mark.parametrize(
    "raw",
    [
        FIRST + b'dynamic=["dependencies"]\n',
        FIRST.replace(b"gone==2", b"ab-c==4"),
        FIRST.replace(b"gone==2", b"gone @ https://outside.invalid/private"),
        FIRST.replace(b"gone==2", b"gone @ file:///private"),
        FIRST.replace(b">=3.11", b"private"),
        FIRST.replace(b"1.0", b"private"),
        FIRST.replace(b"sample", b"@private/sample"),
        FIRST.replace(b'"gone==2"', b"1"),
        b"[project]\n",
        b"[build-system]\n",
    ],
)
def test_nonstatic_python_declarations_do_not_leak(raw):
    with pytest.raises(ValueError) as exc:
        fields.extract("pyproject.toml", raw)
    assert "private" not in str(exc.value)


def test_large_declaration_diff_remains_inspectable_and_marker_survives():
    raw = json.dumps({"dependencies": {f"client-{n}": "1.2.3" for n in range(300)}}).encode()
    data = fields.extract("package.json", raw)
    assert "300 项" in release.group(data, "dependencies/")
    assert (
        len(release.changes([dict(files=[]), dict(files=[dict(path="package.json", fields=data)])]))
        == 300
    )
    marker = FIRST.replace(b"gone==2", b"gone[extra]==2; python_version < '3.12'")
    assert "python_version" in fields.extract("pyproject.toml", marker)["project.dependencies/gone"]


def test_exception_discards_partial_workspace_without_changing_inputs(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "compare", lambda *_: {})

    def fail(path, bundle):
        path.write_bytes(b"temporary")
        raise ValueError("halt")

    monkeypatch.setattr(release, "handover", fail)
    with pytest.raises(ValueError, match="halt"):
        release.build(tmp_path, "1", "2", tmp_path / "incomplete")
    assert not list(tmp_path.iterdir())


def test_malformed_provenance_cannot_enter_brief():
    original = dict(commit="a" * 40, files=["package.json"], snapshot="c" * 64)
    for edit in (
        dict(commit="HEAD"),
        dict(files=["../private"]),
        dict(files=["package.json"] * 2),
        dict(snapshot="unknown"),
        dict(extra="unverified"),
    ):
        with pytest.raises(ValueError):
            brief_material.release_source(
                dict(source="Git " + "a" * 40, release_origin=dict(original, **edit))
            )
