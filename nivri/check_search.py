"""Trusted side of counterexample selection. Only numeric cases go to the interpreter."""

import hashlib
import json
import os
import random
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from . import blind_cases as bc
from . import check_program as cp
from .store import digest, encode, integer, require

WORKER = Path(cp.__file__).resolve()
REL = (">", ">=", "<", "<=")
LABEL = ("不成立", "成立", "证据不足")
SIZE = 96
VERSION = "paired-induction/1"
BAD = "数量范围、比较符或两种核算不一致，停止生成检查。"


def engine():
    return digest(
        [VERSION]
        + [hashlib.sha256(Path(f).read_bytes()).hexdigest() for f in (__file__, WORKER, bc.__file__)]
    )


def isolate(request):
    encoded = encode(request).encode()
    require(len(encoded) <= 65536, "隔离核对的输入过大。")
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    try:
        with TemporaryDirectory() as folder:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-S", str(WORKER)],
                input=encoded,
                env=env,
                cwd=folder,
                capture_output=True,
                check=True,
                timeout=4,
                close_fds=True,
            )
            require(len(proc.stdout) <= 16000, "核对结果过长。")
            return json.loads(proc.stdout)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("隔离核对超时。沿用原方法。") from exc
    except (ValueError, OSError, subprocess.SubprocessError, RecursionError) as exc:
        raise ValueError("无法重建本机检查。沿用原方法。") from exc


def shape(i, a, b, c, j, cutoff):
    return dict(kind=i, a=a, b=b, c=c, op=REL[j], cutoff=cutoff)


def checked(x):
    i, a, b, c = (
        integer(x[k], 0, n) for k, n in zip(("kind", "a", "b", "c"), (5, 4096, 4096, 4096), strict=True)
    )
    require(
        a > 0
        and x["op"] in REL
        and (x["cutoff"] is None or type(x["cutoff"]) is int and 0 <= x["cutoff"] <= 16384)
        and (i not in (0, 3, 4) or b <= a)
        and (i != 1 or b >= a)
        and (i != 3 or b + c <= a),
        BAD,
    )
    answer = bc.reference(x)
    require(bc.solve(x) == answer, BAD)
    return [
        i,
        a,
        b,
        c,
        REL.index(x["op"]),
        x["cutoff"],
        int(answer["amount"]),
        LABEL.index(answer["decision"]),
    ]


def draw(rng, kind, used, lo, hi):
    for _ in range(80):
        a = rng.randint(lo, hi)
        b = (
            a + rng.randint(2, 100)
            if kind == 1
            else rng.randrange(2)
            if kind == 2
            else rng.randint(1, a // 2)
        )
        c = rng.randint(1, (a - b) // 2 if kind == 3 else 15) if kind in (1, 3, 5) else 0
        case = shape(kind, a, b, c, 0, None)
        core = bc.identity(case)
        if core not in used:
            used.add(core)
            return case
    raise ValueError("没有足够的未见数据。")


def probes(rows, used, seed):
    rng = random.Random(seed)
    unlabelled = [draw(rng, i, used, 110, 460) for i in range(6) for _ in range(14)]
    pool = [[v[k] for k in ("kind", "a", "b", "c")] for v in unlabelled]
    first = isolate(dict(op="fit", rows=rows, pool=pool))
    extra = []
    require(len(first["ask"]) <= cp.LIMIT, BAD)
    for task, kind, j in first["ask"]:
        if task == "value":
            case = unlabelled[integer(j, 0, len(unlabelled) - 1)]
            require(kind == case["kind"], BAD)
        else:
            # Change only the predicate for the same already labelled value.
            # These counterexamples do not count as fresh validation.
            known = next(r for r in rows if r[6] > 0)
            require(task == "unknown" or (task == "boundary" and j in (-1, 0, 1)), BAD)
            case = shape(*known[:4], integer(kind, 0, 3), None if task == "unknown" else known[6] + j)
        extra.append(checked(case))
    return first, extra


def learn(cases, excluded, source):
    rows = [checked(c) for c in cases]
    require(len(rows) == 12 and len({bc.identity(c) for c in cases}) == len(rows), BAD)
    used = set(excluded) | {bc.identity(c) for c in cases}
    first, extra = probes(rows, used, digest([source, "probe"]))
    last = isolate(dict(op="fit", rows=rows + extra, pool=[])) if extra else first
    if last["state"] == "unique":
        cp.validate_program(last["program"])
        require(last["counts"] == [1] * 11, BAD)
    else:
        require(last["program"] is None, BAD)
    return dict(
        version=VERSION,
        source=source,
        engine=engine(),
        observations=digest(rows),
        before=first["counts"],
        questions=first["ask"],
        examples=extra,
        after=last["counts"],
        state=last["state"],
        program=last["program"],
        target=SIZE,
        max_probes=cp.LIMIT,
    )


def unseen(seed, excluded):
    rng = random.Random(seed)
    used = set(excluded)
    cases = []
    for kind in range(6):
        for op in range(4):
            for gap in (-1, 0, 1, None):
                trial = draw(rng, kind, used, 510, 1760)
                trial["op"] = REL[op]
                if gap is not None:
                    # Use the separate enumerator, never the inferred program, to locate equality.
                    trial["cutoff"] = int(bc.reference(trial)["amount"]) + gap
                cases.append(trial)
    rng.shuffle(cases)
    return cases


def judge(lock, sealed, seed, excluded):
    require(
        digest(lock) == sealed
        and lock["engine"] == engine()
        and lock["state"] == "unique"
        and lock["version"] == VERSION
        and lock["target"] == SIZE,
        BAD,
    )
    cp.validate_program(lock["program"])
    used = set(excluded)
    for row in lock["examples"]:
        used.add(bc.identity(shape(*row[:6])))
    tests = unseen(seed, used)
    inputs = [
        [c[k] for k in ("kind", "a", "b", "c")] + [REL.index(c["op"]), c["cutoff"]] for c in tests
    ]
    require(len(inputs) == SIZE and len({bc.identity(c) for c in tests} - used) == SIZE, BAD)
    answers = isolate(dict(op="run", program=lock["program"], rows=inputs))
    require(len(answers) == SIZE, BAD)
    grades = [checked(x)[6:] for x in tests]
    failures = [
        i
        for i, (reply, key) in enumerate(zip(answers, grades, strict=True))
        if digest(reply) != digest(key)
    ]
    return dict(
        seed=seed,
        questions=digest(inputs),
        answers=digest(answers),
        reference=digest(grades),
        total=SIZE,
        failed=failures,
        passed=not failures,
        calls=0,
    )
