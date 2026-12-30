"""Rebuild every accepted artifact from the recorded edits. Never execute the target."""

import argparse
import difflib
import re
from pathlib import Path

from . import checkpoint, field_checks, field_synthesis, isolated_release, maintenance_study, workshop
from .field_intake import save
from .store import require


def ledger(folder, outcome):
    deferred = folder.name == "transfer" and workshop.load(folder.parent / "decision.json").get(
        "tools_first"
    )
    if folder.name == "tools" or (deferred and not outcome["requests"]):
        require(not list(folder.glob("*-request.json")), "unexpected request")
        require(
            not outcome["requests"] and not outcome["contributions"], "unexpected tools attribution"
        )
        return {}
    roster = workshop.load(folder / "assignments.json")
    responses = {}
    for entry in roster:
        seat = entry["seat"]
        require(seat in ("editor", "challenger") and seat not in responses, "seat mismatch")
        request = workshop.load(folder / f"{seat}-request.json")
        receipt = workshop.load(folder / f"{seat}-reply.json")
        require(
            request["assignment"] == entry
            and receipt["seat"] == seat
            and receipt["key"] == entry["key"]
            and request["request_hash"]
            == workshop.digest(request["request"])
            == receipt["request_hash"],
            "request mismatch",
        )
        responses[seat] = receipt
    require(
        len(responses) == outcome["requests"] == 2
        and [workshop.digest(r) for r in responses.values()] == workshop.load(folder / "reveal.json"),
        "changed reply",
    )
    return responses


def replay(raw, folder, item, outcome):
    require(checkpoint.checksum(folder / "result.json") == workshop.digest(outcome), "changed result")
    require(
        maintenance_study.acceptable(
            *(workshop.load(folder / (k + ".json")) for k in ("original", "candidate", "rollback"))
        ),
        "inconsistent gate",
    )
    responses = ledger(folder, outcome)
    files = isolated_release.archive(raw)
    edits = {}
    sources = set()
    delta = []
    methods = []
    trials = 0
    for index, (path, _, _) in enumerate(item["diagnosis"]["examples"]):
        require(path in files and field_checks.implementation(path), "invalid target")
        old = text = files[path].decode()
        program = workshop.load(folder / f"search-{index}.json")
        trials += program["trials"]
        for step in program["steps"]:
            left, right, new = step["left"], step["right"], step["new"]
            require(0 <= left <= right <= len(text), "invalid edit")
            methods.append(step["method"])
            if step["method"] == "member":
                receipt = responses[step["seat"]]
                reply = receipt["reply"]
                require(
                    reply["finish"] == "stop"
                    and field_synthesis.proposal_line(reply["text"]).strip() == new.strip(),
                    "candidate attribution mismatch",
                )
                sources.add(receipt["key"])
            else:
                require(
                    not step["seat"] and step["method"] in field_synthesis.METHODS, "unrecognized edit"
                )
            text = text[:left] + new + text[right:]
        edits[path] = text.encode()
        delta.extend(
            difflib.unified_diff(old.splitlines(True), text.splitlines(True), "a/" + path, "b/" + path)
        )
    require(
        sources == set(outcome["contributions"])
        and methods == outcome["methods"]
        and trials == outcome["trials"],
        "changed contribution",
    )
    require("".join(delta).encode() == (folder / "change.diff").read_bytes(), "changed patch")
    filename, wheel = isolated_release.build(raw, edits, item["release"]["version"])
    require(
        filename == outcome["wheel"]
        and checkpoint.checksum(folder / filename) == outcome["sha256"]
        and (folder / filename).read_bytes() == wheel,
        "changed wheel",
    )


def summarize(root):
    report = root / "study" / "report.json"
    require(
        workshop.load(root / "completion.json")["report"] == checkpoint.checksum(report),
        "changed report",
    )
    rows = workshop.load(report)
    queue = workshop.load(root / "scan" / "queue.json")
    protocol = workshop.load(root / "study" / "protocol.json")
    require(
        len(rows) == min(protocol["limit"], len(queue))
        and workshop.digest(queue) == protocol["cohort"],
        "missing or changed task",
    )
    records = []
    for i, row in enumerate(rows):
        folder = root / "study" / str(i)
        item = workshop.load(folder / "input.json")
        release = item["release"]
        require(item == queue[i] and release["project"] == row["project"], "task changed")
        key = release["sha256"]
        require(re.fullmatch("[a-f0-9]{64}", key), "unknown artifact")
        path = root / "pool" / (key + ".whl")
        require(checkpoint.checksum(path) == key, "original changed")
        if "blocked" in row:
            records.append(row)
            continue
        decision = workshop.load(folder / "decision.json")
        arms = row["arms"]
        expected = set(maintenance_study.ARMS if decision["use"] else maintenance_study.ARMS[:3])
        require(set(arms) == set(decision["order"]) == expected, "changed arms")
        for name, outcome in arms.items():
            if outcome["accepted"]:
                replay(path.read_bytes(), folder / name, item, outcome)
        same = (
            all(o["accepted"] for o in arms.values()) and len({o["sha256"] for o in arms.values()}) == 1
        )
        fastest = min(arms, key=lambda k: arms[k]["seconds"]) if same else None
        records.append(
            dict(
                project=row["project"],
                archive=key,
                identical=same,
                fastest=fastest,
                seconds={k: v["seconds"] for k, v in arms.items()},
                used_lesson=decision["use"],
                member_edits={k: v.get("methods", []).count("member") for k, v in arms.items()},
            )
        )
    return records


def policy(root):
    rows = summarize(root)
    rec = recommend(rows)
    families = {
        j["issue"]["diagnostic"].split(":")[0][:20]
        for i, row in enumerate(rows)
        if row.get("identical") and row["used_lesson"]
        for j in workshop.load(root / "study" / str(i) / "decision.json")["jobs"]
    }
    return dict(
        tools_first=rec["tools_first"] and len(families) == 1,
        family=next(iter(families)) if len(families) == 1 else "",
        archives=[row["archive"] for row in rows if "archive" in row],
        evidence=workshop.digest(rows),
    )


def recommend(rows):
    comparable = [r for r in rows if r.get("identical") and r["used_lesson"]]
    # A recommendation does not grant consent to automate a call or bypass review.
    tools_first = (
        len(comparable) == len(rows) >= 3
        and all(r.get("archive") and r.get("project") for r in comparable)
        and len({r["archive"] for r in comparable}) == len(rows)
        and len({r["project"].casefold() for r in comparable}) == len(rows)
        and all(r["fastest"] == "tools" for r in comparable)
    )
    return dict(
        observations=len(comparable),
        tools_first=tools_first,
        cost_scope="strict compilation to installed wheel only",
        fallback="Retain the team on ambiguous results, new diagnostics or mandatory review.",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    rows = summarize(args.root)
    summary = dict(rows=rows, recommendation=recommend(rows))
    path = args.root / "review.json"
    if path.exists():
        require(workshop.load(path) == summary, "existing review differs")
    else:
        save(path, summary)
    print(recommend(rows))
