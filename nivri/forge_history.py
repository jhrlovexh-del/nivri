"""Offline regression on sealed artifacts. Replays never become new observations."""

import json
import re
from hashlib import sha256

from . import forge_program as program
from . import forge_sources
from .store import database, require


def checked(root, name, expected):
    path = root / name
    require(not path.is_symlink() and path.stat().st_size <= 6000000, "异常证据文件")
    data = path.read_bytes()
    require(sha256(data).hexdigest() == expected, "研究证据已变化")
    return data


def history(db, prior):
    cases = []
    versions = set()
    with database(db) as s:
        while prior:
            token = prior["run"]
            require(re.fullmatch("[a-f0-9]{32}", token) and len(cases) < 24, "方法历史异常")
            row = s.last("forge_result", token)
            require(row and row["status"] == "reviewed", "缺少已核验的历史")
            cases.append((token, row["sha"], prior["sha"]))
            versions.add(prior["id"])
            parent = prior["parent"]
            if not parent:
                break
            older = s.by_id("forge_version", parent)
            require(
                older and older["key"] == prior["key"] and older["id"] < prior["id"], "方法来源不符"
            )
            prior = older
        rejected = {row["run"] for row in s.get("forge_reject")}
        # Protect effective transfers too, without adding negative screens to
        # the cost of every subsequent upgrade.
        for row in s.get("forge_result"):
            if row["status"] != "reviewed" or row["key"] in rejected:
                continue
            token = row["key"]
            if not re.fullmatch("[a-f0-9]{32}", token) or any(c[0] == token for c in cases):
                continue
            start = s.last("forge_start", token)
            if not start:
                continue
            if "prior" in start:
                parent = start["prior"]
            else:
                root = db.parent / "forge" / token
                if not root.is_dir():
                    continue
                require(root.resolve().parent == (db.parent / "forge").resolve(), "目录越界")
                parent = json.loads(checked(root, "protocol.json", start["protocol"]))["prior"]
            if parent in versions:
                cases.append((token, row["sha"], None))
    return cases


def replay(folder, cases, tool, *, ablate=None):
    from .forge import patch, receipt

    reports = []
    for token, seal, version in cases:
        root = folder / token
        require(root.resolve().parent == folder.resolve(), "目录越界")
        result = json.loads(checked(root, "outcome.json", seal))
        require(result["run"] == token and result.get("upgrade") == version, "历史版本不符")
        meta = json.loads(checked(root, "source.json", result["input"]))
        original = forge_sources.sources(checked(root, "input.whl", meta["sha256"]))
        previous = checked(root, "changes.diff", result["patch"])
        revised = program.apply(original, tool)
        audit = program.verify(original, revised)
        score = receipt(original, revised, audit)
        require(score["after"] <= result["after"], "历史告警回升")
        if result["after"] == 0:
            require(patch(original, revised).encode() == previous, "历史完整补丁不一致")
        else:
            old = json.loads(checked(root, "review.json", result["review"]))
            require(
                all(
                    not row[0] or (audit[p][0] and audit[p][0][2] <= row[0][2])
                    for p, row in old.items()
                ),
                "历史修复丢失",
            )
        if ablate and version is None:
            # Measure necessity, not a correlation with the most recent upgrade.
            removed = []
            for i in range(len(ablate)):
                subset = ablate[:i] + ablate[i + 1 :]
                variant = program.apply(original, program.compile_tool(subset)) if subset else original
                if variant == revised:
                    removed.append(0)
                elif variant == original:
                    removed.append(score["before"] - score["after"])
                else:
                    partial = receipt(original, variant, program.verify(original, variant))
                    removed.append(partial["after"] - score["after"])
            score["warnings_returned_without_each_rule"] = removed
        reports.append(dict(run=token, package=meta["package"], **score))
    return reports
