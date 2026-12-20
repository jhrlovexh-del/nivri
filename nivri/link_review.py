"""Out-of-process evidence linkage and independent scoring. This cannot grant approval."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .link_lab import check, discover, stamp
from .store import require


def isolated(plan, observed, records, policy=None):
    """Send the frozen program and two unordered collections, never the answer key."""
    payload = dict(plan=plan, observed=observed, records=records)
    if policy is not None:
        payload["policy"] = policy
    data = json.dumps(payload, ensure_ascii=False).encode()
    require(len(data) <= 4_000_000, "核对材料过大")
    worker = Path(__file__).resolve().with_name("link_lab.py")
    with TemporaryDirectory() as d:
        try:
            run = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(worker)],
                cwd=d,
                env={k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ},
                input=data,
                capture_output=True,
                timeout=15,
                check=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError("未能独立核对，检查材料、训练集重合或执行限制") from exc
    return json.loads(run.stdout)


def assess(plan, observed, records, proof, expected, policy=None, expected_leads=None):
    """Only count externally labelled matches and abstentions. Any error stops use."""
    require(
        type(expected) is list
        and len(expected) == len(observed)
        and all(j is None or type(j) is int and 0 <= j < len(records) for j in expected),
        "判据须逐条列出唯一目标或无可用目标",
    )
    real = [j for j in expected if j is not None]
    require(len(real) == len(set(real)), "不能指定多个来源共用同一目标")
    require(stamp(proof) == stamp(check(plan, observed, records, policy)), "实验结果与冻结输入不一致")
    wrong = sum(
        actual is not None and actual != truth for actual, truth in zip(proof["links"], expected)
    )
    missed = sum(
        actual is None and truth is not None for actual, truth in zip(proof["links"], expected)
    )
    details = {}
    controls = len(expected) - len(real)
    if policy is not None:
        leads = expected_leads if expected_leads is not None else [None] * len(expected)
        require(
            type(leads) is list
            and len(leads) == len(expected)
            and all(
                k is None or type(k) is int and 0 <= k < len(records) and expected[i] is None
                for i, k in enumerate(leads)
            ),
            "线索须单独核对，不可同时标作对应",
        )
        positions = [k for k in leads if k is not None]
        require(len(set(positions + real)) == len(positions) + len(real), "同一目标不能分给多行")
        controls -= len(positions)
        details = dict(
            leads=len(positions),
            wrong_leads=sum(
                x is not None and x != y for x, y in zip(proof["leads"], leads, strict=True)
            ),
            missed_leads=sum(
                x is None and y is not None for x, y in zip(proof["leads"], leads, strict=True)
            ),
        )
    if wrong or missed or details.get("wrong_leads") or details.get("missed_leads"):
        verdict = "stop"
    elif len(real) < 3 or not controls:
        verdict = "insufficient"
    else:
        verdict = "review"
    return dict(
        plan=plan["id"],
        batch=stamp([observed, records] if policy is None else [observed, records, policy]),
        labels=stamp(expected if policy is None else [expected, expected_leads]),
        positives=len(real),
        controls=controls,
        **details,
        wrong=wrong,
        missed=missed,
        verdict=verdict,
    )


def command(raw):
    """Run an explicit local experiment. No writes, grants, model or network."""
    require(len(raw) <= 4_000_000, "核对材料过大")
    try:
        data = json.loads(raw.decode())
        require(type(data) is dict, "无效的实验")
        op = data.pop("op")
        a, b = data.pop("observed"), data.pop("records")
        if op == "discover":
            require(set(data) <= {"parent"}, "学习阶段不能提供判据")
            parent = data.get("parent")
            plan = discover(a, b, parent)
            return dict(
                plan=plan,
                source_columns=len(parent["rules"]) if parent else None,
                target_columns=len(plan["rules"]),
            )
        require(op in ("audit", "evaluate", "challenge", "evaluate-challenge"), "未知实验类型")
        plan = data.pop("plan")
        policy = None
        if op in ("challenge", "evaluate-challenge"):
            policy = dict(anchor=data.pop("anchor"), unique=data.pop("unique", []))
        evaluate = op in ("evaluate", "evaluate-challenge")
        leads = data.pop("expected_leads", None) if op == "evaluate-challenge" else None
        require(set(data) == ({"expected"} if evaluate else set()), "实验字段不符")
        proof = isolated(plan, a, b, policy)
        if policy is not None and not evaluate:
            require(stamp(proof) == stamp(check(plan, a, b, policy)), "证据与复核结果不符")
        reply = dict(proof=proof)
        if policy is not None and proof["conflicts"]:
            reply["review"] = "证据冲突或标识不唯一。请先检查原件，不自动继承结论。"
        elif proof["conflicts"]:
            reply["review"] = "出现重复证据。保留冲突组，另查原始记录或独立标识，不能按顺序选取。"
        if evaluate:
            reply["assessment"] = assess(plan, a, b, proof, data["expected"], policy, leads)
        return reply
    except (
        UnicodeError,
        json.JSONDecodeError,
        RecursionError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        OverflowError,
    ):
        raise ValueError("实验格式无效，检查两组材料和冻结方案") from None
