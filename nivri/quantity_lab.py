"""One explicitly opened counting experiment. Outcomes never grant execution authority."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import quantity_program as arithmetic
from .store import digest, encode, integer, require

OPS = (
    "quantity_fit",
    "quantity_refine",
    "quantity_probe",
    "quantity_predict",
    "quantity_review",
    "quantity_stop",
)
KEY = "quantity"
WORKER = Path(arithmetic.__file__).resolve()
CLOSED = {"unexplained", "unchanged", "stopped", "regressed", "restored", "unsupported", "expired"}


def engine():
    return digest([hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(__file__), WORKER)])


class WorkerTimeout(ValueError):
    """The process deadline elapsed without a usable result."""


def _run(request):
    data = encode(request).encode()
    require(len(data) <= 16000, "输入过长")
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    try:
        with TemporaryDirectory() as folder:
            out = subprocess.run(
                [sys.executable, "-I", "-B", "-S", str(WORKER)],
                input=data,
                env=env,
                cwd=folder,
                capture_output=True,
                check=True,
                timeout=3,
                close_fds=True,
            )
        require(len(out.stdout) <= 16000, "返回过长")
        return json.loads(out.stdout)
    except subprocess.TimeoutExpired as exc:
        raise WorkerTimeout("本机计数超时，未取得结果。沿用原法。") from exc
    except (ValueError, OSError, subprocess.SubprocessError, RecursionError) as exc:
        raise ValueError("计数实验未完成，请检查模式、整数范围和重复行。沿用原法。") from exc


def _rows(rows, width, measure=False):
    try:
        arithmetic.validate(rows, width - 2, measure=measure)
    except ValueError as exc:
        raise ValueError(
            "输入 1 至 48 行不重复的非负整数，上限十亿。未选择计量模式时，B 和可选的 C 必须为正。"
        ) from exc
    return rows


def _put(s, **data):
    receipt = s.put(KEY, KEY, **data, checksum=digest(data))
    return {"id": receipt["id"], "state": data["state"]}


def _current(s):
    row = s.last(KEY, KEY)
    if not row:
        return None
    data = {k: v for k, v in row.items() if k not in ("checksum", "id", "key", "at")}
    if digest(data) != row.get("checksum") or data.get("engine") != engine():
        return {"id": row["id"], "state": "expired"}
    return row


def snapshot(s):
    row = _current(s)
    if not row:
        return None
    # Never return the unscored predictions. The owner can inspect earlier failures.
    keys = ("id", "state", "plan", "source", "model", "counts", "problem", "basis", "round", "last")
    view = {k: row[k] for k in keys if k in row}
    if row["state"] == "unsupported":
        view["cause"] = row.get("cause", "unknown")
    if row["state"] == "sealed":
        view["inputs"] = row["inputs"]
        view.pop("model", None)
    if _can_refine(row):
        view["missing"] = [r[:2] for r in row["rows"]]
    view["closed"] = row["state"] in CLOSED
    view["measure"] = row.get("measure", False)
    return view


def _can_refine(row):
    # A valid whole count was rejected by the reference. Divisibility cannot
    # disambiguate an externally declared limit or a missing complete unit.
    if row.get("measure"):
        return (
            row["state"] == "regressed"
            and row["model"]["width"] == 2
            and len(row["rows"]) >= 3
            and any(r[-1] is None for r in row["rows"])
            and any(r[-1] is not None for r in row["rows"])
        )
    return (
        row["state"] == "regressed"
        and row["model"]["width"] == 2
        and row["model"]["candidate"] == [["exact", "A", "B"], ""]
        and len(row["rows"]) >= 3
        and any(r[-1] is not None for r in row["rows"])
        and any(a % b == 0 and target is None for a, b, _, target in row["rows"])
    )


def _fit(s, rows, source, parent, measure=False):
    _rows(rows, 4, measure)
    require(len(rows) >= 3 and any(r[-1] is not None for r in rows), "至少三组不同输入和一组有效参考")
    model = _run(dict(learn=rows, measure=True) if measure else dict(learn=rows))
    require(
        type(model) is dict
        and model.get("state") in {"frozen", "ambiguous", "unexplained", "unchanged"},
        "计数程序未完成",
    )
    return _put(
        s,
        engine=engine(),
        state=model["state"],
        measure=measure,
        training=rows,
        source=source,
        model=model,
        parent=parent,
        round=0,
    )


def _predict(s, d, current):
    require(current["state"] in ("frozen", "reviewed"), "先归纳并区分现有解释")
    require(set(d) == {"op", "expected", "source", "inputs"}, "预测时不接收答案")
    measure = current.get("measure", False)
    rows = _rows(d["inputs"], 2, measure)
    source = integer(d["source"], 1)
    plan = current.get("plan", current["id"])
    past = s.by_id(KEY, plan)
    require(past is not None and past["state"] == "frozen", "需要原始实验")
    seen = {tuple(r[:-2]) for r in past["training"]}
    sources = {past["source"]}
    for e in s.get(KEY, KEY):
        if e.get("state") in ("sealed", "unsupported"):
            sources.add(e["source"])
            seen.update(map(tuple, e["inputs"]))
        if "training" in e:
            seen.update(tuple(r[:-2]) for r in e["training"])
            sources.add(e["source"])
    require(
        source not in sources and not {r[:2] for r in seen}.intersection(tuple(r[:2]) for r in rows),
        "材料编号或输入重复，不能算独立留出",
    )
    require(current["round"] < 8, "达到八批上限，请先停用并复盘")
    model = past["model"]
    require(past.get("measure", False) is measure, "实验模式已改变")
    require(len(rows[0]) == model["width"], "请保持归纳时的列数")
    cause = "worker"
    try:
        packet = dict(program=model["candidate"], inputs=rows)
        if measure:
            packet["measure"] = True
        predictions = _run(packet)
        require(type(predictions) is list and len(predictions) == len(rows), "预测行数无效")
        require(
            all(
                p is None or arithmetic.number(p) or (type(p) is int and p == arithmetic.INVALID)
                for p in predictions
            ),
            "预测值无效",
        )
        if arithmetic.INVALID in predictions:
            cause = "range"
            raise ValueError("越出适用范围")
    except ValueError as exc:
        return _put(
            s,
            engine=engine(),
            state="unsupported",
            cause="timeout" if isinstance(exc, WorkerTimeout) else cause,
            measure=measure,
            plan=plan,
            source=source,
            inputs=rows,
            last=current["id"],
        )
    return _put(
        s,
        engine=engine(),
        state="sealed",
        measure=measure,
        plan=plan,
        source=source,
        inputs=rows,
        predictions=predictions,
        round=current["round"] + 1,
        last=current["id"],
    )


def _review(s, d, current):
    require(
        current["state"] == "sealed" and set(d) == {"op", "expected", "rows", "basis", "checked"},
        "请先封存预测",
    )
    require(
        d["checked"] is True and d["basis"] in ("spec", "reader", "measurement"),
        "需单独核对原件、独立程序或实测读数",
    )
    measure = current.get("measure", False)
    rows = _rows(d["rows"], 4, measure)
    require([r[:-2] for r in rows] == current["inputs"], "核验行与封存输入或顺序不同")
    bad, old, miss, fix = [], 0, 0, 0
    for (*point, before, expected), now in zip(rows, current["predictions"], strict=True):
        old += before != expected
        if now != expected:
            bad.append([*point, before, now, expected])
            miss += before == expected
        elif before != expected:
            fix += 1
    counts = dict(total=len(rows), old=old, new=len(bad), introduced=miss, fixed=fix)
    plan = current["plan"]
    return _put(
        s,
        engine=engine(),
        state="regressed" if bad else "reviewed",
        measure=measure,
        plan=plan,
        source=current["source"],
        counts=counts,
        problem=bad[:1],
        rows=rows,
        model=s.by_id(KEY, plan)["model"],
        basis=d["basis"],
        last=current["id"],
        round=current["round"],
    )


def action(s, d):
    current = _current(s)
    expected = integer(d.get("expected"))
    require(expected == (current["id"] if current else 0), "实验已变化，请刷新")
    if d["op"] == "quantity_refine":
        require(
            current and _can_refine(current) and set(d) == {"op", "expected", "values"},
            "没有可补充的反例",
        )
        values = d["values"]
        require(type(values) is list and len(values) == len(current["rows"]), "请逐行补上独立条件")
        measure = current.get("measure", False)
        rows = [
            [a, b, integer(c, 0 if measure else 1), old, goal]
            for (a, b, old, goal), c in zip(current["rows"], values, strict=True)
        ]
        return _fit(s, rows, current["source"], expected, measure)
    if d["op"] == "quantity_fit":
        require(not current or current["state"] in CLOSED, "先核完或停用现有实验")
        measure = d.get("measure", False)
        require(
            type(measure) is bool and set(d) - {"measure"} == {"op", "expected", "source", "rows"},
            "只接收本机数字对照",
        )
        return _fit(s, d["rows"], integer(d["source"], 1), expected, measure)
    require(current and current["state"] not in CLOSED, "已停止，请沿用原法")
    if d["op"] == "quantity_stop":
        require(set(d) == {"op", "expected"}, "请确认当前实验")
        return _put(s, engine=engine(), state="stopped", last=expected)
    if d["op"] == "quantity_probe":
        require(
            current["state"] == "ambiguous" and set(d) == {"op", "expected", "rows"}, "没有待区分的解释"
        )
        measure = current.get("measure", False)
        rows = _rows(d["rows"], 4, measure)
        require(len(rows) == 1 and rows[0][:-2] == current["model"]["probe"][:-2], "只核对建议的输入")
        return _fit(s, current["training"] + rows, current["source"], expected, measure)
    if d["op"] == "quantity_predict":
        return _predict(s, d, current)
    require(d["op"] == "quantity_review", "未知实验步骤")
    return _review(s, d, current)


def on_restore(s):
    current = s.last(KEY, KEY)
    if current:
        _put(s, engine=engine(), state="restored", last=current["id"])
