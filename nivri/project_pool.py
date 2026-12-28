"""Stage a public catalog, excluding all prior scans, including unassigned projects."""

import argparse
import ast
import email.parser
import hashlib
import re
from pathlib import Path

from . import field_intake, import_cost, lineage, workshop
from .store import require


def merge(sources):
    index = {k: set() for k in ("archives", "shapes", "small", "names", "unresolved")}
    for folder in sources:
        history = lineage.load(folder / "history.json")
        require(
            workshop.digest(history) == workshop.load(folder / "collection.json")["history"],
            "changed history",
        )
        for row in workshop.load(folder / "pool.json"):
            for key in ("project", "repo"):
                if row.get(key):
                    index["names"].update(lineage.aliases(row[key]))
        for data in (history, lineage.build(folder)):
            for key in index:
                index[key].update(data[key])
    return {k: sorted(v) for k, v in index.items()}


def prepare(root, sources, limit):
    root.mkdir()
    baseline = root / "baseline"
    baseline.mkdir()
    field_intake.save(baseline / "history.json", merge(sources))
    field_intake.save(baseline / "pool.json", [])
    field_intake.collect(root / "pool", baseline / "history.json", limit, field_intake.POPULAR)


def wheel(folder, row):
    key = row["sha256"]
    require(re.fullmatch("[0-9a-f]{64}", key), "invalid digest")
    raw = (folder / (key + ".whl")).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == key, "changed wheel")
    return raw


def requirements(raw):
    # No direct URLs, extras, repository indexes or installation hooks.
    for path, text in lineage.sources(raw):
        if not path.endswith(".dist-info/METADATA"):
            continue
        meta = email.parser.Parser().parsestr(text)
        for item in meta.get_all("Requires-Dist", []):
            if "@" in item or re.search(r"\bextra\s*==", item):
                continue
            match = re.match(r"([a-zA-Z0-9][a-zA-Z0-9_-]{0,69})(?=[<=>~!;(\s\[]|$)", item)
            if match:
                yield match[1]


def dependencies(folder, rows, used):
    from .field_runtime import acquire

    assets = folder / "dependencies"
    assets.mkdir()
    results = {}
    cache = {}
    for row, _ in rows:
        key = row["sha256"]
        if key in used:
            continue
        if (folder / "STOP").exists():
            break
        queue = list(requirements(wheel(folder, row)))
        found = []
        seen = set()
        size = 0
        while queue and len(seen) < 8 and len(cache) < 48:
            name = queue.pop(0)
            alias = name.lower().replace("-", "_")
            if alias in seen:
                continue
            seen.add(alias)
            if alias not in cache:
                try:
                    cache[alias] = acquire(name, assets)
                except (OSError, ValueError, KeyError):
                    cache[alias] = None
            item = cache[alias]
            if item:
                content = (assets / item["filename"]).read_bytes()
                size += len(content)
                if size > 3000000:
                    break
                found.append(item)
                queue.extend(requirements(content))
        results[key] = found
    field_intake.save(folder / "dependencies.json", results)
    return results


def bundle(folder, items):
    require(len(items) <= 8, "dependency limit")
    data = {}
    for entry in items:
        name = entry["filename"]
        require(re.fullmatch(r"[\w.+-]+\.whl", name), "unsafe filename")
        raw = (folder / "dependencies" / name).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == entry["sha256"], "changed dependency")
        data[name] = raw
    require(sum(map(len, data.values())) <= 3000000, "dependency limit")
    return data


def sibling_conflicts(folder, plans):
    """Compare proposed functions to all other archives, including unassigned imports."""
    owners = {}
    requested = {
        row["sha256"]: {(plan["path"], name) for plan in choices for name in plan["functions"]}
        for row, choices in plans
    }
    targets = {k: set() for k in requested}
    unknown = []
    for row in workshop.load(folder / "pool.json"):
        if "sha256" not in row:
            continue
        key = row["sha256"]
        try:
            for path, source in lineage.sources(wheel(folder, row)):
                if not path.endswith(".py"):
                    continue
                try:
                    tree = ast.parse(source)
                    for node in ast.walk(tree):
                        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            continue
                        exact, shape, size = lineage.fingerprints(node)
                        for fingerprint in (exact, shape):
                            owners.setdefault(fingerprint, set()).add(key)
                            if (path, node.name) in requested.get(key, ()):
                                targets[key].add(fingerprint)
                except (SyntaxError, ValueError, RecursionError):
                    unknown.append(key + "/" + path)
        except (ValueError, RecursionError):
            unknown.append(key)
    return dict(
        blocked=[
            k for k, values in targets.items() if not values or any(len(owners[x]) > 1 for x in values)
        ],
        unresolved=unknown,
        manifest=workshop.digest(plans),
    )


def inventory(folder):
    history = lineage.load(folder / "history.json")
    require(
        workshop.digest(history) == workshop.load(folder / "collection.json")["history"],
        "changed history",
    )
    for k in history:
        history[k] = set(history[k])
    for row in workshop.load(folder / "pool.json"):
        if "sha256" not in row or row.get("requires"):
            continue
        raw = wheel(folder, row)
        try:
            choices = []
            for plan in import_cost.plans(raw, row, history):
                try:
                    import_cost.build(raw, row, plan)
                except ValueError:
                    continue
                choices.append(plan)
                if len(choices) == 8:
                    break
            if choices:
                yield row, choices
                history["names"].update(lineage.aliases(row["project"]) | lineage.aliases(row["repo"]))
                history["archives"].add(row["sha256"])
                for choice in choices:
                    for exact, shape, size in choice["fingerprints"]:
                        history["small" if size < 18 else "shapes"].update((exact, shape))
        except (ValueError, SyntaxError, KeyError, RecursionError):
            continue


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--exclude", type=Path, action="append", required=True)
    parser.add_argument("--limit", type=int, default=80)
    parser.add_argument("--dependencies", action="store_true")
    opts = parser.parse_args()
    prepare(opts.root, opts.exclude, opts.limit)
    folder = opts.root / "pool"
    rows = list(inventory(folder))
    field_intake.save(folder / "plans.json", rows)
    field_intake.save(folder / "siblings.json", sibling_conflicts(folder, rows))
    if opts.dependencies:
        dependencies(folder, rows, set())
