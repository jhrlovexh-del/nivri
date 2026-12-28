"""Bounded offline expression search over executed package paths."""

import argparse
import ast
import base64
from pathlib import Path

from . import backport, checkpoint, engineering, intake, investigate, lineage
from . import workshop as w
from .store import require


def trace(raw, api, inputs):
    entry = investigate.index(raw)[api]
    origin = [entry["path"], entry["line"], entry.get("implementation", api).split(".")[-1]]
    data = w.execute(
        investigate.ORACLE,
        [[base64.b64encode(raw).decode()], *api.rsplit(".", 1), inputs, 1, "package", origin],
    )
    actual = data.get("actual", {})
    require(len(actual.get("results", [])) == len(inputs) and actual.get("hits"), "missing trace")
    return actual


def mutations(test):
    if isinstance(test, ast.BoolOp):
        for i in range(len(test.values)):
            rest = test.values[:i] + test.values[i + 1 :]
            yield rest[0] if len(rest) == 1 else ast.BoolOp(op=test.op, values=rest)
        yield ast.BoolOp(op=ast.Or() if isinstance(test.op, ast.And) else ast.And(), values=test.values)
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        for a, b in [
            (ast.Lt, ast.LtE),
            (ast.Gt, ast.GtE),
            (ast.Eq, ast.NotEq),
            (ast.In, ast.NotIn),
            (ast.Is, ast.IsNot),
        ]:
            if type(test.ops[0]) in (a, b):
                yield ast.Compare(
                    left=test.left,
                    ops=[b() if isinstance(test.ops[0], a) else a()],
                    comparators=test.comparators,
                )
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        yield test.operand


def candidates(raw, bad, good):
    hits = set(map(tuple, bad["hits"]))
    other = set(map(tuple, good["hits"]))
    files = dict(lineage.sources(raw))
    options = []
    for path, name in sorted({(p, k) for p, k, _ in hits}):
        if path not in files or not path.endswith(".py"):
            continue
        source = files[path]
        for fn in ast.walk(ast.parse(source)):
            if not isinstance(fn, ast.FunctionDef) or fn.name != name:
                continue
            for n in ast.walk(fn):
                if not isinstance(n, (ast.If, ast.IfExp, ast.comprehension)):
                    continue
                for test in n.ifs if isinstance(n, ast.comprehension) else [n.test]:
                    loc = (path, name, test.lineno)
                    if loc not in hits:
                        continue
                    region = {
                        (path, name, line)
                        for line in range(
                            test.lineno, getattr(n, "end_lineno", None) or test.end_lineno + 1
                        )
                    }
                    priority = (not bool(region & (hits ^ other)), loc in other)
                    for rank, t in enumerate(mutations(test)):
                        code = ast.unparse(t)
                        lines = source.splitlines(keepends=True)
                        first, last = test.lineno - 1, test.end_lineno - 1
                        start = lines[first].encode()[: test.col_offset].decode()
                        end = lines[last].encode()[test.end_col_offset :].decode()
                        updated = "".join(lines[:first] + [start + code + end] + lines[last + 1 :])
                        options.append((priority, rank, path, test.lineno, fn, updated))
    for _, _, path, line, fn, updated in sorted(options, key=lambda x: x[:4]):
        yield path, line, fn, updated


def run(folder, history_file, seal):
    root = folder.parent
    plan = w.load(root / "plan.json")
    history = lineage.load(history_file)
    raw = investigate.wheel(root / "current.whl")
    result = w.load(folder / "discovery.json")
    frozen = w.load(folder / "freeze.json")
    require(
        w.digest(frozen) == seal
        and frozen["plan"] == w.digest(plan)
        and frozen["discovery"] == w.digest(result)
        and plan["history"] == w.digest(history)
        and intake.sha(raw) == plan["release"]["asset"]["sha256"],
        "changed inputs",
    )
    require(
        w.load(folder / "outcome.json").get("reason") == "visible checks failed"
        and "evidence" in result,
        "requires failed draft and separate locator",
    )
    out = folder / "dependency"
    out.mkdir(exist_ok=True)
    protocol = dict(
        parent=seal,
        engine=checkpoint.engine(),
        limit=12,
        model_calls=0,
        network=False,
        criterion="All public controls and failures, then one sealed panel and reversible application",
        method="prioritize branch differences; remove terms, exchange logical operators or adjust comparisons",
    )
    if (out / "protocol.json").exists():
        previous = w.load(out / "protocol.json")
        require(previous == dict(protocol, engine=previous["engine"]), "changed search contract")
        protocol = previous
    engineering.record(out, "protocol.json", protocol)
    if (out / "outcome.json").exists() and w.load(out / "outcome.json")["state"] != "no supported edit":
        return w.load(out / "outcome.json")
    journal = out / "search.jsonl"
    with checkpoint.study(journal, checkpoint.checksum(journal) if journal.exists() else None):
        chosen, partial = search(root, out, raw, history, result, plan, protocol)
    if not chosen:
        engineering.record(out, "outcome.json", dict(state="no supported edit"))
        out = out / "composition"
        out.mkdir(exist_ok=True)
        prior = out / "protocol.json"
        engine = (
            w.load(prior)["engine"]
            if prior.exists() and (out / "draft.json").exists()
            else checkpoint.engine()
        )
        engineering.record(
            out,
            "protocol.json",
            dict(
                engine=engine,
                limit=1,
                parent=checkpoint.checksum(journal),
                method="merge complementary improvements without visible regressions",
                seal=seal,
            ),
        )
        if (out / "outcome.json").exists():
            return w.load(out / "outcome.json")
        engineering.stop(root)
        chosen = compose(raw, result, partial, out)
        if chosen and not (out / "judgment.json").exists():
            engineering.record(
                out,
                "validation.json",
                dict(engine=checkpoint.engine(), patch=intake.sha(chosen[2].encode())),
            )
    outcome = dict(state="no supported edit")
    if chosen:
        changed, path, diff = chosen
        engineering.record(out, "draft.json", dict(attempts=[dict(diff=diff)]))
        engineering.stop(root)
        reserved = w.load(folder / "reserved.json")
        require(w.digest(reserved) == frozen["reserved"], "changed panel")
        judgment = engineering.accept(out, raw, changed, dict(result, path=path), reserved)
        engineering.record(out, "judgment.json", judgment)
        outcome = dict(state="unverified", path=path)
        if judgment["passed"]:
            patch = out / "project.patch"
            if not patch.exists():
                with patch.open("xb") as f:
                    f.write(diff.encode())
            require(checkpoint.checksum(patch) == judgment["patch"], "changed patch")
            outcome.update(state="pending review", patch=judgment["patch"])
    engineering.record(out, "outcome.json", outcome)
    return outcome


def search(root, out, raw, history, result, plan, protocol):
    api = result["api"]
    bad = trace(raw, api, [result["failure"]["input"]])
    good = trace(raw, api, [r["input"] for r in result["controls"] if not r["matches"]])
    engineering.record(out, "trace.json", dict(failure=bad, normal=good))
    rows = result["evidence"]["observations"]
    values = [r["input"] for r in rows]
    expected = [dict(value=r["expected"]) for r in rows]
    require(
        backport.measure(raw, dict(api=api), values) == [r["before"] for r in rows], "changed behavior"
    )
    partial = []
    failures = {i for i, r in enumerate(rows) if r["before"] != expected[i]}
    seen = set()
    attempts = []
    for path, line, fn, updated in candidates(raw, bad, good):
        engineering.stop(root)
        if len(attempts) >= protocol["limit"]:
            break
        if updated in seen:
            continue
        seen.add(updated)
        try:
            lineage.check(history, plan["release"]["project"], raw, fn)
            changed, diff = backport.rewrite(raw, path, dict(lineage.sources(raw))[path], updated)
        except (SyntaxError, ValueError):
            continue
        answers = backport.measure(changed, dict(api=api), values)
        attempts.append(
            dict(path=path, line=line, function=fn.name, diff=diff, passed=answers == expected)
        )
        if len(answers) == len(expected):
            missed = {i for i, v in enumerate(answers) if v != expected[i]}
            if missed and missed < failures:
                partial.append((path, line, fn, updated, missed))
        if answers == expected:
            engineering.record(out, "search.json", attempts)
            return (changed, path, diff), partial
    engineering.record(out, "search.json", attempts)
    return None, partial


def merge_terms(source, line, left, right):
    def terms(text):
        nodes = [n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.BoolOp) and n.lineno == line]
        if len(nodes) == 1:
            return nodes[0]

    base, a, b = map(terms, [source, left, right])
    if not base or not a or not b or any(type(x.op) is not type(base.op) for x in [a, b]):
        return
    original = [ast.dump(v) for v in base.values]
    keep = set(original)
    for node in [a, b]:
        changed = [ast.dump(v) for v in node.values]
        if len(changed) != len(original) - 1 or [x for x in original if x in changed] != changed:
            return
        keep.intersection_update(changed)
    values = [v for v in base.values if ast.dump(v) in keep]
    if not values or len(values) != len(original) - 2:
        return
    expr = values[0] if len(values) == 1 else ast.BoolOp(op=base.op, values=values)
    lines = source.splitlines(keepends=True)
    start = lines[line - 1].encode()[: base.col_offset].decode()
    end = lines[base.end_lineno - 1].encode()[base.end_col_offset :].decode()
    return "".join(lines[: line - 1] + [start + ast.unparse(expr) + end] + lines[base.end_lineno :])


def compose(raw, result, partial, out):
    from itertools import combinations

    rows = result["evidence"]["observations"]
    for (path, line, fn, left, a), (other, num, _, right, b) in combinations(partial, 2):
        if (path, line) != (other, num) or a & b:
            continue
        source = dict(lineage.sources(raw))[path]
        merged = merge_terms(source, line, left, right)
        if not merged:
            continue
        changed, diff = backport.rewrite(raw, path, source, merged)
        answers = backport.measure(changed, dict(api=result["api"]), [r["input"] for r in rows])
        passed = answers == [dict(value=r["expected"]) for r in rows]
        engineering.record(
            out,
            "public.json",
            dict(
                path=path,
                line=line,
                function=fn.name,
                remaining=[sorted(a), sorted(b)],
                diff=diff,
                answers=answers,
                passed=passed,
            ),
        )
        if passed:
            return changed, path, diff
        break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--seal", required=True)
    args = parser.parse_args()
    print(w.pack(run(args.folder, args.history, args.seal)))
