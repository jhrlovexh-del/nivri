"""Use explicit project evidence for table delivery; keep current and historical truth separate."""

from . import evidence, table_plan, table_replay
from .mission_flow import Halt
from .store import digest, fields, integer, require

READ = ("mission_sources", "mission_source_preview", "mission_source_archive")
DEFER = "mission_defer_source"
WRITE = ("mission_correct", "mission_recheck")
ERRORS = (ValueError, KeyError, TypeError, ArithmeticError, Halt, IndexError)
GONE = "原始证据已变更或不属于本项目。"


def signature(s, note):
    mark = s.last("source_label", str(note["id"]))
    label = note.get("source") or (mark["label"] if mark else f"项目证据 #{note['id']}")
    return dict(id=note["id"], label=label, hash=digest([note, label]), role=note["role"])


def attributed(s, rows):
    """A member can keep evidence supplied by the owner without having authored it."""
    for receipt in s.get("source_label"):
        if receipt.get("entered_by") != "owner" or not receipt["key"].isdecimal():
            continue
        row = rows.get(int(receipt["key"]))
        if row and row["note_type"] == "evidence" and row["id"] < receipt["id"]:
            row["owner_source"] = receipt["label"]
    # Only a correction made through the local evidence workflow creates this edge.
    changes = s.conn.execute(
        "select ref,coalesce(json_extract(payload,'$.citation.id'),json_extract(payload,'$.option_source.id')) "
        "from entries where kind='mission' and (json_extract(payload,'$.previous_run') is not null "
        "or json_extract(payload,'$.prior_calculation.id') is not null)"
    )
    for key, number in changes:
        row = rows.get(number)
        if row and row["key"] == key and row.get("replaces") and row.get("source"):
            row["owner_source"] = row["source"]
    return rows


def original(s, run):
    ref = run["citation"]
    note = s.by_id("note", ref["id"])
    require(
        note
        and note["note_type"] == "evidence"
        and note["key"] == run["key"]
        and note["project_id"] == run["project_id"]
        and note["id"] < run["id"]
        and note["message"] == run["table"]
        and signature(s, note) == ref,
        GONE,
    )
    return note


def match(s, run):
    """Follow both approval and evidence links, even when a revision skipped a draft."""
    from . import table_flow

    note = first = original(s, run)
    while "previous_run" in run:
        prior = s.by_id("mission", integer(run["previous_run"], 1))
        require(
            prior
            and prior["id"] < note["id"]
            and prior["key"] == run["key"]
            and prior["goal"] == run["goal"]
            and prior["project_id"] == run["project_id"]
            and prior.get("delivery") == "table"
            and prior.get("citation"),
            GONE,
        )
        end = s.last("mission_end", str(prior["id"]))
        require(
            end
            and end["status"] == "delivered"
            and end["id"] < note["id"]
            and run.get("previous_stamp") == end["artifact"]["stamp"],
            GONE,
        )
        previous = original(s, prior)
        while note["id"] > previous["id"]:
            parent = s.by_id("note", integer(note.get("replaces"), 1))
            require(
                parent
                and parent["id"] < note["id"]
                and parent["key"] == run["key"]
                and parent["project_id"] == run["project_id"]
                and parent["note_type"] == "evidence",
                GONE,
            )
            note = parent
        require(note == previous, GONE)
        table_flow.replay(prior, list(s.get("mission_event", str(prior["id"]))), end)
        run = prior
    require("previous_stamp" not in run, GONE)
    return first


def live(s, run):
    if not run.get("citation"):
        return True
    try:
        note = match(s, run)
        row = evidence.notes(s, run["key"])[note["id"]]
        return not ("withdrawn" in row or "superseded_by" in row)
    except ERRORS:
        return False


def candidates(s, p):
    results = []
    for row in reversed(evidence.notes(s, p["key"]).values()):
        if (
            row["note_type"] != "evidence"
            or row["project_id"] != p["id"]
            or "withdrawn" in row
            or "superseded_by" in row
        ):
            continue
        try:
            label, labels, columns = table_replay.sheet(row["message"])
        except ValueError:
            continue
        ref = signature(s, s.by_id("note", row["id"]))
        results.append(
            dict(ref, table=row["message"], columns=list(columns), rows=len(labels), key=label)
        )
    return results


def attach(s, p, choice, text):
    from .service import execute

    require(type(choice) is dict, "请选本项目证据。")
    if set(choice) == {"label"}:
        fields(choice, "label")
        require(
            len(text) <= 1000 and len(choice["label"]) <= 120,
            "关联证据须在 1000 字符内，出处至多 120 字符。",
        )
        receipt = execute(
            s,
            dict(
                op="note",
                key=p["key"],
                expected=p["id"],
                role=p["owner"],
                kind="evidence",
                message=text,
            ),
        )
        s.put("source_label", str(receipt["id"]), label=choice["label"].strip(), entered_by="owner")
        return signature(s, s.by_id("note", receipt["id"]))
    require(set(choice) == {"id", "hash"}, "只可选已有证据或登记新出处。")
    note_id = integer(choice["id"], 1)
    for row in candidates(s, p):
        if note_id == row["id"] and choice["hash"] == row["hash"] and text == row["table"]:
            return {k: row[k] for k in ("id", "label", "hash", "role")}
    raise ValueError(GONE)


def linked(s, key, note):
    """Limit the scan to references in this project, never match on similar data."""
    rows = s.conn.execute(
        "select id from entries where kind='mission' and ref=? and (json_extract(payload,'$.citation.id')=? "
        "or json_extract(payload,'$.option_source.id')=? "
        "or (json_extract(payload,'$.delivery')='brief' and exists "
        "(select 1 from json_each(entries.payload,'$.material.sources') src "
        "where json_extract(src.value,'$.id')=?))) order by id",
        (key, note, note, note),
    )
    return [s.by_id("mission", n) for (n,) in rows]


def approved(s, run):
    from . import table_flow

    end = s.last("mission_end", str(run["id"]))
    require(
        run.get("delivery") == "table" and run.get("citation") and end and end["status"] == "delivered",
        "只有已复核并关联来源的表格成果可重查。",
    )
    return table_flow.verified(s, run, end)


def related(s, key, note):
    answer = []
    for r in linked(s, key, note):
        if (end := s.last("mission_end", str(r["id"]))) and end["status"] == "delivered":
            answer.append(r["id"])
    return answer


def columns_used(node):
    if node[0] == "col":
        return {node[1]}
    return set().union(*(columns_used(child) for child in node[1:]))


def cells(before, after):
    def by_name(source):
        return {
            (label, col): str(values[i])
            for i, label in enumerate(source.labels)
            for col, values in source.columns.items()
        }

    left, right = by_name(before), by_name(after)
    return [
        dict(row=k[0], column=k[1], before=left.get(k), after=right.get(k))
        for k in dict.fromkeys((*left, *right))
        if left.get(k) != right.get(k)
    ]


def compare(run, updated):
    """Independent, provisional calculation. Match formulas and all tied labels, not rounded strings."""
    before = table_plan.prepare(run["goal"], run["table"])
    after = table_plan.prepare(run["goal"], updated)
    require(
        before.questions == after.questions and before.label == after.label,
        "公式或标识列的含义已变，不能自动把新表套入旧结论。",
    )
    result = []
    for q, (node, op) in before.questions.items():
        a = table_plan.verify(before, q, op, "逐项")
        b = table_plan.verify(after, q, op, "逐项")
        changed = a["value"]["exact"] != b["value"]["exact"] or set(a["value"]["labels"]) != set(
            b["value"]["labels"]
        )
        result.append(
            dict(
                formula=table_plan.describe(node, op),
                before=table_plan.show(a),
                after=table_plan.show(b),
                changed=changed,
                inputs_changed=before.labels != after.labels
                or any(before.columns[k] != after.columns[k] for k in columns_used(node)),
            )
        )
    return result, cells(before, after)


def replacement(s, run):
    """The latest approved successor owns any further recheck. Never reopen its ancestors."""
    latest = run["id"]
    children = s.conn.execute(
        "select id,json_extract(payload,'$.previous_run') from entries where kind='mission' and ref=? "
        "and id>? and json_extract(payload,'$.previous_run') is not null order by id",
        (run["key"], latest),
    )
    for child, parent in children:
        if parent != latest:
            continue
        try:
            approved(s, s.by_id("mission", child))
        except ERRORS:
            continue
        latest = child
    return latest if latest != run["id"] else None


def resolution(s, run, rows=None):
    original = match(s, run)
    rows = evidence.notes(s, run["key"]) if rows is None else rows
    current = rows[original["id"]]
    last = rows[current.get("latest", current["id"])]
    result = dict(
        run["citation"],
        state="current",
        target=last["id"],
        previous_run=run.get("previous_run"),
        replacement=replacement(s, run) if "superseded_by" in current else None,
        changes=[],
        cells=[],
    )
    if "withdrawn" in last:
        return dict(result, state="withdrawn", reason=last["withdrawal_reason"])
    if last["id"] == original["id"]:
        return dict(result, table=original["message"])
    result.update(state="superseded", reason=last["why"], locator=last["source"])
    try:
        require(last["project_id"] == run["project_id"], GONE)
        result["changes"], result["cells"] = compare(run, last["message"])
    except ValueError as error:
        result.update(state="incompatible", problem=str(error))
    return result


def alerts(s, p, runs):
    linked_runs = [
        r
        for r in runs
        if r["project_id"] == p["id"] and r.get("citation") and r.get("delivery") == "table"
    ]
    if not linked_runs:
        return []
    rows = evidence.notes(s, p["key"])
    open_items = []
    for r in reversed(linked_runs):
        old = rows.get(r["citation"]["id"])
        if not old or not ("withdrawn" in old or "superseded_by" in old):
            continue
        end = s.last("mission_end", str(r["id"]))
        if not end or end["status"] != "delivered":
            continue
        try:
            approved(s, r)
            info = resolution(s, r, rows)
        except ERRORS:
            continue
        if info["replacement"]:
            continue
        held = s.last("source_defer", str(r["id"]))
        open_items.append(
            dict(
                run=r["id"],
                title=r["goal"][:50],
                state=info["state"],
                target=info["target"],
                changed=sum(ch["changed"] for ch in info["changes"]),
                deferred=bool(
                    held and held["target"] == info["target"] and held["state"] == info["state"]
                ),
            )
        )
    return open_items


def select(s, p, cmd):
    run = s.by_id("mission", integer(cmd.get("run"), 1))
    require(run and run["key"] == p["key"] and run["project_id"] == p["id"], GONE)
    return run, approved(s, run)


def preview(s, run, cmd):
    require(live(s, run), GONE)
    fields(cmd, "table locator reason")
    new = cmd["table"].strip()
    require(
        new != run["table"] and len(cmd["locator"]) <= 120 and len(cmd["reason"]) <= 240,
        "请给出更正后的数据、简短的出处和原因。",
    )
    changes, raw = compare(run, new)
    affected = related(s, run["key"], run["citation"]["id"])
    proof = digest(
        [
            run["id"],
            run["project_id"],
            run["citation"],
            new,
            cmd["locator"],
            cmd["reason"],
            affected,
            changes,
            raw,
            run["goal"],
        ]
    )
    return dict(changes=changes, cells=raw, affected=affected, proof=proof)


def defer(s, p, cmd, base):
    from . import calculation_changes, calculation_lineage

    require(set(cmd) == base | {"run", "state", "target"}, "请指定这一次变更。")
    item = s.by_id("mission", integer(cmd["run"], 1))
    if item and calculation_lineage.reference(item):
        run, _ = calculation_changes.select(s, p, cmd)
        info = calculation_changes.resolution(s, run)
    else:
        run, _ = select(s, p, cmd)
        info = resolution(s, run)
    require(
        not info["replacement"]
        and info["state"] != "current"
        and info["state"] == cmd["state"]
        and info["target"] == integer(cmd["target"], 1),
        "更正已处理或已有后续变更。",
    )
    key = str(run["id"])
    last = s.last("source_defer", key)
    if not last or last["target"] != info["target"] or last["state"] != info["state"]:
        s.put("source_defer", key, state=info["state"], target=info["target"])
    return dict(deferred=True)


def read(s, p, cmd, base):
    op = cmd["op"]
    if op == "mission_sources":
        require(set(cmd) == base, "只读来源无需其他字段。")
        return dict(sources=candidates(s, p))
    run, artifact = select(s, p, cmd)
    if op == "mission_source_archive":
        require(set(cmd) == base | {"run"}, "请指定历史交付。")
        return dict(archive=artifact["archive"], historical=True)
    require(set(cmd) == base | {"run", "table", "locator", "reason"}, "请核对更正内容。")
    return preview(s, run, cmd)


def relaunch(s, p, cmd, base):
    from .service import execute

    run, artifact = select(s, p, cmd)
    expected = base | {"run", "stamp", "limit"}
    if cmd["op"] == "mission_correct":
        require(set(cmd) == expected | {"table", "locator", "reason", "proof"}, "请核对变更与范围。")
        change = preview(s, run, cmd)
        require(change["proof"] == cmd["proof"], "依据或受影响目标已更新，请重新预览。")
        source = run["citation"]
        receipt = execute(
            s,
            dict(
                op="revise_evidence",
                role=source["role"],
                key=p["key"],
                expected=p["id"],
                replaces=source["id"],
                message=cmd["table"].strip(),
                source=cmd["locator"],
                why=cmd["reason"],
            ),
        )
        note = receipt["id"]
    else:
        require(set(cmd) == expected | {"target"}, "请指定当前更正。")
        info = resolution(s, run)
        note = integer(cmd["target"], 1)
        require(
            info["state"] == "superseded" and not info["replacement"] and note == info["target"],
            "原证据已撤回、已重审或再次变更。",
        )
    row = s.by_id("note", note)
    ref = signature(s, row)
    return (
        dict(
            op="mission_start",
            key=p["key"],
            expected=p["id"],
            goal=run["goal"],
            limit=cmd["limit"],
            stamp=cmd["stamp"],
            delivery="table",
            share=False,
            table=row["message"],
            citation=dict(id=ref["id"], hash=ref["hash"]),
        ),
        dict(previous_run=run["id"], previous_stamp=artifact["stamp"]),
    )
