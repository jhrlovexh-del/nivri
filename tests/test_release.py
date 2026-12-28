"""Keep the CLI, package manifests and reproducible installs on the same version."""

import json
import tomllib
from pathlib import Path

from nivri import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_release_versions():
    def read(name):
        return (ROOT / name).read_text(encoding="utf-8")

    assert tomllib.loads(read("pyproject.toml"))["project"]["version"] == __version__
    lock = tomllib.loads(read("uv.lock"))
    assert [x["version"] for x in lock["package"] if x["name"] == "nivri"] == [__version__]
    assert json.loads(read("ui/package.json"))["version"] == __version__
    js_lock = json.loads(read("ui/package-lock.json"))
    assert js_lock["version"] == js_lock["packages"][""]["version"] == __version__
