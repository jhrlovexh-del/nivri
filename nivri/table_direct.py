"""Compute typed metrics from the exact source. No model, no review credit, no method sharing."""

import time

from . import bpsk, calculation_record, source_revisions, table_flow, table_plan
from .store import digest, integer, require

VERSION = "local-metrics/1"
ERROR = "本机指标或原始记录校验失败，已暂停交付。"


def derive(run):
    require(
        run["flow"] == VERSION
        and run["delivery"] == "calculation"
        and run["subscription"] is False
        and integer(run["limit"], 0, 0) == 0
        and run["lead"] is None
        and run["reviewer"] is None
        and run["roster"] == []
        and run["local_seats"] == [],
        ERROR,
    )
    source = table_plan.prepare(run["goal"], run["table"])
    results = {}
    findings = []
    for key, (_, op) in source.questions.items():
        method = "排序" if op == "中位数" else "逐项"
        row = table_plan.verify(source, key, op, method)
        results[key] = row
        findings.append(
            dict(formula=row["formula"], operation=op, result=table_plan.show(row), method=method)
        )
    report = table_plan.report(source, results)
    report += "\n只做本机核算，另按原始单元格独立复算。未调用成员或授予复核记录。\n"
    if prior := run.get("prior_calculation"):
        report += f"\n这份结果按更正后的证据 #{run['citation']['id']} 重算，替代交付 #{prior['id']}。来源关系见 origin.json。\n"
    files = table_flow.package(run, report, results, source)
    hashes = bpsk.inventory(files)
    proof = dict(
        action="table_calculation",
        source=digest(run),
        outcome=digest(results),
        seal=digest([run, hashes, findings]),
        parents=[],
    )
    return proof, dict(
        text=report,
        findings=findings,
        rows=len(source.labels),
        evidence=run["citation"],
        archive=bpsk.package(files),
    )


def verified(s, run, end):
    if run["citation"]:
        source_revisions.original(s, run)
    proof, body = derive(run)
    meta = calculation_record.verify(s, run, end, proof, ERROR)
    return dict(meta, **body)


def start(s, p, cmd, *, prior=None):
    started = time.perf_counter()
    integer(cmd["limit"], 0, 0)
    entry = s.put(
        "mission",
        p["key"],
        project_id=p["id"],
        goal=cmd["goal"],
        table=cmd["table"],
        citation=cmd["citation"],
        limit=0,
        lead=None,
        reviewer=None,
        local_seats=[],
        roster=[],
        stamp=cmd["stamp"],
        subscription=False,
        delivery="calculation",
        flow=VERSION,
        **({"prior_calculation": prior} if prior else {}),
    )
    run = s.by_id("mission", entry["id"])
    require(source_revisions.live(s, run), ERROR)
    proof, _ = derive(run)
    end = calculation_record.append(s, run, proof, started)
    verified(s, run, end)
    return dict(run=run["id"])
