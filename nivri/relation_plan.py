"""Compile repeated reachability questions to a bounded traversal program over opaque integers."""

import hashlib
import json
import sys
import time
from collections import deque


def need(value):
    if not value:
        raise ValueError("图不完整、超限或与已冻结的查询不一致")


def stamp(data):
    return hashlib.sha256(json.dumps(data, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def validate(data):
    need(type(data) is dict and set(data) == {"size", "edges", "queries"})
    n = data["size"]
    need(type(n) is int and 0 < n <= 2048)
    for key, limit in (("edges", 16384), ("queries", 4096)):
        items = data[key]
        need(type(items) is list and len(items) <= limit)
        for pair in items:
            need(
                type(pair) is list
                and len(pair) == 2
                and all(type(x) is int and 0 <= x < n for x in pair)
            )
    need(data["queries"] and len({a for a, _ in data["queries"]}) <= 256)


def compile_plan(data):
    """Cover query edges by the fewest source or destination traversals (König)."""
    validate(data)
    queries = data["queries"]
    by_start = {}
    for a, b in queries:
        by_start.setdefault(a, set()).add(b)
    targets = {a: sorted(q) for a, q in by_start.items()}
    matching = {}

    def augment(start, seen):
        for end in targets[start]:
            if end in seen:
                continue
            seen.add(end)
            if end not in matching or augment(matching[end], seen):
                matching[end] = start
                return True
        return False

    for start in targets:
        augment(start, set())
    left = set(targets) - set(matching.values())
    stack = sorted(left)
    right = set()
    while stack:
        start = stack.pop()
        for end in targets[start]:
            if end in right or matching.get(end) == start:
                continue
            right.add(end)
            if end in matching and matching[end] not in left:
                left.add(matching[end])
                stack.append(matching[end])
    groups = {}
    for i, (a, b) in enumerate(queries):
        key = ("reverse", b) if a in left else ("forward", a)
        groups.setdefault(key, []).append(i)
    need(len(groups) == len(matching))
    steps = [[op, root, indices] for (op, root), indices in sorted(groups.items())]
    return dict(version=1, source=stamp(data), steps=steps, lower_bound=len(matching))


def execute(data, plan):
    """No arbitrary predicates, code, paths or I/O operands. Reject partial coverage."""
    validate(data)
    need(type(plan) is dict and plan.get("version") == 1 and stamp(data) == plan.get("source"))
    steps = plan["steps"]
    queries = data["queries"]
    need(type(steps) is list and 1 <= len(steps) <= 256 and len(steps) == plan["lower_bound"])
    graphs = {op: [[] for _ in range(data["size"])] for op in ("forward", "reverse")}
    for a, b in data["edges"]:
        graphs["forward"][a].append(b)
        graphs["reverse"][b].append(a)
    out = [None] * len(queries)
    visits = 0
    for op, root, indices in steps:
        need(
            op in graphs
            and type(root) is int
            and type(indices) is list
            and 0 < len(indices) <= len(out)
        )
        direction = int(op == "reverse")
        graph = graphs[op]
        queue = deque([root])
        seen = {root}
        need(0 <= root < len(graph))
        while queue:
            for other in graph[queue.popleft()]:
                visits += 1
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        for i in indices:
            need(
                type(i) is int
                and 0 <= i < len(out)
                and out[i] is None
                and queries[i][direction] == root
            )
            out[i] = queries[i][1 - direction] in seen
    need(None not in out)
    return dict(results=out, edge_visits=visits, program=stamp(plan))


if __name__ == "__main__":
    raw = sys.stdin.buffer.read(1_000_001)
    need(len(raw) <= 1_000_000)
    data, plan = json.loads(raw)
    started = time.perf_counter_ns()
    outcome = execute(data, plan)
    print(json.dumps(dict(outcome, compute_ns=time.perf_counter_ns() - started)))
