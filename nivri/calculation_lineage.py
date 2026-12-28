"""Rebuild lineage for zero-call replacements without making earlier deliveries current."""

from . import calculation_record, selection_direct, selection_flow, source_revisions, table_direct
from .store import digest, integer, require

GONE = "本机复算的前一版、来源或回执无法核实。"


def reference(run):
    if run.get("delivery") == "selection" and run.get("flow") == selection_direct.VERSION:
        return run.get("option_source")
    if run.get("delivery") == "calculation" and run.get("flow") == table_direct.VERSION:
        return run.get("citation")
    return None


def original(s, run):
    require(reference(run), GONE)
    return source_revisions.original(s, dict(run, citation=reference(run)))


def link(s, earlier, note):
    """Bind every intervening correction, including drafts that never became deliveries."""
    end = s.last("mission_end", str(earlier["id"]))
    require(end and end["status"] == "delivered", GONE)
    first = original(s, earlier)
    path = []
    while note["id"] > first["id"]:
        parent = integer(note.get("replaces"), 1)
        require(
            parent < note["id"]
            and end["id"] < note["id"]
            and note["project_id"] == earlier["project_id"]
            and all(note[k] == first[k] for k in ("key", "version", "role", "note_type"))
            and note.get("source")
            and note.get("why"),
            GONE,
        )
        path.append(note)
        note = s.by_id("note", parent)
        require(note, GONE)
    require(path and note == first, GONE)
    return dict(id=earlier["id"], receipt=end["artifact"]["proof"], corrections=digest(path))


def verify(s, run):
    # Strictly decreasing ids. Rebuild each parent once, without recursive calls to verify().
    while "prior_calculation" in run:
        change = run["prior_calculation"]
        earlier = s.by_id("mission", integer(change["id"], 1))
        require(
            earlier
            and earlier["id"] < run["id"]
            and all(earlier[k] == run[k] for k in ("goal", "flow", "delivery", "key", "project_id"))
            and link(s, earlier, original(s, run)) == change,
            GONE,
        )
        end = s.last("mission_end", str(earlier["id"]))
        if earlier["flow"] == table_direct.VERSION:
            ledger, _ = table_direct.derive(earlier)
        else:
            body, seal = selection_direct.derive(earlier, selection_flow.report)
            ledger = selection_direct.receipt(earlier, body, seal)
        calculation_record.verify_entry(s, earlier, end, ledger, GONE)
        run = earlier
