"""Find a smallest changed input invalidating a claim about a local record. No real channels."""

import ast
import json
import shutil
import sqlite3
import sys
import tempfile
from collections import deque
from contextlib import closing
from itertools import combinations
from pathlib import Path


def shortest_origins(transitions):
    paths = {"draft": ()}
    pending = deque(paths)
    while pending:
        name = pending.popleft()
        for step in sorted(transitions[name]):
            if step in transitions and step not in paths:
                if len(paths) >= 8:
                    raise ValueError("状态过多")
                paths[step] = paths[name] + (step,)
                pending.append(step)
    if set(paths) != set(transitions):
        raise ValueError("存在不可达状态")
    return list(paths.values())


def contrast(rows):
    """Different outcomes with identical observed lines. No inference about unobserved code."""
    best = []
    for i, j in combinations(range(len(rows)), 2):
        a, b = rows[i], rows[j]
        if any(not r["passed"] or r["aborted"] for r in (a, b)):
            continue
        if (
            a["prefix"] != b["prefix"]
            or a["guard_trace"] != b["guard_trace"]
            or a["committed"] == b["committed"]
        ):
            continue
        left, right = a["input"], b["input"]
        delta = sorted(
            k
            for k in left.keys() | right.keys()
            if k not in left or k not in right or left[k] != right[k]
        )
        if not delta:
            raise ValueError("同一输入结果不稳定，先检查环境")
        best.append((len(delta), len(a["prefix"]), i, j, delta))
    if not best:
        return None
    _, _, i, j, fields = min(best)
    return dict(first=i, second=j, fields=fields)


def locations(code):
    fn = next(x for x in ast.parse(code).body if isinstance(x, ast.FunctionDef) and x.name == "action")
    (proof,) = [
        x
        for x in fn.body
        if isinstance(x, ast.Assign)
        and any(isinstance(y, ast.Name) and y.id == "proof" for y in x.targets)
    ]
    guard = next(
        x
        for x in fn.body
        if x.lineno > proof.lineno
        and isinstance(x, ast.Expr)
        and isinstance(x.value, ast.Call)
        and isinstance(x.value.func, ast.Name)
        and x.value.func.id == "require"
    )
    (put,) = [
        x
        for x in ast.walk(fn)
        if isinstance(x, ast.Call)
        and isinstance(x.func, ast.Attribute)
        and x.func.attr == "put"
        and any(isinstance(y, ast.Constant) and y.value == "channel_event" for y in x.args)
    ]
    if guard.end_lineno >= put.lineno:
        raise ValueError("重新核查调用边界")
    return proof.lineno, guard.end_lineno, put.lineno


def persisted(path, job):
    # Read committed state independently of the command's response and the in-transaction lookup.
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        return [
            (r[0], json.loads(r[1])["phase"])
            for r in conn.execute(
                "select id,payload from entries where kind='channel_event' and ref=? order by id",
                (str(job),),
            )
        ]


class Abort(Exception):
    pass


def investigate(base):
    from test_channels import event, fixture, run, start

    from nivri import channels
    from nivri.store import database, require

    lower, upper, write_line = locations(Path(channels.__file__).read_text("utf8"))
    db, project = fixture(base)
    with database(db) as s:
        _, job, _ = start(s, project, "muse")
        packet = run(s, dict(op="channel_draft", job=job))
        clock = s.now

    def message(phase, proof):
        data = event(packet, phase, **({"text": "synthetic"} if phase in ("done", "failed") else {}))
        return dict(data, proof=proof)

    def check(path, cmd):
        with database(path, now=clock) as s:
            baseline = s.conn.total_changes
            try:
                return run(s, dict(cmd, op="channel_check"))
            except ValueError:
                return {"state": "refused"}
            finally:
                require(s.conn.total_changes == baseline, "核查产生了额外写入")

    rows = []

    def perform(prefix, phase, invalid=False, abort=False):
        require(len(rows) < 128, "超过试验上限")
        copy = base / f"case{len(rows)}.sqlite3"
        shutil.copyfile(db, copy)
        with database(copy, now=clock) as s:
            for step in prefix:
                run(s, message(step, "synthetic-prefix-" + step))
        before = persisted(copy, job)
        cmd = message(phase, "200 OK" if invalid else "synthetic-receipt")
        preview = check(copy, cmd)
        trace = []

        def record(frame, what, arg):
            if frame.f_code is not channels.action.__code__:
                return None
            if what == "line":
                trace.append(frame.f_lineno)
            return record

        require(sys.gettrace() is None, "不能替换现有调试器")
        response = None
        outcome = "saved"
        try:
            with database(copy, now=clock) as s:
                sys.settrace(record)
                try:
                    response = run(s, cmd)
                finally:
                    sys.settrace(None)
                if abort:
                    raise Abort()
        except ValueError:
            outcome = "refused"
        except Abort:
            outcome = "rolled_back"
        after = persisted(copy, job)
        require(after[: len(before)] == before, "原始记录改变")
        kept = after != before
        require(kept == (outcome == "saved"), "调用与重新打开的结果不同")
        require((preview["state"] == "available") == bool(response), "预检与写入条件不一致")
        read = check(copy, cmd)
        if kept:
            require(after[len(before) :] == [(response["id"], phase)], "写入内容不符")
            require(read == dict(state="recorded", id=response["id"]), "读回与写入不一致")
        else:
            require(read == preview, "未提交的更改影响了读回")
        gate = [line for line in trace if lower <= line <= upper]
        rows.append(
            dict(
                prefix=list(prefix),
                input=cmd,
                phase=phase,
                valid_label=not invalid,
                guard_trace=gate,
                passed=bool(gate) and any(line > upper for line in trace),
                entered_write=write_line in trace,
                aborted=outcome == "rolled_back",
                committed=kept,
                preview=preview["state"],
                readback=read["state"],
            )
        )
        return kept

    phases = sorted(set().union(*channels.NEXT.values()))
    for prefix in shortest_origins(channels.NEXT):
        for phase in phases:
            if perform(prefix, phase):
                perform(prefix, phase, invalid=True)
                perform(prefix, phase, abort=True)
    pair = contrast(rows)
    for row in rows:
        del row["input"]
    require(pair and len(pair["fields"]) == 1, "没有找到单项变化的反例")
    require(
        any(r["aborted"] and r["entered_write"] and not r["committed"] for r in rows), "缺少回滚对照"
    )
    require(any(not r["passed"] and not r["committed"] for r in rows), "缺少无效凭据对照")
    return dict(guard=[lower, upper], write=write_line, witness=pair, cases=rows)


def block_external(event, args):
    if event in {
        "socket.connect",
        "socket.bind",
        "socket.getaddrinfo",
        "os.startfile",
        "os.system",
        "subprocess.Popen",
        "webbrowser.open",
    }:
        raise PermissionError(event)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    if not sys.flags.isolated or len(sys.argv) != 1:
        raise SystemExit("请在可信隔离副本使用 -I 运行，不接受输入文件")
    sys.addaudithook(block_external)
    sys.path[:0] = [str(root), str(root / "tests")]
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(investigate(Path(tmp)), sort_keys=True))
