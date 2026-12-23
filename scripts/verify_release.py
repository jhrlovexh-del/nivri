"""Check a completed offline release against a separately supplied artifact pin."""

import argparse
import json
from pathlib import Path

from nivri import checkpoint, isolated_release
from nivri import workshop as w
from nivri.store import require


def verify(root, pin):
    out = root / "delivery"
    result = w.load(root / "outcome.json")
    manifest = w.load(out / "manifest.json")
    plan = w.load(root / "protocol.json")
    selected = w.load(root / "selection.json")
    proof = w.load(root / "acceptance.json")
    require(
        result == manifest
        and result["state"] == "delivered"
        and result["engine"] == plan["engine"]
        and w.digest(plan) == selected["policy"]
        and w.digest(proof) == manifest["acceptance"]
        and proof["passed"] is True,
        "invalid delivery evidence",
    )
    for key in ("artifact", "original"):
        require(Path(result[key]).name == result[key], "invalid path")
    candidate = out / result["artifact"]
    original = out / result["original"]
    require(
        pin
        == manifest["sha256"]
        == proof["artifact"]
        == selected["wheel"]
        == checkpoint.checksum(candidate)
        and checkpoint.checksum(original)
        == checkpoint.checksum(root / "current.whl")
        == plan["release"]["asset"]["sha256"]
        and checkpoint.checksum(out / "implementation.patch") == proof["patch"] == selected["diff"],
        "changed release",
    )
    files = isolated_release.archive(candidate.read_bytes())
    upstream = isolated_release.archive(original.read_bytes())
    path = plan["apis"][selected["kind"]]["path"]
    require(
        files[path] == (out / path).read_bytes()
        and files[path] != upstream[path]
        and all(files.get(p) == b for p, b in upstream.items() if p != path and ".dist-info/" not in p),
        "unexpected source edits",
    )
    require(
        w.digest(w.load(root / "public.json")) == plan["public"]
        and w.digest(w.load(root / "blind.json")) == plan["holdout"],
        "changed cases",
    )
    a, b = proof["suites"]
    before, after, restored = proof["operation"]["results"]
    require(
        a == b
        and a["installed"]
        and a["ok"]
        and a["count"] > 0
        and not a["skipped"]
        and before == restored
        and before[0][0] != "error"
        and after[0][0] == "error"
        and before[1:] == after[1:],
        "incomplete installation or rollback",
    )
    return dict(artifact=result["artifact"], sha256=pin, tests=a["count"], rollback=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("sha256")
    args = p.parse_args()
    print(json.dumps(verify(args.root, args.sha256)))
