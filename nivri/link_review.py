"""Out-of-process evidence linkage and independent scoring. This cannot grant approval."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from .link_lab import check, discover, stamp
from .store import require


def isolated(plan, observed, records):
    """Send the frozen program and two unordered collections, never the answer key."""
    data = json.dumps(dict(plan=plan, observed=observed, records=records), ensure_ascii=False).encode()
    require(len(data) <= 4_000_000, "核对材料过大")
    worker = Path(__file__).resolve().with_name("link_lab.py")
    with TemporaryDirectory() as d:
        try:
            run = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-X", "utf8", str(worker)],
                cwd=d,
                input=data,
                capture_output=True,
                timeout=15,
                check=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError("未能独立核对，检查材料、训练集重合或执行限制") from exc
    return json.loads(run.stdout)


def assess(plan, observed, records, proof, expected):
    """Only count externally labelled matches and abstentions. Any error stops use."""
    require(
        type(expected) is list
        and len(expected) == len(observed)
        and all(j is None or type(j) is int and 0 <= j < len(records) for j in expected),
        "判据须逐条列出唯一目标或无可用目标",
    )
    real = [j for j in expected if j is not None]
    require(len(real) == len(set(real)), "不能指定多个来源共用同一目标")
    require(stamp(proof) == stamp(check(plan, observed, records)), "实验结果与冻结输入不一致")
    wrong = sum(
        actual is not None and actual != truth for actual, truth in zip(proof["links"], expected)
    )
    missed = sum(
        actual is None and truth is not None for actual, truth in zip(proof["links"], expected)
    )
    if wrong or missed:
        verdict = "stop"
    elif len(real) < 3 or len(real) == len(expected):
        verdict = "insufficient"
    else:
        verdict = "review"
    return dict(
        plan=plan["id"],
        batch=stamp([observed, records]),
        labels=stamp(expected),
        positives=len(real),
        controls=len(expected) - len(real),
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
        require(op in ("audit", "evaluate"), "未知实验类型")
        plan = data.pop("plan")
        require(set(data) == ({"expected"} if op == "evaluate" else set()), "实验字段不符")
        proof = isolated(plan, a, b)
        reply = dict(proof=proof)
        if proof["conflicts"]:
            reply["review"] = "出现重复证据。保留冲突组，另查原始记录或独立标识，不能按顺序选取。"
        if op == "evaluate":
            reply["assessment"] = assess(plan, a, b, proof, data["expected"])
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
