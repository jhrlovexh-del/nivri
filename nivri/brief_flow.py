"""A replayable handover made of literal evidence, program checks and attributed priorities."""

import time

from . import brief_material as material
from . import brief_panel as panel
from . import calculation_record, document_trace, lab_flow
from .store import digest, integer, require

BAD = "交接简报的原件、回件或复核无法核对，已停止交付。"


def plan(data, lead, reviewer):
    steps = [dict(job="定位原文并按事项对照", role=None, after=[])]
    if data["collaborative"]:
        steps.extend(
            [
                dict(job="独立选出执行前最应追问的事项", role=lead, after=[1]),
                dict(job="独立检查误判风险", role=reviewer, after=[1]),
                dict(job="核对主笔引用，保留不同意见", role=reviewer, after=[2, 3]),
            ]
        )
    steps.append(dict(job="复查引用和未决项，生成交接简报", role=None, after=[len(steps)]))
    return steps


def summary(run, team, calls):
    data = run["material"]
    rows = data["rows"]
    refs = data["sources"]
    graph = plan(data, run["lead"], run["reviewer"])
    open_items = [row["field"] for row in rows if row["state"] != "同文"]
    lines = [
        "项目交接简报",
        f"证据 #{refs[0]['id']} 与 #{refs[1]['id']}　·　本机模型调用 {calls} 次",
        "按原文对照。同文不证明独立来源，差异不等于事实矛盾。",
    ]
    lines.append(
        "待查事项　" + ("、".join(open_items) if open_items else "未发现字面差异，仍需核实来源。")
    )
    if "origins" in data:
        lines.extend(["", "仅核对静态声明。未安装依赖、运行项目或验证兼容性。"])
        for ref, entry in zip(refs, data["origins"], strict=True):
            if entry:
                lines.extend(
                    [
                        f"证据 #{ref['id']}　Git 提交 {entry['commit']}",
                        "清单文件　" + "、".join(entry["files"]),
                    ]
                )
    if team:
        lines.extend(
            ["", "优先回查" + ("　·　保留不同意见" if team["dispute"] else "　·　双方优先项一致")]
        )
        for name, t in (("主笔", team["author"]), ("独立核对", team["critic"])):
            lines.append(
                f"{name}（席位 {t['role']}，回件 #{t['receipt']}）　{t['field']}　{t['action']}　依据 {t['cite']}"
            )
        review = team["review"]
        lines.append(
            f"复核主笔建议　{review['verdict']}　依据 {review['cite']}　回件 #{review['receipt']}"
        )
    else:
        lines.extend(["", "本机逐行核对，没有收到成员判断。"])
    for item in rows:
        lines.extend(["", f"{item['field']}　·　{material.REASONS[item['state']]}"])
        for ref, q in zip(refs, item["quotes"], strict=True):
            lines.append(
                f"{q['key']}　证据 #{q['note']} 第 {q['line']} 行原文　{q['quote']}"
                if q
                else f"证据 #{ref['id']}　未列出此项"
            )
    lines.extend(["", "仅供核对。请在原项目查看来源与后续修订，未代表本人采纳任何结论。"])
    return dict(
        text="\n".join(lines) + "\n",
        rows=rows,
        open=open_items,
        graph=graph,
        team=team,
        sources=[x["id"] for x in refs],
        **({"origins": data["origins"]} if "origins" in data else {}),
    )


def execute(ctx):
    run = ctx.run
    data = run["material"]
    require(
        run["flow"] == material.VERSION
        and run["delivery"] == "brief"
        and run["subscription"] is False
        and data["collaborative"] is True
        and integer(run["limit"], material.BUDGET, material.BUDGET),
        BAD,
    )
    lead = ctx.seats[run["lead"]]
    reviewer = ctx.seats[run["reviewer"]]
    require(
        lead["role"] != reviewer["role"]
        and lead["port"] != reviewer["port"]
        and lead["model"].casefold() != reviewer["model"].casefold(),
        BAD,
    )
    graph = plan(data, lead["role"], reviewer["role"])
    root = ctx.emit("brief_plan", graph=graph, input_hash=digest(run), parents=[])
    team = panel.run(ctx, data["rows"], root)
    body = summary(run, team, ctx.calls)
    seal = digest([run, body])
    receipt = ctx.emit("brief_delivery", parents=[team["review"]["receipt"]], seal=seal)
    require(not ctx.history, BAD)
    return dict(seal=seal, receipt=receipt, calls=ctx.calls), body


def historical(s, run):
    from . import missions

    material.check(s, run, history=True)
    project, seats = document_trace.archived_seats(s, run)
    chosen = missions.choose(project, seats)
    require(
        chosen
        and chosen[0]["role"] == run["lead"]
        and chosen[1]["role"] == run["reviewer"]
        and lab_flow.roster(chosen[2], chosen[1]) == run["local_seats"],
        BAD,
    )
    events = list(s.get("mission_event", str(run["id"])))
    document_trace.check_links(run, events)
    require(not events or run["id"] < events[0]["id"], BAD)
    return events


def certify(s, run, meta):
    events = historical(s, run)
    expected, _ = execute(lab_flow.Session(run, events))
    require(meta == expected and events[-1]["id"] == expected["receipt"], BAD)
    return dict(expected, trace=digest(events))


def calculation(run):
    require(
        run["flow"] == material.VERSION
        and run["delivery"] == "brief"
        and run["subscription"] is False
        and run["material"]["collaborative"] is False
        and integer(run["limit"], 0, 0) == 0
        and run["lead"] is None
        and run["reviewer"] is None
        and run["local_seats"] == run["roster"] == [],
        BAD,
    )
    body = summary(run, None, 0)
    return dict(
        action="brief_comparison", source=digest(run), seal=digest([run, body]), parents=[]
    ), body


def start(s, p, cmd):
    started = time.perf_counter()
    require(p["mode"] != "core" and integer(cmd["limit"], 0, 0) == 0, BAD)
    item = s.put(
        "mission",
        p["key"],
        project_id=p["id"],
        goal=cmd["goal"],
        material=cmd["material"],
        flow=material.VERSION,
        limit=0,
        subscription=False,
        delivery="brief",
        lead=None,
        reviewer=None,
        local_seats=[],
        roster=[],
        stamp=cmd["stamp"],
    )
    run = s.by_id("mission", item["id"])
    material.check(s, run)
    ledger, _ = calculation(run)
    end = calculation_record.append(s, run, ledger, started)
    verified(s, run, end)
    return dict(run=run["id"])


def verified(s, run, end):
    require(end and end["status"] == "delivered" and not end["reason"] and end["seconds"] >= 0, BAD)
    if run["limit"] == 0:
        material.check(s, run, history=True)
        ledger, body = calculation(run)
        artifact = calculation_record.verify(s, run, end, ledger, BAD)
    else:
        events = historical(s, run)
        meta, body = execute(lab_flow.Session(run, events))
        artifact = dict(meta, trace=digest(events))
        require(
            events[-1]["id"] == meta["receipt"] < end["id"]
            and digest(artifact) == digest(end["artifact"]),
            BAD,
        )
    return dict(artifact, **body)


def visible(events):
    # The UI may show progress, never a raw or half-revealed independent answer.
    return [dict(e, text="", sealed=True) if e["action"] == "response" else e for e in events]
