"""Re-open an existing council only after its original panel has been revealed."""

from .store import fields, integer, require
from .workflow import discussion

BAD = "请核对议题编号、独立首答和本人揭示记录。"


def revealed(s, request):
    require(set(request) == {"op", "key", "expected"}, BAD)
    fields(request, "key")
    key = request["key"]
    meeting = s.last("council", key)
    opening = s.last("reveal", key)
    require(meeting and meeting["id"] == integer(request["expected"], 1) and opening, BAD)
    panel = {integer(role, 1) for role in meeting["panel"]}
    answers = list(s.get("opinion", key))
    require(
        len(panel) == len(meeting["panel"]) == len(answers) == opening["count"]
        and {integer(r["role"], 1) for r in answers} == panel
        and all(meeting["id"] < r["id"] < opening["id"] for r in answers),
        BAD,
    )
    # The existing reader checks every salted commitment. No alternative
    # interpretation of the original receipts is accepted here.
    view = discussion(s, None, key, "meeting", {})
    decision = view["decision"]
    if decision:
        require(opening["id"] < decision["id"], BAD)
    for row in view["challenges"]:
        reviewer, target = integer(row["role"], 1), integer(row["target"], 1)
        require(
            reviewer in panel
            and target in panel
            and reviewer != target
            and opening["id"] < row["id"]
            and (not decision or row["id"] < decision["id"]),
            BAD,
        )
    return view, opening["id"]
