"""Goal-to-tool routing. The unaided path never opens an endpoint or a review seat."""

import time

from . import calculation_record, evidence, group_named, group_runtime, source_revisions
from . import group_data as data
from . import group_lab as lab
from .store import digest, integer, require

KIND = "group_tool"
CHANGED = "项目或分组样例已撤回、替换或变化，停止使用旧程序。"
REPEAT = "该组已经作为开发样例或开启过的检验使用。请补充两组不同的新样例作留出。"
REASONS = {"group_" + k: v for k, v in lab.ISSUES.items()} | {
    "group_changed": CHANGED,
    "group_invalid": data.BAD,
    "group_runtime": group_runtime.OLD,
}


def resolve(s, p, goal, csv, ref):
    key, target = data.instruction(goal)
    return materials(s, p, key, target, csv, ref)


def materials(s, p, key, target, csv, ref, *, headers=None):
    reuse = headers is not None
    discovering = key is target is None and not reuse
    if csv:
        require(ref is None, data.STALE)
        return (data.read(csv, key, target, inputs_only=reuse), csv, None), None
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
        if not reuse and not discovering:
            # A quoted CSV heading must resolve to the same source as project inspection.
            # Keep malformed rows visible to the existing ambiguity and error checks.
            try:
                first = data.header(text)
            except ValueError:
                pass
        if reuse:
            if tuple(v.strip() for v in first) not in headers:
                continue
        elif discovering:
            if len(first) < 3 or "\n" not in text.strip():
                continue
        elif (
            len(first) < 2
            or first[0].strip() != key
            or first[-1].strip().replace("（", "(").replace("）", ")") != target
        ):
            continue
        source = source_revisions.signature(s, original)
        if ref and source["hash"] != ref:
            continue
        try:
            sheet = data.read(text, key, target, inputs_only=reuse)
        except ValueError as exc:
            invalid.append((source, str(exc)))
        else:
            found.append((sheet, text, source))
    if len(found) + len(invalid) > 1:
        choices = [x[2] for x in found] + [r[0] for r in invalid]
        ambiguity = (
            "当前项目有多份输入符合工具，请先指定一份。"
            if reuse
            else "当前项目有多份同名列样例，请先指定一份。"
        )
        if discovering:
            ambiguity = "本项目有多张表，请指定要从哪一张归纳计算规律。"
        return None, dict(ready=False, message=ambiguity, choices=choices)
    if invalid:
        raise ValueError(invalid[0][1])
    need = (
        "请在目标下一行贴新数据，表头为 " + " 或 ".join(",".join(h) for h in sorted(headers))
        if reuse
        else data.MISSING
    )
    require(found, data.STALE if ref else need)
    return found[0], None


def fresh(s, p, sheet, *, before=None, include_development=False):
    reserved = {r.fingerprint() for r in sheet.reserved}
    if include_development:
        reserved.update(r.fingerprint() for r in sheet.development)
    last = None
    for run in s.get("mission", p["key"]):
        if run.get("delivery") != KIND or (before and run["id"] >= before):
            continue
        last = run["id"]
        if run.get("flow") == data.REUSE:
            from . import group_reuse

            known = group_reuse.read(run).pending
            require(not any(c.fingerprint() in reserved for c in known), REPEAT)
            continue
        previous = data.read(run["table"], *data.instruction(run["goal"], run["table"]))
        end = s.last("mission_end", str(last))
        opened = previous.development
        if not end or end.get("reason") not in (
            "group_ambiguous",
            "group_constant",
            "group_unexplained",
        ):
            opened += previous.reserved
        if before is None and end and end["status"] == "delivered":
            # New proposals may not label an answer we already supplied as a blind test.
            # Historical replay keeps the independence rule of the original edition.
            opened += previous.pending
            if include_development and len(previous.fields) == len(sheet.fields):
                from . import group_reuse

                # example.csv and expected.csv already reveal the built-in and
                # member-designed self checks, even for a subsequently retired tool.
                program, _ = group_reuse.rebuild(s, run, end)
                require(
                    not any(data.input_fingerprint(rows) in reserved for rows, _ in program.checks),
                    REPEAT,
                )
        require(not any(c.fingerprint() in reserved for c in opened), REPEAT)
    return last


def route(s, p, goal, csv, ref, stamp, *, chosen=None, cap=0):
    source, message = resolve(s, p, goal, csv, ref)
    if message:
        return message, None
    sheet, table, citation = source
    declared = group_named.check(sheet)
    epoch = fresh(s, p, sheet)
    if data.borrowing(goal):
        from . import group_transfer

        return group_transfer.route(s, p, goal, sheet, table, citation, stamp, epoch)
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
        compiler=group_runtime.CURRENT,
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
    if data.discovering(goal):
        from . import group_discovery

        return group_discovery.preview(sheet, chosen, cap, public, request)
    if data.teamed(goal):
        require(
            chosen
            and not any(m.get("provider") for m in chosen[:2])
            and chosen[0]["port"] != chosen[1]["port"]
            and chosen[0]["model"].casefold() != chosen[1]["model"].casefold(),
            "团队研发需要两名不同的本机成员和模型。仅用程序搜索可去掉「本机团队」。",
        )
        if declared:
            require(cap >= data.TRIAL_BUDGET, "设计反例最多需要四次本机调用。")
            request.update(limit=data.TRIAL_BUDGET)
            public.update(
                title="按目标生成程序，团队设计反例",
                limit=data.TRIAL_BUDGET,
                message=public["message"]
                + f" 已明确{sheet.header[-1]}，由程序实现。两位成员各选一种可能的错误和测试数据形态。重复时返工一次，通过复核后将两组自检编入源码。",
            )
            return public, request
        require(cap >= data.BUDGET, "团队研发最多需要 5 次本机调用，本次上限不足。")
        limit = data.WITH_TOOL if cap >= data.WITH_TOOL else data.BUDGET
        request.update(limit=limit)
        public.update(
            title="本机团队研发分组工具",
            limit=limit,
            message=public["message"]
            + " 两名成员各自提案，再核对反例、按需返工。"
            + (
                "两份首答都被反例推翻时，两名成员分别看计算结果再选。复核人指定独立计算器试算，再核对末稿。"
                if limit == data.WITH_TOOL
                else "按五次上限，复核人独立试算，不使用辅助计算器。"
            )
            + "答错或暂缓就不交付。",
        )
    return public, request


def derived(run, *, store=None):
    with group_runtime.edition(run):
        if run.get("flow") == data.LOAN:
            from . import group_transfer

            return group_transfer.derived(store, run)
        if run.get("flow") == data.LIBRARY:
            from . import library_transfer

            return library_transfer.derived(store, run)
        return _derived(run)


def _derived(run):
    from . import group_challenge

    require(
        run["flow"] == data.VERSION
        and not data.teamed(run["goal"])
        and not data.borrowing(run["goal"])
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
        study = group_challenge.judge(run, sheet, study, program)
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
    from . import group_challenge

    group_challenge.historical(s, run)
    if run.get("citation"):
        source_revisions.original(s, run)
    if run.get("flow") == data.REUSE:
        from . import group_reuse

        return group_reuse.verify_result(s, run, end)
    if run.get("flow") in data.TEAM_VERSIONS:
        from . import group_team

        return group_team.verify_result(s, run, end)
    trace, body, study, issue = derived(run, store=s)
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
    if "reuse" in cmd:
        from . import group_reuse

        return group_reuse.start(s, p, cmd)
    run, _ = record(s, p, cmd, flow=data.LOAN if "transfer" in cmd else data.VERSION)
    return dict(run=run["id"])


def record(s, p, cmd, *, flow):
    """Commit a local check and return its verified observations to the caller."""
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
        flow=flow,
        **({"transfer": cmd["transfer"]} if "transfer" in cmd else {}),
        **({"challenge": cmd["challenge"]} if "challenge" in cmd else {}),
        compiler=group_runtime.CURRENT,
    )
    run = s.by_id("mission", entry["id"])
    require(source_revisions.live(s, run), CHANGED)
    trace, _, _, issue = derived(run, store=s)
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
    _, study = verify_result(s, run, end)
    return run, study
