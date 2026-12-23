"""Local, owner-selected replay. Data never supplies executable code or a file name."""

import hashlib
import secrets
from collections import OrderedDict
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock
from time import perf_counter_ns

from . import attempts, handoff, output
from .store import digest, encode, integer, require

TOOL = "nivri.output.inspect_reply"

# A refresh may ask for the same snapshot many times. Cache only the digest of
# a successful deterministic comparison, never an answer or a grant. Re-check
# scope, source, expiry, version and checker in resolve() on every read.
_verified = OrderedDict()
_lock = Lock()


def fingerprint():
    """Both the checker and the fixed scoring harness are part of a trial."""
    try:
        return hashlib.sha256(
            Path(output.__file__).read_bytes() + b"\0" + Path(__file__).read_bytes()
        ).hexdigest()
    except OSError:
        return None


def declarations(s, role, key):
    entries = [x for x in s.get("skill", key) if x["role"] == role]
    require(entries, "没有这份技能记录")
    last = entries[-1]
    tool = next((x for x in reversed(entries) if x["stage"] <= 3), None)
    require(
        tool and tool["stage"] == 3 and tool["version"] == last["version"] and tool["tool"] == TOOL,
        "目前仅能复验内置的单行 JSON 字段检查器",
    )
    return last, tool


def classify(message, schema):
    config = dict(json_object=True)
    if schema:
        config.update(json_fields=schema)
    return output.inspect_reply(config, dict(result="done", text=message))["error"] is None


def samples(job, seed):
    """The historical counterexample and separate generated cases with explicit oracles."""
    schema = job["json_fields"]
    name = "n" + seed
    held = f"{name}:int, note:text, ok:bool?"
    old = job["reply"]["text"]
    good = {name: 3, "note": "ok", "ok": None}
    return [
        ("regression", schema, old, False),
        ("control", "total:int", '{"total":16}', True),
        ("syntax", "total:int", "{total:16}", False),
        ("holdout", held, encode(good), True),
        ("holdout", held, encode({**good, name: True}), False),
        ("holdout", held, encode({**good, "note": " "}), False),
        ("holdout", held, encode({**good, "extra": 1}), False),
        ("holdout", held, encode({**good, "ok": False}), True),
    ]


def source(s, role, number, *, past=False):
    item = (
        handoff.historical(s, integer(number, 1), {}) if past else handoff.live(s, integer(number, 1))
    )
    require(
        item["role"] == role
        and not item["parent"]
        and item.get("json_fields")
        and item["status"] == "format_error"
        and item["format_check"]["syntax"],
        "请选择该成员仍有效的字段不符回执",
    )
    return item


def freeze(s, role, key, d):
    require(set(d) == {"op", "role", "key", "expected", "source"}, "请只指定技能和反例")
    last, tool = declarations(s, role, key)
    require(last["id"] == integer(d["expected"], 1), "技能已更新")
    item = source(s, role, d["source"])
    stamp = fingerprint()
    require(stamp, "无法核对内置工具")
    seed = secrets.token_hex(5)
    data = dict(
        role=role,
        skill=tool["id"],
        version=tool["version"],
        source=item["id"],
        receipt=item["reply"]["id"],
        tool_sha256=stamp,
        seed=seed,
        sample_sha256=digest(samples(item, seed)),
        baseline="syntax",
        candidate="schema",
        rubric="exact-decision-v1",
        until=(s.now + timedelta(days=30)).isoformat(),
    )
    return s.put("skill_plan", key, **data) | dict(tool_sha256=stamp, source=item["id"])


def resolve(s, role, key, plan):
    _, tool = declarations(s, role, key)
    require(
        plan
        and plan["key"] == key
        and plan["role"] == role
        and plan["skill"] == tool["id"]
        and plan["version"] == tool["version"]
        and plan["tool_sha256"]
        and plan["tool_sha256"] == fingerprint()
        and datetime.fromisoformat(plan["at"]) <= s.now < datetime.fromisoformat(plan["until"]),
        "工具、范围或有效期已变，请重新固定试验",
    )
    item = source(s, role, plan["source"], past=True)
    cases = samples(item, plan["seed"])
    require(
        item["reply"]["id"] == plan["receipt"] and digest(cases) == plan["sample_sha256"],
        "依据或样本已变化",
    )
    return cases


def compare(cases):
    errors = [0, 0]
    regressions = []
    outcomes = []
    rollback = True
    for i, (family, schema, message, expected) in enumerate(cases):
        baseline = classify(message, None)
        candidate = classify(message, schema)
        rollback &= classify(message, None) == baseline
        errors[0] += baseline != expected
        errors[1] += candidate != expected
        if baseline == expected != candidate:
            regressions.append(i)
        outcomes.append(
            dict(index=i, family=family, expected=expected, baseline=baseline, candidate=candidate)
        )
    fixed = outcomes[0]["baseline"] and not outcomes[0]["candidate"]
    passed = fixed and rollback and not errors[1] and not regressions
    return dict(
        cases=len(cases),
        held_out=sum(row[0] == "holdout" for row in cases),
        regression_fixed=fixed,
        baseline_errors=errors[0],
        candidate_errors=errors[1],
        regressions=regressions,
        rollback_ok=rollback,
        decision="review" if passed else "reject",
        outcomes=outcomes,
    )


def trial(s, role, key, d):
    require(set(d) == {"op", "role", "key", "plan"}, "试验仅接受已固定的编号")
    plan = s.by_id("skill_plan", integer(d["plan"], 1))
    cases = resolve(s, role, key, plan)
    start = perf_counter_ns()
    results = compare(cases)
    elapsed = perf_counter_ns() - start
    data = dict(
        role=role,
        plan=plan["id"],
        skill=plan["skill"],
        version=plan["version"],
        tool_sha256=plan["tool_sha256"],
        sample_sha256=plan["sample_sha256"],
        elapsed_ns=elapsed,
        results=results,
        simulation=True,
    )
    saved = s.put("skill_run", key, **data)
    _remember(plan, results)
    return saved | data


def _remember(plan, results):
    stamp = digest([plan, results])
    with _lock:
        _verified[stamp] = None
        _verified.move_to_end(stamp)
        if len(_verified) > 128:
            _verified.popitem(last=False)


def _consistent(plan, results, cases):
    with _lock:
        if digest([plan, results]) in _verified:
            return True
    if results != compare(cases):
        return False
    _remember(plan, results)
    return True


def report(s, items):
    """Rebuild S3 from local replay and S4 only from independently accepted transport records."""
    current = {(r["role"], r["key"]): r["id"] for r in s.get("skill")}
    for x in items:
        role, key = x["role"], x["key"]
        active = current[role, key] == x["id"]
        x.update(
            reported_stage=x["stage"],
            verified_stage=None,
            current=active,
            verification="declared" if active else "history",
        )
        if not active or x["stage"] < 3:
            continue
        try:
            _, tool = declarations(s, role, key)
            x.update(can_replay=True, tool_record=tool["id"])
            run = next(
                (
                    r
                    for r in reversed(list(s.get("skill_run", key)))
                    if r["skill"] == tool["id"] and r["role"] == role
                ),
                None,
            )
            if not run:
                continue
            x.update(verification="recheck", run=run["id"])
            plan = s.by_id("skill_plan", run["plan"])
            cases = resolve(s, role, key, plan)
            results = run["results"]
            if (
                run["sample_sha256"] == plan["sample_sha256"]
                and run["tool_sha256"] == plan["tool_sha256"]
                and run["version"] == tool["version"]
                and results["decision"] == "review"
                and _consistent(plan, results, cases)
            ):
                reuse = _reuse(s, plan, run["id"])
                x.update(verified_stage=3, verification="local", reuse=reuse)
                if (
                    len(reuse["field"]) >= 2
                    and not reuse["stopped"]
                    and tool.get("rollback", "").strip()
                ):
                    x.update(verified_stage=4, verification="field", fallback="syntax")
        except (ValueError, KeyError, TypeError):
            continue
    return items


def candidates(s, jobs):
    # Suggestions contain only the workflow and task numbers in this project.
    accepted = {j["parent"] for j in jobs if j["parent"] and j["status"] == "accepted"}
    groups = {}
    for j in jobs:
        if j["id"] not in accepted or not j.get("json_fields") or j["parent"]:
            continue
        scope = (j["project_id"], j["role"], j["member_id"], j.get("binding_id"), j["json_fields"])
        sample = attempts.family(s.by_id("note", j["note"])["message"])
        groups.setdefault(scope, {}).setdefault(sample, j["id"])
    return [
        dict(project_id=scope[0], role=scope[1], tool=TOOL, sources=list(records.values()))
        for scope, records in groups.items()
        if len(records) > 1
    ]


def snapshot(s, jobs):
    return dict(
        skills=report(s, list(s.get("skill"))),
        skill_candidates=candidates(s, jobs),
        skill_runs=list(s.get("skill_run")),
        skill_plans=[
            {k: p[k] for k in ("id", "role", "key", "version", "source", "skill", "until")}
            for p in s.get("skill_plan")
        ],
    )


def _reuse(s, plan, run_id):
    """Owner acceptance is distinct from both local replay and field certification."""
    src = source(s, plan["role"], plan["source"], past=True)
    cache = {"past_receipts": True}
    jobs = [handoff._state(s, j, cache) for j in s.get("handoff")]
    accepted = {j["parent"] for j in jobs if j["parent"] and j["status"] == "accepted"}
    rejected = {j["parent"] for j in jobs if j["parent"] and j["status"] == "fail"}
    result = dict(accepted=[], stopped=None, field=[])
    seen = set()
    original = s.last("handoff_transport", str(src["id"]))
    verified_env = (
        original.get("environment")
        if original and src["matched"] and src["assistant_match"] == "same"
        else None
    )
    environment = None
    reviews = {j["parent"]: j for j in jobs if j["parent"] and j["status"] == "accepted"}
    for j in jobs:
        method = j.get("method")
        if not method or method["skill"] != plan["skill"] or method["run"] != run_id:
            continue
        check = s.last("method_check", str(j["id"]))
        if j["status"] in ("format_error", "disputed") or j["id"] in rejected:
            result["stopped"] = j["id"]
        elif (
            j["id"] in accepted
            and j["reply"]
            and j["reply"]["result"] == "done"
            and check
            and check["receipt"] == j["reply"]["id"]
            and check["run"] == method["run"]
            and check["passed"] is True
            and check["receiver"] == j["member_id"]
            and check["task"] == j["id"]
            and method["run"] < j["id"] < check["receipt"] < check["id"]
        ):
            result["accepted"].append(j["id"])
            if (
                j["role"] != plan["role"]
                or not j["matched"]
                or j["assistant_match"] != "same"
                or j["member_id"] != src["member_id"]
            ):
                continue
            rev = reviews[j["id"]]
            delivery = s.last("handoff_sent", str(j["id"]))
            project = s.by_id("project", j["project_id"])
            if (
                not delivery
                or rev["id"] <= check["id"]
                or rev["role"] in (project["owner"], j["role"], *project["contributors"])
                or not rev["reply"].get("counterexample", "").strip()
            ):
                continue
            transport = s.last("handoff_transport", str(j["id"]))
            environment_id = transport.get("environment") if transport else None
            if (
                not isinstance(environment_id, str)
                or len(environment_id) != 64
                or environment_id != verified_env
                or original["recipient"] != delivery["recipient"]
                or s.last("handoff_sent", str(src["id"]))["provider"] != delivery["provider"]
            ):
                continue
            stamp = (
                delivery["recipient"],
                delivery["provider"],
                environment_id,
                j["member_id"],
                plan["tool_sha256"],
            )
            keys = {
                ("project", j["project"]),
                ("goal", attempts.family(project["goal"])),
                ("task", attempts.family(s.by_id("note", j["note"])["message"])),
                ("reply", digest(j["reply"]["text"])),
            }
            if keys & seen or (environment and environment != stamp):
                continue
            seen.update(keys)
            environment = stamp
            result["field"].append(
                dict(job=j["id"], review=rev["id"], accept=rev["accepted"], environment=digest(stamp))
            )
    return result


def match(s, item, job):
    """Derive a data-only preflight from a replayed failure. No old payload enters a task."""
    if (
        not job.get("json_fields")
        or job.get("mode") not in (None, "adapter", "orca")
        or job.get("parent")
        or "wire_sha256" in job
        or "lesson" in job
    ):
        return None
    candidates = []
    for row in report(s, list(s.get("skill"))):
        if row["verified_stage"] not in (3, 4) or row["reuse"]["stopped"]:
            continue
        run = s.by_id("skill_run", row["run"])
        plan = s.by_id("skill_plan", run["plan"])
        src = source(s, row["role"], plan["source"], past=True)
        if (
            (
                src["project_id"] != item["project_id"]
                and not (job.get("transfer_method") and job["role"] == row["role"])
            )
            or src["json_fields"] != job["json_fields"]
            or src.get("mode") not in (None, "adapter", "orca")
            or attempts.family(s.by_id("note", src["note"])["message"])
            == attempts.family(item["message"])
        ):
            continue
        # Share only a schema predicate already present in the receiving contract.
        schema = output._schema(job["json_fields"])
        value = output._parse(src["reply"]["text"])
        fields = [
            k for k, t in schema.items() if k not in value or output._mismatch({k: value[k]}, {k: t})
        ]
        check = ", ".join(f"{k}:{schema[k]}" for k in fields) or "只保留约定字段"
        candidates.append(
            dict(
                skill=plan["skill"],
                run=run["id"],
                source=src["id"],
                reviewer_required=True,
                shared=job["role"] != row["role"],
                check=check,
            )
        )
    return candidates[0] if len(candidates) == 1 else None
