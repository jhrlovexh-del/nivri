"""Refine a rejected Boolean simplification using predicates from the same function."""

import argparse
import ast
import secrets
from pathlib import Path

from . import backport, checkpoint, engineering, intake, investigate, lineage
from . import workshop as w
from .store import require


def donors(fn, target):
    # Reuse adjacent short-circuit checks as a unit, retaining bounds checks.
    seen = set()
    for n in ast.walk(fn):
        if not isinstance(n, ast.If) or n.test is target:
            continue
        test = n.test
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            groups = [test.values[i : i + 2] for i in range(len(test.values) - 1)] + [test.values]
        else:
            groups = [[test]]
        for group in groups:
            expression = " and ".join(ast.unparse(v) for v in group)
            if expression in seen or any(
                isinstance(k, (ast.Call, ast.NamedExpr, ast.Await)) for v in group for k in ast.walk(v)
            ):
                continue
            seen.add(expression)
            yield expression


def edits(source, fn, test, reduced):
    stay = [v for v in test.values if ast.dump(v) == ast.dump(reduced)]
    if len(stay) != 1 or not isinstance(test.op, ast.And):
        return
    saved = ast.get_source_segment(source, stay[0])
    removed = " and ".join(ast.get_source_segment(source, v) for v in test.values if v not in stay)
    lines = source.splitlines(keepends=True)
    prefix = lines[test.lineno - 1].encode()[: test.col_offset].decode()
    suffix = lines[test.end_lineno - 1].encode()[test.end_col_offset :].decode()
    for donor in donors(fn, test):
        for positive in [False, True]:
            guard = (" " if positive else "not ") + f"({donor})"
            update = f"{saved} and ({guard.strip()} or ({removed}))"
            yield (
                donor,
                "".join(
                    lines[: test.lineno - 1] + [prefix + update + suffix] + lines[test.end_lineno :]
                ),
            )


def controls(raw, api, rows):
    return backport.measure(raw, dict(api=api), rows)


def reserve(out, raw, result, normal):
    if not (out / "reserved.json").exists():
        public = result["evidence"]["observations"]
        failed = [r for r in public if r["before"] != dict(value=r["expected"])]
        panel = []
        for i in range(40):
            left, right = secrets.token_hex(4), secrets.token_hex(4)
            if i % 2:
                value = secrets.choice(normal)
                panel.append((left + value + right, None))
            else:
                failure = secrets.choice(failed)
                panel.append((left + failure["input"] + right, left + failure["expected"] + right))
        values = [v for v, _ in panel]
        answers = controls(raw, result["api"], values)
        require(len(answers) == len(set(values)) == len(values), "incomplete panel")
        engineering.record(
            out,
            "reserved.json",
            dict(
                values=values,
                expected=[dict(value=y) if y is not None else a for (_, y), a in zip(panel, answers)],
            ),
        )
    return w.load(out / "reserved.json")


def run(folder, history_path, seal, normal):
    base = folder / "dependency/composition"
    out = base / "revision"
    root = folder.parent
    result = w.load(folder / "discovery.json")
    original = w.load(folder / "freeze.json")
    plan = w.load(root / "plan.json")
    raw = investigate.wheel(root / "current.whl")
    history = lineage.load(history_path)
    require(
        w.digest(original) == seal
        and w.digest(result) == original["discovery"]
        and w.digest(plan) == original["plan"]
        and intake.sha(raw) == plan["release"]["asset"]["sha256"]
        and w.digest(history) == plan["history"],
        "source changed",
    )
    rejected = w.load(base / "public.json")
    require(
        intake.sha(rejected["diff"].encode()) == checkpoint.checksum(base / "project.patch"),
        "changed proposal",
    )
    path, line = rejected["path"], rejected["line"]
    source = dict(lineage.sources(raw))[path]
    fn = next(
        n
        for n in ast.walk(ast.parse(source))
        if isinstance(n, ast.FunctionDef)
        and n.name == rejected["function"]
        and n.lineno <= line <= n.end_lineno
    )
    lineage.check(history, plan["release"]["project"], raw, fn)
    test = next(n.test for n in ast.walk(fn) if isinstance(n, ast.If) and n.test.lineno == line)
    plus = [v[1:].strip() for v in rejected["diff"].splitlines() if v.startswith("+ ")]
    require(len(plus) == 1, "requires a single conditional change")
    reduced = ast.parse(plus[0] + " pass").body[0].test
    require(
        2 <= len(normal) <= 20 and all(isinstance(x, str) and 0 < len(x) <= 64 for x in normal),
        "need public controls",
    )
    out.mkdir(exist_ok=True)
    engineering.stop(root)
    api = result["api"]
    baseline = controls(raw, api, normal)
    require(
        len(normal) == len(baseline) and all("value" in a for a in baseline), "unsupported controls"
    )
    original_change = source.replace(ast.get_source_segment(source, test), ast.unparse(reduced), 1)
    prior, diff = backport.rewrite(raw, path, source, original_change)
    require(diff == rejected["diff"], "cannot reproduce rejected edit")
    broken = controls(prior, api, normal)
    require(len(broken) == len(normal) and broken != baseline, "no confirmed regression")
    engineering.record(
        base,
        "rejected.json",
        dict(
            patch=checkpoint.checksum(base / "project.patch"),
            normal=normal,
            before=baseline,
            after=broken,
        ),
    )
    reserved = reserve(out, raw, result, normal)
    engineering.record(
        out,
        "protocol.json",
        dict(
            parent=seal,
            engine=checkpoint.engine(),
            limit=24,
            public=normal,
            normal=baseline,
            rejected=checkpoint.checksum(base / "rejected.json"),
            reserved=w.digest(reserved),
            criteria="original public contrasts, preserved controls, fresh blind inputs once, reverse apply",
        ),
    )
    if (out / "outcome.json").exists():
        return w.load(out / "outcome.json")
    journal = out / "revision.jsonl"
    with checkpoint.study(journal, checkpoint.checksum(journal) if journal.exists() else None):
        rows = result["evidence"]["observations"]
        values = [r["input"] for r in rows] + normal
        expected = [dict(value=r["expected"]) for r in rows] + baseline
        attempts = []
        for donor, update in edits(source, fn, test, reduced):
            engineering.stop(root)
            if len(attempts) >= 24:
                break
            changed, diff = backport.rewrite(raw, path, source, update)
            answers = controls(changed, api, values)
            attempts.append(dict(donor=donor, diff=diff, passed=answers == expected))
            if answers == expected:
                break
    engineering.record(out, "draft.json", dict(attempts=attempts))
    outcome = dict(state="unverified")
    if attempts and attempts[-1]["passed"]:
        engineering.stop(root)
        judgment = engineering.accept(out, raw, changed, dict(result, path=path), reserved)
        judgment["scope"] = "public span contract and preserved positive controls, randomized contexts"
        engineering.record(out, "judgment.json", judgment)
        if judgment["passed"]:
            patch = out / "project.patch"
            if not patch.exists():
                with patch.open("xb") as f:
                    f.write(diff.encode())
            require(checkpoint.checksum(patch) == judgment["patch"], "patch mismatch")
            outcome.update(state="pending review", patch=judgment["patch"], path=path)
    engineering.record(out, "outcome.json", outcome)
    return outcome


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--seal", required=True)
    parser.add_argument("--controls", type=Path, required=True)
    args = parser.parse_args()
    print(w.pack(run(args.folder, args.history, args.seal, w.load(args.controls))))
