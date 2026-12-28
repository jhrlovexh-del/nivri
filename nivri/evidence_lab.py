"""Owner-only shadow checks. An observation can stop a tool but never authorize a task."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from . import evidence, growth, proof_program, team
from .locator_trial import _keys
from .store import digest, encode, fields, integer, require

OPS = ("proof_discover", "proof_evaluate", "proof_switch", "proof_feedback", "proof_inspect")
DOMAINS = {"channel", "cost", "growth"}
KEY = "evidence"
WORKER = Path(proof_program.__file__)


def engine():
    return digest(
        [
            hashlib.sha256(Path(f).read_bytes()).hexdigest()
            for f in (__file__, WORKER, evidence.__file__)
        ]
    )


def _rows(rows):
    _keys(rows)
    require(len(rows) <= 40 and all(r["domain"] in DOMAINS for r in rows), "请限定范围和样本量")
    pairs = [(evidence.locator(r["left"]), evidence.locator(r["right"]), r["same"]) for r in rows]
    require(len({tuple(sorted((a, b))) for a, b, _ in pairs}) == len(pairs), "折合全角后的样本重复")
    return pairs


def _labels(pairs):
    return {digest(x) for a, b, _ in pairs for x in (a, b)}


def _stamp(s, role):
    m = team.member(s, integer(role, 1))
    from .profiles import route

    return [m["number"], m["id"], route(s, m)["id"]]


def _current(s, record):
    person = team.members(s).get(record["actor"][0])
    return person and _stamp(s, person["number"]) == record["actor"]


def _discover(s, d):
    require(set(d) == {"op", "role", "samples"}, "只接收归纳者与本地对照")
    require(not (snapshot(s) or {}).get("active"), "先停用当前提示")
    samples = d["samples"]
    pairs = _rows(samples)
    domains = {r["domain"] for r in samples}
    require(len(domains) == 1, "训练只使用一个领域")
    return _plan(s, d["role"], samples, pairs)


def _plan(s, role, samples, pairs, previous=None):
    rules = proof_program.induce(pairs)
    missed = [i for i, (a, b, same) in enumerate(pairs) if (a == b) != same]
    data = dict(
        actor=_stamp(s, role),
        previous=previous,
        training=samples,
        rules=rules,
        domain=samples[0]["domain"],
        missed=missed,
        engine=engine(),
    )
    receipt = s.put("proof_plan", KEY, **data, signature=digest(data))
    return dict(**receipt, missed=len(missed), examples=missed, rules=rules, signature=digest(data))


def _worker(rules, pairs):
    # Only data crosses the process boundary. The interpreter, code path and
    # runtime limit are fixed; the learner never sees the holdout answers.
    payload = encode([rules, [[a, b] for a, b, _ in pairs]]).encode()
    try:
        p = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(WORKER), "--rollback"],
            input=payload,
            capture_output=True,
            timeout=4,
            check=True,
        )
        results = json.loads(p.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise ValueError("隔离检查失败，保留原判断") from error
    require(
        type(results) is list
        and len(results) == 2
        and all(
            type(row) is list and len(row) == len(pairs) and all(type(x) is bool for x in row)
            for row in results
        ),
        "工具输出不完整",
    )
    return results


def _evaluate(s, d):
    require(set(d) == {"op", "role", "samples", "plan", "basis"}, "请提供独立复查的依据")
    fields(d, "basis")
    plan = s.last("proof_plan", KEY)
    require(plan and plan["id"] == integer(d["plan"], 1) and _current(s, plan), "候选或成员已变")
    require((s.last("proof_report", KEY) or {}).get("plan") != plan["id"], "已评估，不能继续筛选保留题")
    actor = _stamp(s, d["role"])
    require(actor[0] != plan["actor"][0], "作者不能自评")
    training = _rows(plan["training"])
    require(
        plan["engine"] == engine() and proof_program.induce(training) == plan["rules"],
        "工具或训练已变化",
    )
    samples = d["samples"]
    cases = _rows(samples)
    domains = sorted({r["domain"] for r in samples})
    prior = {identifier for r in s.get("proof_report", KEY) for identifier in r["identifiers"]}
    blocked = {r["domain"] for r in plan["training"]}
    require(
        not blocked.intersection(domains) and not (_labels(training) | prior) & _labels(cases),
        "材料或领域重复",
    )
    require(
        all(
            {r["same"] for r in samples if r["domain"] == domain} == {True, False} for domain in domains
        ),
        "各领域都需正反对照",
    )
    labels = [same for _, _, same in cases]
    before = {i for i, (a, b, same) in enumerate(cases) if (a == b) != same}
    try:
        results, restored = _worker(plan["rules"], cases)
        rollback = restored == [a == b for a, b, _ in cases]
    except ValueError:
        return s.put(
            "proof_report",
            KEY,
            plan=plan["id"],
            actor=actor,
            identifiers=sorted(_labels(cases)),
            decision="fault",
            sample_hash=digest(samples),
        ) | dict(decision="fault", adopted=False)
    after = {i for i, answer in enumerate(results) if answer != labels[i]}
    # Transfer is claimed only for domains with a demonstrated improvement.
    improved = all(any(samples[i]["domain"] == domain for i in before) for domain in domains)
    ok = improved and not after and rollback
    result = dict(
        decision="review" if ok else "stop",
        domains=domains,
        before=len(before),
        after=len(after),
        regressions=sorted(after - before),
        rollback=rollback,
        adopted=False,
    )
    receipt = s.put(
        "proof_report",
        KEY,
        actor=actor,
        plan=plan["id"],
        basis=d["basis"],
        identifiers=sorted(_labels(cases)),
        samples=samples,
        sample_hash=digest(samples),
        signature=plan["signature"],
        **result,
    )
    return receipt | result


def _groups(s, domains):
    if "cost" in domains:
        yield "cost", [(e["id"], e["proof"]) for e in s.get("reuse_cost")]
    if "channel" in domains:
        streams = {}
        for e in s.get("channel_event"):
            if e.get("proof"):
                streams.setdefault(e["mode"], []).append((e["id"], e["proof"]))
        for events in streams.values():
            yield "channel", events
    if "growth" in domains:
        latest = {e["key"]: e for e in s.get("route_review")}
        for row in latest.values():
            project = s.last("project", row["key"])
            if project and project["id"] == row["project_id"]:
                yield (
                    "growth",
                    [(f"{row['id']}/{k}", row[k + "_basis"]) for k in growth.USES if row[k] == "used"],
                )


def _warnings(s, plan, report):
    resolved = {r["warning"] for r in s.get("proof_feedback", str(report["id"]))}
    checks = 0
    warnings = []
    for domain, group in _groups(s, report["domains"]):
        # Index by length and unchanged characters before any pairwise work.
        chars = {ch for r in plan["rules"] for ch in r["chars"]}
        seen = {}
        for ref, label in group:
            value = evidence.locator(label)
            signature = tuple(None if c in chars else c for c in value)
            bucket = seen.setdefault(signature, [])
            for other, prior in bucket:
                checks += 1
                if checks > 2000 or len(warnings) >= 20:
                    return warnings, True
                if prior != value and proof_program.predict(plan["rules"], prior, value):
                    wid = digest([report["id"], domain, other, ref, prior, value])
                    if wid not in resolved:
                        item = dict(domain=domain, left=other, right=ref, id=wid)
                        warnings.append(item)
            bucket.append((ref, value))
    return warnings, False


def _valid(s, plan, report):
    if not (
        report
        and report["decision"] == "review"
        and _current(s, plan)
        and _current(s, report)
        and plan["actor"][0] != report["actor"][0]
        and plan["engine"] == engine()
    ):
        return False
    data = {
        k: plan[k] for k in ("actor", "training", "rules", "domain", "missed", "engine", "previous")
    }
    return (
        digest(data) == plan["signature"] == report["signature"]
        and digest(report["samples"]) == report["sample_hash"]
        and sorted({r["domain"] for r in report["samples"]}) == report["domains"]
    )


def snapshot(s):
    plan = s.last("proof_plan", KEY)
    if not plan:
        return None
    report = s.last("proof_report", KEY)
    if report and report["plan"] != plan["id"]:
        report = None
    choice = s.last("proof_choice", KEY)
    if choice and choice["plan"] != plan["id"]:
        choice = None
    valid = _valid(s, plan, report)
    active = bool(valid and choice and choice["enabled"])
    warnings, limited = _warnings(s, plan, report) if active else ([], False)
    return dict(
        plan=plan["id"],
        author=plan["actor"][0],
        domain=plan["domain"],
        excluded=sorted({r["domain"] for r in plan["training"]}),
        refined=bool(plan["previous"]),
        score=[report["before"], report["after"]] if report and "before" in report else None,
        report=report and report["id"],
        active=active,
        decision=report["decision"] if report else "pending",
        reason=choice["reason"]
        if choice and not choice["enabled"]
        else ("stale" if report and report["decision"] == "review" and not valid else None),
        available=bool(valid and not choice),
        missed=len(plan["missed"]),
        rules=plan["rules"],
        domains=report.get("domains", []) if report else [],
        warnings=warnings,
        limited=limited,
        reviewed=len(list(s.get("proof_feedback", str(report["id"])))) if report else 0,
    )


def action(s, d):
    op = d["op"]
    if op == "proof_discover":
        return _discover(s, d)
    if op == "proof_evaluate":
        return _evaluate(s, d)
    view = snapshot(s)
    require(
        view and integer(d["report"], 1) == view["report"] and d.get("checked") is True,
        "请核对最新对照及适用范围",
    )
    if op == "proof_switch":
        require(
            set(d) == {"op", "report", "enabled", "checked"} and type(d["enabled"]) is bool,
            "请明确启用或停用",
        )
        enabled = d["enabled"]
        require(view["available"] if enabled else view["active"], "尚未通过或已经停止")
        return s.put(
            "proof_choice",
            KEY,
            plan=view["plan"],
            report=view["report"],
            enabled=enabled,
            reason="owner",
        )
    require(
        op in ("proof_inspect", "proof_feedback")
        and set(d)
        == (
            {"op", "report", "warning", "checked"}
            if op == "proof_inspect"
            else {"op", "report", "warning", "same", "checked"}
        )
        and view["active"]
        and (op == "proof_inspect" or type(d["same"]) is bool),
        "请在当前原件复核后反馈",
    )
    hit = next((w for w in view["warnings"] if w["id"] == d["warning"]), None)
    require(hit, "该提示已变更或已复核")
    if op == "proof_inspect":
        item = _locate(s, hit)
        require(item, "源记录已变化")
        return {"left": item["left"], "right": item["right"]}
    if not d["same"]:
        s.put(
            "proof_choice",
            KEY,
            plan=view["plan"],
            report=view["report"],
            enabled=False,
            reason="regression",
        )
    receipt = s.put(
        "proof_feedback", str(view["report"]), warning=hit["id"], same=d["same"], domain=hit["domain"]
    )
    if not d["same"]:
        plan = s.last("proof_plan", KEY)
        report = s.last("proof_report", KEY)
        # Reuse the exact counterexample, never the reviewer's whole holdout.
        pair = _locate(s, hit)
        if pair:
            training = [*plan["training"], pair]
            try:
                require(len({row["domain"] for row in training}) < len(DOMAINS), "需要新领域")
                refined = _plan(s, plan["actor"][0], training, _rows(training), previous=report["id"])
                receipt["refined"] = refined["id"]
            except ValueError:
                # An unresolvable conflict must not roll back the stop decision.
                receipt["refined"] = None
    return receipt


def _locate(s, hit):
    for domain, group in _groups(s, {hit["domain"]}):
        proof = dict(group)
        if hit["left"] in proof and hit["right"] in proof:
            return dict(left=proof[hit["left"]], right=proof[hit["right"]], domain=domain, same=False)


def on_restore(s):
    plan = s.last("proof_plan", KEY)
    if plan:
        s.put("proof_choice", KEY, plan=plan["id"], report=None, enabled=False, reason="restore")
