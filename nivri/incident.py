"""Evidence-linked faults and interventions. No diagnosis awards a score or sends a message."""

import json
import re
import subprocess
import sys
from pathlib import Path
from time import perf_counter_ns

from . import scrutiny, study_formula
from .store import digest, encode


def diagnose(s, key, source, observations, *, context=None):
    if not observations:
        return
    # Observed signals may coexist. An unconfirmed send takes precedence over retry.
    checks = {
        "delivery": ("发送结果未确认", "传输未确认不能解释为模型失败", "先核对原请求与回执，不重发"),
        "stale": ("依据或权限已变化", "不能沿用旧范围的执行结果", "对比原版和当前授权、资料及成员"),
        "tool": ("执行环境未完成检查", "没有程序结论，不能评定成员能力", "核对运行环境和超时记录"),
        "incomplete": ("答复被截断", "不能据此确认内容完整", "对照任务要求逐项勾验遗漏"),
        "missing": ("交付缺少约定字段", "结构可读不能证明内容齐全", "按原字段约定重验返回值"),
        "format": ("答复不符合机器读取约定", "语法失败时不能归咎于字段内容", "按原始格式逐项检查"),
        "transfer": ("旧方法出现反例", "早期通过不代表新条件仍成立", "停用该次迁移并对照原条件"),
        "review": ("独立复核未通过", "执行方自检不能推翻反例", "回到实现，先复现反例"),
        "scope": ("选用的证据已被更正", "未证明旧结论仍成立", "对照更正前后的原文及适用范围"),
        "duplicate": (
            "不同成员正在处理相同请求",
            "可能是独立复核，不据此认定浪费",
            "核对是否需要盲答或拆分职责",
        ),
        "forecast": ("预测偏离观测", "误差不能单独证明是模型问题", "先核对量纲和输入，再比较新旧方法"),
        "coverage": ("仍有文件或告警未复核", "局部修复不能证明范围全覆盖", "先查未处理文件与运行版本"),
        "uncertain": (
            "尚无足够执行证据",
            "不能区分需求、知识、推理或工具问题",
            "补齐最小复现与实际输出",
        ),
    }
    cases = [
        dict(cause=k, support=v, against=checks[k][1], next=checks[k][2])
        for k, v in observations.items()
    ]
    scrutiny.record(
        s,
        scrutiny.scope(s, key),
        "diagnosis",
        [source],
        "、".join(checks[k][0] for k in observations),
        "该任务需核实，尚未调整成员能力。",
        checks[cases[0]["cause"]][2],
        "保留原件，出现新依据后再检查。",
        cases=cases,
        context=context or {},
        strength="observed",
    )


def allocation(s, job):
    from . import attempts, handoff

    note = s.by_id("note", job["note"])
    if not note or re.search("独立|盲答|分别|平行|交叉", note["message"]):
        return
    for other in handoff.rows(s, project=job["project"]):
        if (
            other["project_id"] == job["project_id"]
            and other["role"] != job["role"]
            and not other["parent"]
            and other["status"] in ("ready", "claimed")
            and attempts.family(s.by_id("note", other["note"])["message"])
            == attempts.family(note["message"])
        ):
            diagnose(
                s,
                job["project"],
                note["id"],
                {"duplicate": other["id"]},
                context=dict(task=other["id"]),
            )
            break


_LIST = re.compile(r"(?:必须包含|必含小节|必填项)\s*[：:]([^。；;\n]*)")
_PLACEHOLDER = re.compile(
    r"(?:[为是]?)(?:待补(?:充)?|待定|待填|略|省略|暂无|未填|未提供|见上|同上|todo|tbd|na|none|null)?",
    re.I,
)


def requirements(message):
    groups = [
        m[1]
        for m in _LIST.finditer(message)
        if not message[: m.start()].rstrip(" \t")
        or message[: m.start()].rstrip(" \t").endswith(("。", "；", ";", "\n"))
    ]
    if not groups or any(len(group) > 180 for group in groups):
        return []
    parts = [part.strip() for group in groups for part in re.split("[、,，]", group)]
    if not 2 <= len(set(parts)) <= 10 or not all(
        re.fullmatch(r"[\w -]{1,24}", p) and re.search(r"\w", p) for p in parts
    ):
        return []
    return sorted(set(parts))


def coverage_report(parts, reply, review=""):
    """Find textual support, never score correctness or infer the meaning of a synonym."""
    body = _LIST.sub("\n", reply)
    labels = re.compile("|".join(re.escape(p) for p in sorted(parts, key=len, reverse=True)))

    def substance(fragment):
        value = re.sub(r"[\W_]+", "", labels.sub("", fragment))
        return bool(value and not _PLACEHOLDER.fullmatch(value))

    seen = set()
    heading = None
    for sentence in re.split(r"[。；;\n]", body):
        hits = list(labels.finditer(sentence))
        if heading and not hits and sentence.strip() and substance(sentence):
            seen.add(heading)
        if sentence.strip():
            heading = None
        if len(hits) == 1 and not re.sub(r"[\W_]+", "", labels.sub("", sentence)):
            heading = hits[0][0]
        for i, hit in enumerate(hits):
            end = hits[i + 1].start() if i + 1 < len(hits) else len(sentence)
            if substance(sentence[hit.end() : end]):
                seen.add(hit[0])
    missing = [p for p in parts if p not in seen]
    located = {}
    used = []
    for line in review.splitlines():
        match = re.fullmatch(r"(.{1,24}?)\s*「([^「」]{2,300})」[。.]?", line.strip())
        if not match:
            continue
        name, quote = match[1].strip(), match[2].strip()
        if name not in missing or name in located or len(quote) < 2 or not substance(quote):
            continue
        start = body.find(quote)
        end = start + len(quote)
        if start < 0 or any(start < right and end > left for left, right in used):
            continue
        used.append((start, end))
        located[name] = quote
    return dict(missing=missing, located=located, unresolved=[p for p in missing if p not in located])


def coverage(s, task, reply, event):
    parts = task.get("required_items", [])
    if not parts:
        return
    missing = coverage_report(parts, reply)["missing"]
    suspended = bool(missing and (task.get("check_source") or task.get("suspended")))
    receipt = s.put(
        "requirement_check",
        task["contract"],
        task=task["id"],
        actual=event,
        missing=missing,
        intervention=task.get("check_source"),
        original=task["original_request"] if "original_request" in task else digest(task["message"]),
        suspended=suspended,
    )
    if missing:
        scrutiny.record(
            s,
            scrutiny.scope(s, task["project"]),
            "omission",
            [task["id"], event],
            "未定位到完整答复：" + "、".join(missing),
            "可能漏答、只写了标题或改用了同义表述。",
            "先对照原文定位对应段落。",
            "自查提示未能防止遗漏，已停用，需人工核对。"
            if suspended
            else "原文已锁定，只保留本机核对结果。"
            if task.get("wire_sha256")
            else "下次同类要求在发送前提醒逐项自查。",
            context=dict(task=task["id"], check=receipt["id"]),
        )


def _located_and_accepted(s, check):
    """A valid, independently located answer overrides a literal miss for the next draft."""
    from .handoff import live

    author = s.by_id("handoff", check["task"])
    if not author:
        return False
    latest = s.last("handoff", author["key"])
    if latest.get("parent") != author["id"]:
        return False
    review = live(s, latest["id"])
    return review["status"] == "accepted" and set(check["missing"]) <= set(
        review.get("coverage", {}).get("located", {})
    )


def preflight(s, p, person, message, binding, *, pinned=False):
    parts = requirements(message)
    if not parts:
        return {}
    key = digest([scrutiny.scope(s, p["key"]), person["id"], binding, parts])
    history = list(s.get("requirement_check", key))
    original = digest(message)
    plan = dict(required_items=parts, contract=key, original_request=original)
    if any(row.get("suspended") for row in history):
        plan.update(suspended=True)
    elif (
        not pinned
        and history
        and history[-1]["missing"]
        and not any(row["original"] == original for row in history)
        and not _located_and_accepted(s, history[-1])
    ):
        plan.update(check_source=history[-1]["id"], focus_items=history[-1]["missing"])
    return plan


def model(s, job, event, status, data):
    task = s.by_id("run", job)
    if not task:
        return
    key = task["project"]
    if status == "succeeded":
        coverage(s, task, data.get("text", ""), event)
        scrutiny.observe(
            s,
            key,
            "run_end",
            event,
            data.get("text", ""),
            role=task["role"],
            instruction=task.get("message"),
            dependencies=task.get("evidence", []),
        )
    code = data.get("error")
    causes = {}
    if status == "interrupted" or (status == "failed" and code in ("app_timeout", "timeout")):
        causes["delivery"] = job
    if status == "stale":
        causes["stale"] = job
    if status == "incomplete":
        causes["incomplete"] = event
    if status == "failed":
        causes["tool" if code in ("timeout", "app_timeout", "service_error") else "uncertain"] = code
    diagnose(
        s,
        key,
        event,
        causes,
        context=dict(
            task=job,
            member=task["member_id"],
            model=digest(task.get("model_target")),
            evidence=task.get("evidence", []),
        ),
    )


def handoff_result(s, row, receipt, reply):
    from .output import inspect_reply

    observations = {}
    if reply["result"] == "fail":
        observations["review"] = receipt
    if reply["result"] == "failed":
        observations["uncertain"] = receipt
    if reply["result"] == "done":
        note = s.by_id("note", row["note"])
        coverage(s, row, reply["text"], receipt)
        scrutiny.observe(
            s,
            row["project"],
            "handoff_reply",
            receipt,
            reply["text"],
            role=row["role"],
            instruction=note["message"],
        )
        check = inspect_reply(row, reply)
        if check and check["error"]:
            observations["missing" if check["syntax"] else "format"] = check["error"]
            if row.get("method"):
                observations["transfer"] = row["method"]["run"]
    diagnose(
        s,
        row["project"],
        receipt,
        observations,
        context=dict(
            task=row["id"],
            request=row["note"],
            member=row["member_id"],
            method=row.get("method", {}).get("run"),
        ),
    )


def explain_drift(formula, rows, split):
    # Use the prefix only. Compare alternative explanations before fitting
    # the replacement. A failed invariant rules out the simple explanation.
    from math import isclose, isfinite

    points = []
    start = int(any(expr.startswith("p") for expr, _ in formula["terms"]))
    for i in range(start, split):
        miss = study_formula.compare(formula, rows[: i + 1], i)["first"]
        actual = rows[i][formula["column"]]
        expected = miss["predicted"] if miss else actual
        if isfinite(expected):
            points.append((i + 2, expected, actual))
    if len(points) < 2:
        return []
    hypotheses = []
    for name, scale in (("统一偏移", False), ("统一比例或单位换算", True)):
        anchor = next((p for p in points if not scale or abs(p[1]) > 1e-9), None)
        if not anchor:
            continue
        n, x, y = anchor
        factor = y / x if scale else y - x
        counter = next(
            (
                i
                for i, a, b in points
                if not isclose(a * factor if scale else a + factor, b, abs_tol=1e-7, rel_tol=1e-8)
            ),
            None,
        )
        hypotheses.append(
            dict(
                name=name,
                reference=n,
                counter=counter,
                observed=len(points),
                status="excluded" if counter else "consistent",
            )
        )
    return hypotheses


def verify(formula, names, rows, start):
    source = study_formula.program(formula, names)
    if not start and any(term.startswith("p") for term, _ in formula["terms"]):
        start = 1
    payload = dict(source=source, rows=rows, start=start, target=formula["column"])
    runner = Path(__file__).with_name("study_oracle.py")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(runner)],
            input=encode(payload).encode(),
            capture_output=True,
            timeout=4,
        )
        if result.returncode:
            return None
        return dict(
            json.loads(result.stdout),
            tool=digest(source),
            checker=digest(runner.read_text(encoding="utf8")),
            split=start,
        )
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return None


def study(s, key, data, status, formula, names, rows, start, result):
    begin = perf_counter_ns()
    audit = verify(formula, names, rows, start)
    candidate = status in ("candidate", "revised", "reused")
    if candidate and (
        not audit
        or audit["errors"]
        or not audit["checked"]
        or (status != "reused" and not audit["baseline"])
    ):
        status = "refuted" if audit and audit["errors"] else "inconclusive"
    entry = s.put(
        "study",
        key,
        **data,
        status=status,
        formula=formula,
        audit=audit,
        verification_ns=perf_counter_ns() - begin,
        **result,
    )
    observed = {}
    if data.get("blocked_by"):
        observed.update(transfer=data["blocked_by"])
    if data.get("previous"):
        observed.update(forecast=data["previous"], transfer=data["parent"])
    if status == "refuted":
        observed.update(forecast=result.get("first") or (audit or {}).get("errors", []))
    if audit is None:
        observed.update(tool=entry["id"])
    diagnose(
        s,
        key,
        entry["id"],
        observed,
        context=dict(
            note=data["note"],
            status=status,
            parent=data.get("parent"),
            alternatives=data.get("alternatives", []),
            audit=audit,
        ),
    )
    return entry
