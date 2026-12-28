"""Discover reproducible checks on ordered numeric observations. No project code is loaded."""

import argparse
import csv
import hashlib
import io
import json
import math
import subprocess
import sys
from itertools import combinations
from pathlib import Path
from statistics import fmean
from tempfile import TemporaryDirectory

from nivri.series_challenge import alternatives, coupled, emit

LIMIT = 256 * 1024


def table(data, minimum, *, delimiter=","):
    if len(data) > LIMIT:
        raise ValueError("CSV too large")
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=delimiter, strict=True)
    names = next(rows, [])
    if not 2 <= len(names) <= 16 or len(set(names)) != len(names) or not all(x.strip() for x in names):
        raise ValueError("Expected 2 to 16 distinct columns")
    result = []
    for row in rows:
        if len(row) != len(names) or len(result) >= 256:
            raise ValueError("Invalid row width or too many rows")
        values = [None if not result and x.strip().lower() == "nan" else float(x) for x in row]
        if any(v is not None and not abs(v) <= 1e8 for v in values):
            raise ValueError("Outside numeric range")
        result.append(values)
    if len(result) < minimum:
        raise ValueError("Not enough rows")
    return names, result


def close(a, b):
    return math.isclose(a, b, abs_tol=1e-8, rel_tol=1e-9)


def features(rows, target):
    for i in range(len(rows[0])):
        if i != target:
            col = [r[i] for r in rows[2:]]
            yield f"r[{i}]", col
            yield f"(r[{i}]==0)", [int(x == 0) for x in col]
        if rows[0][i] is not None:
            yield f"p[{i}]", [p[i] for p in rows[1:-1]]


def fit(rows, target, contrast, *, structured=False):
    # Screen cheap explanations on a prefix. Keep the tail separate for refutation.
    y = [r[target] for r in rows[2:]]
    n = len(y) * 2 // 3
    avg = fmean(y[:n])
    if all(close(v, avg) for v in y[:n]):
        return

    def center(values):
        m = fmean(values[:n])
        return [v - m for v in values[:n]]

    def dot(a, b):
        return math.fsum(x * z for x, z in zip(a, b, strict=True))

    counter = dict(features(contrast, target)) if contrast else {}
    dy = center(y)
    options = []
    for name, values in features(rows, target):
        x = center(values)
        norm = dot(x, x)
        if norm > 1e-14:
            options.append((name, values, x, norm, dot(dy, x)))
    for size in (1, 2):
        for terms in combinations(options, size):
            _, _, x, a, b = terms[0]
            if size == 1:
                weights = [b / a]
            else:
                _, _, z, c, d = terms[1]
                cross = dot(x, z)
                det = a * c - cross * cross
                if det <= 1e-10 * a * c:
                    continue
                weights = [(b * c - d * cross) / det, (a * d - b * cross) / det]
            if any(not 1e-10 <= abs(w) <= 1e8 for w in weights):
                continue
            parts = list(zip(weights, terms, strict=True))
            intercept = avg - sum(w * fmean(t[1][:n]) for w, t in parts)

            def predict(i):
                return intercept + sum(w * t[1][i] for w, t in parts)

            first = next((i for i, v in enumerate(y) if not close(predict(i), v)), None)
            if first is not None and first < n:
                continue
            phase = "prefix check"
            if first is None and contrast:
                phase = "counterexample"
                first = next(
                    (
                        i
                        for i, row in enumerate(contrast[2:])
                        if not close(
                            intercept + sum(w * counter[t[0]][i] for w, t in parts), row[target]
                        )
                    ),
                    None,
                )
            expression = repr(intercept) + " + (" + " + ".join(f"{w!r}*{t[0]}" for w, t in parts) + ")"
            yield dict(
                column=target,
                expression=expression,
                **(
                    {
                        "formula": dict(
                            column=target, offset=intercept, terms=[[t[0], w] for w, t in parts]
                        )
                    }
                    if structured
                    else {}
                ),
                refuted_by=phase if first is not None else None,
                first_bad_row=None if first is None else first + 4,
                baseline_misses=sum(not close(v, avg) for v in y[n:]),
            )


def discover(rows, contrast, *, structured=False):
    rules = []
    rejected = []
    for target in range(len(rows[0])):
        for rule in fit(rows, target, contrast, structured=structured):
            if rule["first_bad_row"] is not None:
                rejected.append(rule)
            elif rule["baseline_misses"]:
                rules.append(rule)
                break
    return sorted(rules, key=lambda r: -r["baseline_misses"]), rejected


def compile_checks(rules, laws=()):
    # Expressions originate entirely in fit(), using numeric indices and finite floats.
    lines = ["import json, math, sys", "def check(k,p,r):", "    errors=[]"]
    for rule in rules:
        i = rule["column"]
        lines.extend(
            [
                f"    if not math.isclose(r[{i}], {rule['expression']}, abs_tol=1e-8, rel_tol=1e-9):",
                f"        errors.append({i})",
            ]
        )
    lines.extend(emit(laws))
    lines.extend(
        [
            "    return errors",
            "rows=json.load(sys.stdin)",
            "print(json.dumps([check(i,rows[i-1],rows[i]) for i in range(1,len(rows))]))",
        ]
    )
    return "\n".join(lines) + "\n"


def run(source, rows):
    with TemporaryDirectory() as tmp:
        process = subprocess.run(
            [sys.executable, "-I", "-B", "-S", "-c", source],
            cwd=tmp,
            env={},
            input=json.dumps(rows).encode(),
            capture_output=True,
            timeout=4,
            check=True,
        )
    return json.loads(process.stdout)


def investigate(development, trial, *, counterexample=None):
    names, train = table(development, 16)
    seen = set(map(tuple, train))

    def fresh(data):
        other, rows = table(data, 6)
        if names != other or any(
            (x is None) != (y is None) for x, y in zip(train[0], rows[0], strict=True)
        ):
            raise ValueError("Schema or initialization changed")
        if seen.intersection(map(tuple, rows)):
            raise ValueError("Overlapping observations")
        seen.update(map(tuple, rows))
        return rows

    contrast = fresh(counterexample) if counterexample is not None else None
    rules, rejected = discover(train, contrast)
    source = compile_checks(rules)
    targets = [rule["column"] for rule in rules]
    labels, misses = coupled(train, targets, lambda cases: run(source, cases))
    repairs = alternatives(train, misses, contrast)
    remaining = misses
    parent = hashlib.sha256(source.encode()).hexdigest()
    if repairs:
        candidate = compile_checks(rules, repairs)
        _, after = coupled(train, targets, lambda cases: run(candidate, cases))
        if len(after) < len(misses) and all(m in misses for m in after):
            source, remaining = candidate, after
        else:
            repairs = []

    report = dict(
        columns=names,
        challenge=dict(
            parent=parent,
            scope="single observation",
            count=len(labels),
            missed_before=len(misses),
            missed_after=len(remaining),
            before=misses,
            unresolved=remaining,
            repairs=repairs,
        ),
        rules=rules,
        rejected=rejected,
        tool=source,
        version=hashlib.sha256(source.encode()).hexdigest(),
        inputs=[hashlib.sha256(x).hexdigest() for x in (development, trial)],
        decision="quiet",
        mutations=0,
        failures=[],
    )
    if contrast:
        report["counterexample"] = hashlib.sha256(counterexample).hexdigest()
    test = fresh(trial)
    if not rules:
        return report
    if any(run(source, train)) or (contrast and any(run(source, contrast))):
        report.update(decision="stop", reason="development replay")
        return report
    probes = []
    for rule in rules:
        changed = train[-1].copy()
        changed[rule["column"]] += 1
        probes.extend([*train[-6:-1], changed])
    results = run(source, probes)[4::6]
    report["mutations"] = sum(
        rule["column"] in errors for rule, errors in zip(rules, results, strict=True)
    )
    if report["mutations"] != len(rules):
        report.update(decision="stop", reason="missed mutation")
        return report
    report["failures"] = [
        dict(row=i, columns=errors) for i, errors in enumerate(run(source, test), 3) if errors
    ]
    report["decision"] = "stop" if report["failures"] else "review"
    return report


def main():
    parser = argparse.ArgumentParser(
        description="从一份数值表推导检查，再用独立表反证。输出仅供本机复核。"
    )
    parser.add_argument("development", type=Path)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--counterexample", type=Path)
    args = parser.parse_args()

    def read(path):
        if not path.is_file():
            raise ValueError("Expected a local file")
        with path.open("rb") as f:
            return f.read(LIMIT + 1)

    try:
        result = investigate(
            read(args.development),
            read(args.trial),
            counterexample=read(args.counterexample) if args.counterexample else None,
        )
    except (OSError, ValueError, csv.Error, subprocess.SubprocessError):
        parser.error("未能完成，检查本机数值表、初始化、独立性和运行限制。")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
