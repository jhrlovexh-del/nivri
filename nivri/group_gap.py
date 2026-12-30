"""Read-only comparison of one verified project tool with later, labelled evidence."""

from . import evidence, group_checker, group_flow, group_reuse, group_rules, source_revisions
from . import group_data as data
from .store import require


def _match(s, project, notes):
    # Select on provenance and column identity only, never on errors, fit or labels.
    tables = {}
    for note in notes.values():
        if note["project_id"] != project["id"] or not evidence.available(note, project["version"]):
            continue
        try:
            header = data.header(note["message"])
        except ValueError:
            continue
        tables.setdefault(header, []).append(note)
    if not tables:
        return None
    tools = {}
    for run in s.get("mission", project["key"]):
        if not group_reuse.origin(run) or not group_reuse.in_scope(s, project, run):
            continue
        header = data.header(run["table"])
        if header not in tables or not group_reuse.enabled(s, run):
            continue
        end = s.last("mission_end", str(run["id"]))
        if end and end["status"] == "delivered":
            tools.setdefault(header, []).append((run, end))
    matched = []
    for header, origins in tools.items():
        earliest = min(end["id"] for _, end in origins)
        recent = [n for n in tables[header] if n["id"] > earliest]
        if not recent:
            continue
        if len(recent) != 1 or len(origins) != 1:
            return None
        run, end = origins[0]
        if run["flow"] == data.LOAN or run["subscription"]:
            continue
        sheet = data.read(recent[0]["message"], header[0], header[-1])
        matched.append((run, end, recent[0], sheet))
    return matched[0] if len(matched) == 1 else None


def still_unique(s, project, gap):
    """Recheck identity only. The trial itself is now in the history of exposed cases."""
    match = _match(s, project, evidence.notes(s, project["key"]))
    return bool(match and match[0]["id"] == gap["origin"] and match[2]["id"] == gap["source"])


def _compare(s, project, run, end, note, sheet):
    program, origin = group_reuse.recover(s, run, end)
    require(program.header == sheet.header, data.BAD)
    # New evidence must not recycle a previous result or a renamed group.
    group_flow.fresh(s, project, sheet, include_development=True)
    known = {case.fingerprint() for case in (*sheet.development, *sheet.reserved)}
    if any(case.fingerprint() in known for case in sheet.pending):
        return None
    expression = group_checker.parse(program.source, program.header)
    differences = []
    for case in sheet.development:
        original = group_checker.predict(expression, case.rows)
        require(
            original is not None
            and original == group_rules.calculate(program.rule, case.rows, sheet.percent),
            data.BAD,
        )
        if original != case.value:
            differences.append(
                dict(lines=list(case.lines), original=str(original), reference=str(case.value))
            )
    if len(differences) < 2:
        return None
    return dict(
        origin=run["id"],
        source=note["id"],
        receipt=origin["receipt"],
        rule=list(program.rule),
        formula=program.name,
        header=list(sheet.header),
        development=len(sheet.development),
        reserved=len(sheet.reserved),
        differences=differences,
        field_evidence=False,
        calls=0,
    )


def inspect(s, project, notes):
    """No automatic choice across several tools, tables or scopes."""
    if project["mode"] == "core":
        return None
    try:
        match = _match(s, project, notes)
        if match:
            return _compare(s, project, *match)
    except source_revisions.ERRORS:
        # An unverifiable tool or source cannot substantiate an alert.
        return None
    return None


def message(gap):
    first = gap["differences"][0]
    lines = "、".join(map(str, first["lines"]))
    return (
        f"工具 #{gap['origin']} 与新依据 #{gap['source']} 的 {len(gap['differences'])} 组参考值不符。"
        f"第 {lines} 行按{gap['formula']}算得 {first['original']}，参考值为 {first['reference']}。"
        "请核对口径和原始记录。留出组尚未试算，原工具保持不变。"
    )
