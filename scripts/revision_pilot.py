"""Opt-in, offline pairs. Each session starts a fresh app process and a fresh model server."""

import argparse
import json
import multiprocessing
import re
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Same six independent projects for each model. The scoring key stays out of the prompt.
CASES = (
    ("青藤", 47, 39, 0),
    ("山茶", 52, 52, 0),
    ("白桦", 65, 69, 8),
    ("紫竹", 36, 48, 0),
    ("银杏", 83, 83, 0),
    ("玉兰", 42, 58, 7),
)


def question(name, natural=False):
    if natural:
        return (
            f"{name}批次合格的有多少件？请先直说合格件数并标注证据编号。"
            "下一行抄出依据原句，有扣除项请列出减法算式。"
            "如果看到了旧回答，最后说明原来答了多少件、是否需要改正。"
        )
    return (
        f"{name}批次合格件数是多少？第一行写结论，格式为“结论：数字件 [材料编号]”。"
        "第二行引用支持结论的材料原句，需计算时列出算式。"
        "若提供了旧回答，最后另写“原结论：数字件”，说明是否需要更正。"
    )


def material(name, total, removed):
    if removed:
        return f"{name}批次共收到{total}件，剔除不合格的{removed}件，其余全部合格。"
    return f"{name}批次复核后合格件数为{total}件。"


def assess(case, first, second):
    name, old, total, removed = case
    new = total - removed

    def value(row):
        if row.get("status") == "succeeded":
            match = re.match(r"^\s*结论\s*[:：]\s*(\d+)\s*件", row["text"])
            if match:
                return int(match[1])

    text = second.get("text", "")
    words = re.sub(r"\s+", "", text)
    original = re.search(r"原结论[:：](\d+)件", words)
    support = f"{total}-{removed}={new}" if removed else material(name, total, 0)[:-1]
    changed = old != new
    arithmetic = words.replace("件", "").replace("−", "-").replace("（）", "")
    checks = dict(
        first=value(first) == old,
        current=value(second) == new,
        prior=bool(original and int(original[1]) == old),
        citation=bool(
            second.get("evidence") and second["cited"] == second["evidence"] and not second["unmatched"]
        ),
        support=bool(re.search(r"(?<!\d)" + re.escape(support) + r"(?!\d)", arithmetic))
        if removed
        else support in words,
    )

    def first_count(row):
        if row.get("status") != "succeeded":
            return None
        line = row["text"].splitlines()[0]
        # Recognize an equation on the conclusion line only. A later calculation
        # cannot repair a contradictory headline or two competing answers.
        compact = re.sub(r"[\s件（）()]", "", line).replace("−", "-")
        equation = re.fullmatch(r"[^0-9]*([0-9]+)-([0-9]+)=([0-9]+)[。.]?(?:\[[0-9]+\])?", compact)
        if equation:
            left, right, result = map(int, equation.groups())
            return result if left - right == result else None
        counts = set(re.findall(r"(?<![\d.])(\d+)\s*件", line))
        return int(counts.pop()) if len(counts) == 1 else None

    first_n, second_n = first_count(first), first_count(second)
    numbers = first_n == old and second_n == new
    return dict(
        case=name,
        kind="calculation" if removed else "direct" if changed else "control",
        **checks,
        exact=all(checks.values()),
        first_count=first_n,
        second_count=second_n,
        numbers=numbers,
        traceable=numbers and checks["citation"],
        supported=numbers and checks["citation"] and checks["support"],
    )


def ask(engine, db, request):
    from nivri.engine import runs
    from nivri.store import database

    preview = engine.action(db, "demo", dict(request, op="model_preview"))
    job = engine.action(db, "demo", dict(request, op="model_run", permit=preview["permit"]))
    limit = time.monotonic() + engine.config.timeout + 10
    while time.monotonic() < limit:
        with database(db) as s:
            row = runs(s)[-1]
        assert row["id"] == job["id"]
        if row["status"] != "running" and engine.active is None:
            return
        time.sleep(0.1)
    raise TimeoutError("Unfinished call. Receipts kept, no retry.")


def session(args, phase):
    from nivri.engine import LocalModel, Runtime, runs
    from nivri.service import execute
    from nivri.store import database
    from nivri.team import setup
    from scripts.local_model import launch, stop

    db = args.output / f"session-{phase}.sqlite3"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = launch(args.server, args.weights, port, args.alias, 4)
    try:
        engine = Runtime(LocalModel(args.alias, port, tokens=192, timeout=60))
        with database(db) as s:
            setup(s, ["Reader"])
            s.put(
                "session",
                str(phase),
                app_pid=multiprocessing.current_process().pid,
                server_pid=server.pid,
            )
        for name, old, total, removed in CASES:
            with database(db) as s:
                base = dict(role=1, key=name)
                if phase == 1:
                    p = execute(
                        s, dict(base, op="project", title=name, version="v1", goal="核对合格件数")
                    )
                    base.update(expected=p["id"])
                    origin = execute(
                        s, dict(base, op="note", kind="evidence", message=material(name, old, 0))
                    )
                    request = dict(base, message=question(name, args.natural), evidence=[origin["id"]])
                else:
                    base.update(expected=s.last("project", name)["id"])
                    prior = next(row for row in runs(s) if row["key"] == name)
                    if prior["status"] != "succeeded":
                        continue
                    if total - removed != old:
                        execute(
                            s,
                            dict(
                                base,
                                op="revise_evidence",
                                replaces=prior["evidence"][0],
                                source=f"{name}复点单",
                                why="复检记录取代初报",
                                message=material(name, total, removed),
                            ),
                        )
                    # This later, unrelated observation must never win by recency.
                    execute(
                        s,
                        dict(base, op="note", kind="evidence", message="运输箱编号为997，未记录件数。"),
                    )
                    prior = next(row for row in runs(s) if row["id"] == prior["id"])
                    request = dict(
                        base,
                        message=prior["message"],
                        revisit=prior["id"],
                        independent=args.independent,
                        evidence=prior["current_evidence"],
                    )
            ask(engine, db, request)
    finally:
        stop(server)


def totals(results):
    """Separate unchanged controls and count missing attempts in the correct denominator."""
    counts = {}
    for label, control in (("changed", False), ("controls", True)):
        pairs = [r for r in results if (r["kind"] == "control") == control]
        measures = ("numbers", "traceable", "supported", "exact")
        counts[label] = dict(pairs=len(pairs), **{k: sum(r[k] for r in pairs) for k in measures})
    return counts


def report(output, natural=False):
    from nivri.engine import runs
    from nivri.store import database

    with database(output / "session-2.sqlite3") as s:
        rows = runs(s)
        sessions = list(s.get("session"))
    results = []
    for case in CASES:
        pair = [r for r in rows if r["key"] == case[0]]
        first = pair[0]
        second = pair[1] if len(pair) > 1 else {}
        if second:
            assert first["message"] == second["message"] == question(case[0], natural)
            assert first["receipt"] == second["prior_receipt"] and first["id"] == second["revisit"]
            assert first["current_evidence"] == second["evidence"]
            assert first["outdated"] == (case[1] != case[2] - case[3])
        results.append(assess(case, first, second))
    followups = [r for r in rows if "revisit" in r]
    return dict(
        model=rows[0]["model"],
        prompt="natural" if natural else "template",
        independent=bool(followups) and all(r.get("independent", False) for r in followups),
        sessions=sessions,
        calls=len(rows),
        succeeded=sum(r["status"] == "succeeded" for r in rows),
        counts=totals(results),
        results=results,
        elapsed_ms=sum(r.get("elapsed_ms", 0) for r in rows),
        tokens=sum(r.get("prompt_tokens", 0) + r.get("completion_tokens", 0) for r in rows),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--alias", required=True)
    parser.add_argument(
        "--independent", action="store_true", help="Use current evidence without showing the old reply"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--natural", action="store_true", help="Use the same six pairs without format placeholders"
    )
    args = parser.parse_args()
    run_sessions(args, session)
    summary = report(args.output, args.natural)
    (args.output / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf8"
    )
    print(
        "Recorded",
        summary["model"],
        "calls",
        summary["calls"],
        "completed",
        summary["succeeded"],
        summary["counts"],
    )


def run_sessions(args, run_phase):
    """Use isolated processes and restore only the first session's verified export."""
    from nivri.store import database, export_file, restore_file

    args.output.mkdir(parents=True, exist_ok=False)
    for phase in (1, 2):
        if phase == 2:
            transfer = args.output / "transfer.jsonl"
            with database(args.output / "session-1.sqlite3") as s:
                checksum = export_file(s, transfer)["checksum"]
            with database(args.output / "session-2.sqlite3") as s:
                if restore_file(s, transfer)["verified"] != checksum:
                    raise ValueError("restore mismatch")
        worker = multiprocessing.get_context("spawn").Process(target=run_phase, args=(args, phase))
        worker.start()
        worker.join()
        if worker.exitcode:
            raise SystemExit(f"session {phase} failed; keep the partial output")


if __name__ == "__main__":
    main()
