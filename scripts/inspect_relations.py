"""Explicit offline audit of this checkout. Never accepts commands, paths or a repository URL."""

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from nivri.relation_plan import need, stamp, validate  # noqa: E402
from nivri.relations import rehearse  # noqa: E402

CLOCK = time.perf_counter_ns


def git(*args, stdin=None, codes=(0,)):
    env = {
        k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR", "ProgramFiles") if k in os.environ
    }
    env.update(
        GIT_NO_REPLACE_OBJECTS="1",
        GIT_NO_LAZY_FETCH="1",
        GIT_OPTIONAL_LOCKS="0",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="",
    )
    p = subprocess.run(
        ["git", "--no-pager", *args],
        input=stdin,
        cwd=ROOT,
        capture_output=True,
        timeout=12,
        encoding="utf8",
        env=env,
    )
    need(p.returncode in codes)
    return p.stdout.strip(), p.returncode


def revisions():
    source = (ROOT / "docs/integration.md").read_text("utf8")
    rows = re.findall(r"^\| (main|#\d+) \| `([a-f0-9]{40})`", source, re.M)
    ids = [v for _, v in rows] + [git("rev-parse", "HEAD")[0]]
    need(2 < len(ids) <= 128 and len(set(ids)) == len(ids))
    need([n for n, _ in rows] == ["main"] + ["#" + str(i) for i in range(1, len(rows))])
    need(git("rev-parse", "--is-shallow-repository")[0] == "false")
    return ids


def packet(nodes, edges, queries):
    ids = {s: i for i, s in enumerate(sorted(nodes))}
    return dict(
        size=len(ids),
        edges=sorted([[ids[a], ids[b]] for a, b in edges]),
        queries=[[ids[a], ids[b]] for a, b in queries],
    )


def history(queries):
    tips = sorted({node for pair in queries for node in pair})
    text = git("rev-list", "--max-count=2049", "--parents", "--stdin", stdin="\n".join(tips) + "\n")[0]
    rows = [line.split() for line in text.splitlines()]
    nodes = {row[0] for row in rows}
    edges = [(line[0], parent) for line in rows for parent in line[1:]]
    need(
        len(nodes) == len(rows) <= 2048 and nodes.issuperset(tips) and all(b in nodes for a, b in edges)
    )
    return packet(nodes, edges, queries)


def dependencies(scanner=None):
    # Consider explicit Python imports only. Imported source text is parsed, never evaluated.
    files = {p.stem: p for p in sorted((ROOT / "nivri").glob("*.py")) if p.stem != "__init__"}
    tests = {p.stem: p for p in sorted((ROOT / "tests").glob("test_*.py"))}
    mapping = {**files, **tests}
    need(len(mapping) == len(files) + len(tests) and not any(p.is_symlink() for p in mapping.values()))
    need(len(mapping) <= 2048)
    edges = set()
    statements = []
    for name, path in mapping.items():
        need(path.stat().st_size < 1_000_000)
        tree = ast.parse(path.read_text("utf-8-sig"))
        for node in scanner.matches(tree) if scanner else ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            statements.append([name, ast.dump(node, include_attributes=True)])
            refs = []
            if isinstance(node, ast.Import):
                refs = [t.name.split(".")[1] for t in node.names if t.name.startswith("nivri.")]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level == 1 and name in files:
                    refs = [base.split(".")[0]] if base else [t.name for t in node.names]
                elif base == "nivri":
                    refs = [t.name for t in node.names]
                elif base.startswith("nivri."):
                    refs = [base.split(".")[1]]
                elif base in tests and name in tests:
                    refs = [base]
            edges.update((name, t) for t in refs if t in mapping)
            need(len(edges) <= 16384)
    return mapping, tests, files, edges, stamp(statements)


def traverse(edges, queries):
    # Baseline with one dependency walk for each pair.
    index = {}
    for a, b in edges:
        index.setdefault(a, set()).add(b)
    out = []
    for a, b in queries:
        seen = set()
        stack = [a]
        while stack:
            node = stack.pop()
            if node not in seen:
                seen.add(node)
                stack.extend(index.get(node, ()))
        out.append(b in seen)
    return out


def analyze(task, method):
    start = CLOCK()
    need(method in ("baseline", "candidate", "oracle"))
    ids = revisions()
    if task == "imports":
        need(not git("status", "--porcelain", "--untracked-files=normal", "--", "nivri", "tests")[0])
        scanner = None
        if method == "candidate":
            from nivri.import_scan import derive

            scanner = derive()
        names, tests, files, edges, statements = dependencies(scanner)
        paths = git(
            "diff", "--no-ext-diff", "--no-renames", "--name-only", ids[-2], ids[-1], "--", "nivri"
        )[0]
        changed = sorted(
            {Path(p).stem for p in paths.splitlines() if p.endswith(".py") and Path(p).stem in files}
        )
        need(changed)
        need(len(changed) * len(tests) <= 4096)
        queries = [[a, b] for b in changed for a in sorted(tests)]
        validate(packet(names, edges, queries))
    else:
        if task == "pilot":
            ids = ids[:6]
        elif task == "held":
            ids = ids[5:-1]
        elif task == "rollback":
            pass
        else:
            need(task == "integration")
        queries = [[ids[-1] if task == "rollback" else new, old] for old, new in zip(ids, ids[1:])]
    stage = CLOCK()
    details = {}
    if task == "imports" and method == "candidate":
        # Keep ordinary query semantics. The experiment changes only the parser walk.
        fingerprint = stamp([scanner.describe(), statements, queries])
        prepared = CLOCK()
        answers = traverse(edges, queries)
        details = dict(program=fingerprint, traversals=len(queries), edges=len(edges))
    elif method == "candidate":
        data = history(queries)
        prepared = CLOCK()
        result = rehearse(data)
        answers = result["results"]
        details = dict(
            compute_ns=result["compute_ns"],
            program=result["program"],
            traversals=len(result["plan"]["steps"]),
            edges=len(data["edges"]),
        )
    elif task == "imports":
        prepared = stage
        if method == "oracle":
            # Transitive closure via independent bit masks, no candidate plan or output.
            mask = {k: 1 << i for i, k in enumerate(names)}
            reach = dict(mask)
            for a, b in edges:
                reach[a] |= mask[b]
            for mid in names:
                for a in names:
                    if reach[a] & mask[mid]:
                        reach[a] |= reach[mid]
            answers = [bool(reach[a] & mask[b]) for a, b in queries]
        else:
            answers = traverse(edges, queries)
    elif method == "oracle":
        prepared = stage
        answers = [git("merge-base", "--is-ancestor", b, a, codes=(0, 1))[1] == 0 for a, b in queries]
    else:
        prepared = stage
        answers = [git("merge-base", b, a, codes=(0, 1))[0] == b for a, b in queries]
    if task == "imports":
        details.update(
            import_digest=statements,
            edge_digest=stamp(sorted(edges)),
            scan_mode="derived" if scanner and scanner.fields is not None else "walk",
        )
    done = CLOCK()
    need(len(answers) == len(queries) and all(type(x) is bool for x in answers))
    return dict(
        task=task,
        method=method,
        revision=ids[-1],
        source=stamp(queries),
        queries=queries,
        answers=answers,
        load_ns=stage - start,
        prepare_ns=prepared - stage,
        execute_ns=done - prepared,
        **details,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=["pilot", "held", "integration", "rollback", "imports"])
    parser.add_argument("method", choices=["baseline", "candidate", "oracle"])
    args = parser.parse_args()
    print(json.dumps(analyze(args.task, args.method), ensure_ascii=True))
