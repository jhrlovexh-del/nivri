"""Goal-to-tool routing. The unaided path never opens an endpoint or a review seat."""

import time

from . import calculation_record, evidence, source_revisions
from . import group_data as data
from . import group_lab as lab
from .store import digest, integer, require

KIND = "group_tool"
CHANGED = "项目或分组样例已撤回、替换或变化，停止使用旧程序。"
REPEAT = "该组已经作为开发样例或开启过的检验使用。请补充两组不同的新样例作留出。"
REASONS = {"group_" + k: v for k, v in lab.ISSUES.items()} | {
    "group_changed": CHANGED,
    "group_invalid": data.BAD,
}


def resolve(s, p, goal, csv, ref):
    key, target = data.instruction(goal)
    if csv:
        require(ref is None, data.STALE)
        return (data.read(csv, key, target), csv, None), None
    found = []
    invalid = []
    for item in reversed(evidence.notes(s, p["key"]).values()):
        if (
            item["project_id"] != p["id"]
            or item["note_type"] != "evidence"
            or "withdrawn" in item
            or "superseded_by" in item
        ):
            continue
        original = s.by_id("note", item["id"])
        if original["version"] != p["version"]:
            continue
        text = original["message"]
        first = text.strip().removeprefix("\ufeff").split("\n", 1)[0].split(",")
        if (
            len(first) < 2
            or first[0].strip() != key
            or first[-1].strip().replace("（", "(").replace("）", ")") != target
        ):
            continue
        source = source_revisions.signature(s, original)
        if ref and source["hash"] != ref:
            continue
        try:
            sheet = data.read(text, key, target)
        except ValueError as exc:
            invalid.append((source, str(exc)))
        else:
            found.append((sheet, text, source))
    if len(found) + len(invalid) > 1:
        choices = [x[2] for x in found] + [r[0] for r in invalid]
        return None, dict(
            ready=False, message="当前项目有多份同名列样例，请先指定一份。", choices=choices
        )
    if invalid:
        raise ValueError(invalid[0][1])
    require(found, data.STALE if ref else data.MISSING)
    return found[0], None


def fresh(s, p, sheet):
    reserved = {r.fingerprint() for r in sheet.reserved}
    last = None
    for run in s.get("mission", p["key"]):
        if run.get("delivery") != KIND:
            continue
        last = run["id"]
        previous = data.read(run["table"], *data.instruction(run["goal"]))
        end = s.last("mission_end", str(last))
        opened = previous.development
        if not end or end.get("reason") not in (
            "group_ambiguous",
            "group_constant",
            "group_unexplained",
        ):
            opened += previous.reserved
        require(not any(c.fingerprint() in reserved for c in opened), REPEAT)
    return last


def route(s, p, goal, csv, ref, stamp, *, chosen=None, cap=0):
    source, message = resolve(s, p, goal, csv, ref)
    if message:
        return message, None
    sheet, table, citation = source
    epoch = fresh(s, p, sheet)
    request = dict(
        op="mission_start",
        delivery=KIND,
        key=p["key"],
        expected=p["id"],
        stamp=stamp,
        limit=0,
        goal=goal,
        table=table,
        citation=citation,
        previous_tool=epoch,
    )
    public = dict(
        ready=True,
        kind=KIND,
        title=data.TITLE,
        limit=0,
        source=citation,
        origin=citation["label"] if citation else "本次提供的样例",
        message=f"按{sheet.header[0]}分组。用 {len(sheet.development)} 组开发，封存最后 2 个有答案组独立核算。待算 {len(sheet.pending)} 组。仍有歧义会先请你补一组。通过后可下载 Python 源码。",
    )
    return public, request


def derived(run):
    require(
        run["flow"] == data.VERSION
        and run["delivery"] == KIND
        and run["subscription"] is False
        and integer(run["limit"], 0, 0) == 0
        and run["lead"] is None
        and run["reviewer"] is None
        and run["local_seats"] == run["roster"] == [],
        data.BAD,
    )
    sheet = data.read(run["table"], *data.instruction(run["goal"]))
    study, program = lab.train(sheet)
    body = None
    if program:
        study = lab.judge(sheet, study, program)
        if study["state"] == "passed":
            body = lab.bundle(study, program, run["id"])
    issue = None if body else "group_" + study["state"]
    trace = dict(
        action="group_calculation",
        parents=[],
        source=digest(run),
        study=digest(study),
        program=program.proof if program else None,
        seal=digest([run, study, body["hashes"] if body else None]),
    )
    return trace, body, study, issue


def verify_result(s, run, end):
    if run.get("citation"):
        source_revisions.original(s, run)
    trace, body, study, issue = derived(run)
    if not issue:
        meta = calculation_record.verify_entry(s, run, end, trace, data.BAD)
        return dict(meta, **body), study
    key = str(run["id"])
    events = list(s.get("mission_event", key))
    require(
        len(events) == 1
        and end["key"] == key
        and end["status"] == "blocked"
        and end["reason"] == issue
        and end["artifact"] is None,
        data.BAD,
    )
    event = events[0]
    require(
        run["id"] < event["id"] < end["id"]
        and run["at"] == event["at"] == end["at"]
        and event["key"] == key,
        data.BAD,
    )
    raw = {k: v for k, v in event.items() if k not in ("key", "at", "id")}
    require(digest(raw) == digest(trace), data.BAD)
    return None, study


def verified(s, run, end):
    artifact, _ = verify_result(s, run, end)
    require(artifact, data.BAD)
    return artifact


def start(s, p, cmd):
    t = time.perf_counter()
    integer(cmd["limit"], 0, 0)
    entry = s.put(
        "mission",
        p["key"],
        project_id=p["id"],
        goal=cmd["goal"],
        table=cmd["table"],
        citation=cmd["citation"],
        previous_tool=cmd["previous_tool"],
        limit=0,
        lead=None,
        reviewer=None,
        local_seats=[],
        roster=[],
        stamp=cmd["stamp"],
        subscription=False,
        delivery=KIND,
        flow=data.VERSION,
    )
    run = s.by_id("mission", entry["id"])
    require(source_revisions.live(s, run), CHANGED)
    trace, _, _, issue = derived(run)
    if issue:
        key = str(run["id"])
        s.put("mission_event", key, **trace)
        s.put(
            "mission_end",
            key,
            status="blocked",
            reason=issue,
            seconds=round(time.perf_counter() - t, 6),
            artifact=None,
        )
        end = s.last("mission_end", key)
    else:
        end = calculation_record.append(s, run, trace, t)
    verify_result(s, run, end)
    return dict(run=run["id"])
