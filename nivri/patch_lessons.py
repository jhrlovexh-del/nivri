"""Offer only previously checked patch reasoning."""

import json

from . import workshop as w
from .store import clean


def transfer(source, seal, index, receipt, projects, *, history=None):
    """Import one explicitly pinned result, without importing tests or raw replies."""
    from . import delivery, lineage, portfolio

    if not history or not history.get("archives"):
        raise ValueError("missing historical provenance")
    for project in projects:
        lineage.check(history, project)
        if any(
            lineage.aliases(project) & lineage.aliases(old)
            for old in w.load(source / "protocol.json")["projects"]
        ):
            raise ValueError("requires a disjoint verified source")
    summary = delivery.inspect(source, seal)
    selected = next((x for x in summary["studies"] if x["index"] == index), None)
    if (
        summary["mode"] != "regression-v1"
        or not selected
        or selected["state"] != "verified"
        or selected["receipt"] != receipt
        or set(projects).intersection(w.load(source / "protocol.json")["projects"])
    ):
        raise ValueError("requires a disjoint verified source")
    folder = source / str(index)
    capture = w.load(source / "materials.json")["captures"][index]
    portfolio.inspect(folder, capture, selected["package"], patch=summary["mode"])
    indices = [x["index"] for x in summary["studies"]]
    lesson = choose(source, indices, "regression")
    if not lesson or lesson["origin"] != receipt:
        raise ValueError("lesson superseded or paused")
    return dict(lesson, source_seal=seal)


def choose(root, previous, mode, seed=None):
    paused = set()
    available = [seed] if seed else []
    for index in previous:
        folder = root / str(index)
        receipt = w.load(folder / "outcome.json")
        if "study.json" not in receipt["artifact"]:
            continue
        report = w.load(folder / "study.json")
        decision = report.get("lesson", {})
        if receipt["state"] != "verified":
            if decision.get("choice") in ("adapt", "reuse"):
                paused.add(decision["origin"])
            continue
        if report["mode"] != mode or (folder / "PAUSE").exists():
            continue
        judgment = w.load(folder / "judgment.json")
        tool = w.load(folder / "verified.json")
        if judgment.get("passed") is not True or tool != report["tool"]:
            raise ValueError("unverified patch lesson")
        proposal = json.loads(report["attempts"][tool["selected"]]["answer"])
        lesson = dict(
            origin=w.digest(receipt),
            mode=mode,
            scope=report["observations"][-1]["change"]["api"],
            reason=proposal["reason"][:450],
            risk=proposal["alternative"][:300],
            rollback=report["packages"][int(mode in ("simplify", "regression"))],
        )
        if mode == "regression":
            draft = report["attempts"][tool["selected"]]
            lesson["evidence"] = dict(
                predicted=len(proposal.get("model_probes", {}).get("probes", [])),
                corrected=len(draft.get("characterization", {}).get("changed", [])),
                detected=sum(m["killed"] for m in judgment["mutations"]),
                missed=sum(not m["killed"] for m in judgment["mutations"]),
            )
        clean(lesson)
        available.append(lesson)
    return next((x for x in reversed(available) if x["origin"] not in paused), None)


def prepare(root, folder, previous, mode, recover):
    seed = w.load(root / "protocol.json").get("precedent")
    lesson = choose(root, previous, mode, None if (root / "PAUSE").exists() else seed)
    path = folder / "lesson.json"
    if recover:
        if (w.load(path) if path.exists() else None) != lesson:
            raise ValueError("lesson changed during recovery")
    elif lesson:
        with path.open("xb") as out:
            out.write(w.pack(lesson).encode())
    return path if lesson else None
