"""Compile review witnesses from Python call coverage. Source text is parsed only."""

import ast
import hashlib


def changed(old, new):
    """Only module-level functions, direct methods and their nested source changes."""

    def definitions(source):
        if len(source) > 1_000_000:
            raise ValueError("模块过大")
        result = {}

        def add(nodes, prefix=""):
            for node in nodes:
                if isinstance(node, ast.ClassDef):
                    add(node.body, prefix + node.name + ".")
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    name = prefix + node.name
                    if name in result:
                        raise ValueError("同名定义需人工核对")
                    line = min(n.lineno for n in [node, *node.decorator_list])
                    result[name] = (hashlib.sha256(ast.dump(node).encode()).digest(), line)

        add(ast.parse(source).body)
        return result

    before, after = definitions(old), definitions(new)
    return (
        {
            name: line
            for name, (sig, line) in after.items()
            if name not in before or before[name][0] != sig
        },
        sorted(before.keys() - after.keys()),
    )


def other_changes(old, new):
    """Do not silently count module or class body edits as covered by a method."""

    def surface(source):
        node = ast.parse(source)

        def strip(owner):
            keep = []
            for entry in owner.body:
                if isinstance(entry, ast.ClassDef):
                    strip(entry)
                    if entry.body or entry.bases or entry.keywords or entry.decorator_list:
                        keep.append(entry)
                elif not isinstance(entry, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    keep.append(entry)
            owner.body = keep

        strip(node)
        return ast.dump(node)

    return surface(old) != surface(new)


def cover(rows):
    """Prefer the smallest complete witness list, with a deterministic fallback on large inputs."""
    items = {k: frozenset(v) for k, v in rows.items() if v}
    universe = sorted(set().union(*items.values()))
    if not universe:
        return dict(cases=[], strategy="empty", observed=[])
    where = {v: 1 << i for i, v in enumerate(universe)}
    choices = {}
    for name in sorted(items):
        mask = sum(where[v] for v in items[name])
        choices.setdefault(mask, name)
    goal = (1 << len(universe)) - 1
    if len(universe) <= 15 and len(choices) <= 80:
        paths = {0: ()}
        for mask, name in choices.items():
            for seen, prefix in list(paths.items()):
                if seen | mask == seen:
                    continue
                proposed = (*prefix, name)
                key = seen | mask
                if key not in paths or (len(proposed), proposed) < (len(paths[key]), paths[key]):
                    paths[key] = proposed
        cases = list(paths[goal])
        strategy = "minimum"
    else:
        cases = []
        need = goal
        while need:
            mask = min(choices, key=lambda v: (-(need & v).bit_count(), choices[v]))
            cases.append(choices[mask])
            need &= ~mask
        strategy = "greedy"
    if set().union(*(items[k] for k in cases)) != set(universe):
        raise ValueError("复核路径不完整")
    return dict(cases=cases, strategy=strategy, observed=universe)


def evidence(targets, hits):
    rows = {name: sorted(values) for name, values in hits.items() if values}
    if not all(set(v) <= set(targets) for v in rows.values()):
        raise ValueError("证据不属于本次变更")
    plan = cover(rows)
    pairs = sorted(
        {(test.split("::")[0], key.split(":")[0]) for test, values in rows.items() for key in values}
    )
    return dict(
        **plan,
        not_seen=sorted(set(targets) - set(plan["observed"])),
        test_module_pairs=pairs,
        witness={name: rows[name] for name in plan["cases"]},
        all_calls=rows,
    )
