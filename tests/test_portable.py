"""Public templates contain only built-in fields. Private restore remains atomic for callers."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from test_handoff import confirm
from test_profiles import profile

from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.service import state
from nivri.store import database, encode, export_file, restore_file
from nivri.team import setup


def test_caught_restore_exception_cannot_leave_part_of_a_team(tmp_path):
    path = tmp_path / "snapshot"
    with database() as s:
        setup(s, ["One", "Two"])
        export_file(s, path)
    damaged = tmp_path / "damaged"
    damaged.write_text(path.read_text(encoding="utf8").replace("One", "Oops"), encoding="utf8")
    db = tmp_path / "empty.sqlite3"
    with database(db) as s:
        with pytest.raises(ValueError):
            restore_file(s, damaged)
        assert not list(s.get("member")) and not list(s.get("start"))
        restore_file(s, path)
    with database(db) as s:
        assert [m["name"] for m in state(s)["members"]] == ["One", "Two"]


@pytest.mark.parametrize("lens", range(1, 7))
def test_template_round_trip_excludes_identity_and_authorization(lens):
    with database() as s:
        setup(s, [], goal="sensitive goal")
        person = confirm(s, profile(name="private name", lens=lens, mission="private custom text"))
        cmd = dict(op="owner_template", role=person["role"])
        gate = OwnerChanges()
        before = s.conn.total_changes
        data = gate.action(s, "personal", cmd)
        assert s.conn.total_changes == before
        assert set(data) == set("version name mission lens question test boundary skills".split())
        assert data["lens"] == lens and len(data["skills"]) == 1
        assert "private" not in encode(data) and "sensitive" not in encode(data)
        with pytest.raises(ValueError):
            gate.action(s, "personal", dict(cmd, include_private=True))
        with pytest.raises(ValueError):
            agent(s, person["role"], cmd)
    with database() as other:
        setup(other, [])
        change = dict(op="profile_import", template=encode(data), include_skills=True)
        confirm(other, change)
        (m,) = state(other)["members"]
        assert m["binding"]["mode"] == "off" and m["lens"] == lens
        assert not list(other.get("binding"))


def test_offline_cli_template_does_not_overwrite_or_copy_private_data(tmp_path):
    root = Path(__file__).resolve().parents[1]
    out = tmp_path / "portable.json"

    def run(*args):
        return subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", "nivri.py", *args],
            cwd=root,
            env={**os.environ, "NIVRI_HOME": str(tmp_path / "workspace")},
            capture_output=True,
            encoding="utf-8",
        )

    assert run("init", "--names", "NotPublic", "--goal", "local-only").returncode == 0
    assert run("public-template", "1", str(out)).returncode == 0
    first = out.read_text(encoding="utf-8")
    assert json.loads(first)["lens"] == 1 and "NotPublic" not in first and "local-only" not in first
    assert (
        run("public-template", "1", str(out)).returncode != 0
        and out.read_text(encoding="utf8") == first
    )
    assert run("demo").returncode == 0


def test_review_keeps_numbered_outcomes_and_names_existing_test_modules():
    root = Path(__file__).resolve().parents[1]
    expected = [
        f"{group}{n + 1}"
        for group, count in zip("ABCX", (7, 12, 6, 6), strict=True)
        for n in range(count)
    ]
    for name in ["acceptance.md", "review-0.22.md"]:
        rows = (root / "docs" / name).read_text(encoding="utf-8").splitlines()
        tagged = [row for row in rows if re.match(r"^\| [ABCX]\d+ ", row)]
        assert [row.split()[1] for row in tagged] == expected
        if name.startswith("review"):
            for row in tagged:
                for stem in row.split("|")[3].strip().split("、"):
                    assert (root / "tests" / f"test_{stem}.py").is_file(), stem
