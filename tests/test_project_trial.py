from nivri.project_trial import inspect_tree, rank


def test_candidates():
    assert rank(
        [["a/x", "MIT", True, False, 500, 5, "main"], ["b/y", "MIT", False, False, 200, 5, "main"]]
    ) == ["b/y"]


def test_case(tmp_path):
    (tmp_path / "Read.md").write_text("[go](notes.md)\n")
    (tmp_path / "Notes.md").write_text("ok")
    assert inspect_tree(tmp_path)["issues"][0]["replacement"] == "Notes.md"


def test_inline_example(tmp_path):
    (tmp_path / "Read.md").write_text("`[go](notes.md)`\n")
    assert not inspect_tree(tmp_path)["issues"]


def test_ambiguous(tmp_path):
    for sub in ("x", "y"):
        (tmp_path / sub).mkdir()
        (tmp_path / sub / "notes.md").touch()
    (tmp_path / "Read.md").write_text("[go](notes.md)\n")
    assert inspect_tree(tmp_path)["issues"][0]["replacement"] is None


def test_generation(tmp_path):
    import subprocess
    import sys

    from nivri.project_trial import generate

    root = tmp_path / "source"
    root.mkdir()
    (root / "guide").mkdir()
    (root / "guide" / "help.md").touch()
    raw = b"[start](help.md#usage)\r\n"
    (root / "README.md").write_bytes(raw)
    out = tmp_path / "bundle"
    assert generate(root, out) == 1
    cmd = [sys.executable, "-I", str(out / "repair.py")]
    assert subprocess.check_output(cmd, input=raw) == b"[start](guide/help.md#usage)\r\n"
    assert subprocess.run(cmd, input=raw + b"!", capture_output=True).returncode
    assert (root / "README.md").read_bytes() == raw
