"""Verify public integration ancestry and exercise historical CLIs on synthetic data only."""

import io
import json
import os
import re
import subprocess as sp
import sys
import tempfile
import zipfile
from pathlib import Path

work = Path(__file__).resolve().parents[1]
py = sys.executable
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def git(*args):
    return sp.check_output(["git", *args], cwd=work, text=True).strip()


def verify(dest):
    history = re.findall(
        r"^\| (?:main|#\d+) \| `([a-f0-9]{40})`",
        (work / "docs/integration.md").read_text("utf-8"),
        re.M,
    )
    assert len(history) == len(set(history)) == 53
    for older, newer in zip(history, history[1:] + ["HEAD"]):
        assert git("merge-base", older, newer) == older, (
            "Use a full clone containing the integration chain"
        )

    def cmd(at, home, *args, body={}):
        p = sp.run(
            [py, "-I", "-B", "-X", "utf8", "nivri.py", *args],
            cwd=at,
            env={**env, "NIVRI_HOME": str(home)},
            input=json.dumps(body),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        if p.returncode:
            raise Exception(str(at) + str(args) + p.stderr[:450])
        return json.loads(p.stdout)

    for index, tip in enumerate(history):
        sub = dest / tip[:8]
        sub.mkdir(parents=True)
        old = sub / "old"
        with zipfile.ZipFile(
            io.BytesIO(
                sp.check_output(["git", "archive", "--format=zip", tip, "nivri", "nivri.py"], cwd=work)
            )
        ) as z:
            z.extractall(old)
        before = sub / "initial"
        after = sub / "preview"
        back = sub / "back"
        saved = sub / "export.jsonl"
        cmd(old, before, "init", "--names", "One", "Two")
        cmd(
            old,
            before,
            "run",
            body=dict(op="project", key="case", role=1, title="Case", goal="Check", version="v1"),
        )
        original = cmd(old, before, "status")
        first = cmd(old, before, "export", str(saved))
        result = cmd(work, before, "stage", str(saved), str(after))
        assert (
            result["verified"] == first["checksum"]
            and result["projects"] == 1
            and result["members"] == 2
        )
        assert [m["binding"]["mode"] for m in cmd(work, after, "status")["members"]] == ["off", "off"]
        cmd(work, after, "run", body=dict(op="member", name="Trial", lens=1))
        assert len(cmd(work, after, "status")["members"]) == 3
        assert cmd(old, back, "restore", str(after / "rollback.jsonl"))["verified"] == first["checksum"]
        assert (
            cmd(old, back, "status") == original
            and cmd(old, back, "export", str(sub / "back.jsonl")) == first
        )
        assert cmd(old, before, "export", str(sub / "unchanged.jsonl")) == first
        print(f"migration {index} {tip} PASS", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    with tempfile.TemporaryDirectory() as root:
        verify(Path(root))
