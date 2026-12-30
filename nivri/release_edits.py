"""Derive a compatibility patch from two published Python syntax trees. Never import them."""

import ast
import copy
import difflib
import re
import textwrap
from pathlib import PurePosixPath

from . import isolated_release, lineage, workshop
from .store import require


def metadata(node):
    return (
        isinstance(node, ast.Assign)
        and all(
            isinstance(t, ast.Name)
            and t.id.strip("_").lower() in {"version", "version_info", "version_tuple"}
            for t in node.targets
        )
        and not any(isinstance(x, ast.Call) for x in ast.walk(node.value))
    )


def start(node):
    return min([node.lineno] + [x.lineno for x in getattr(node, "decorator_list", ())]) - 1


def header(node):
    # A signature or control-flow change must travel with its whole statement.
    if not isinstance(getattr(node, "body", None), list):
        return None
    shell = copy.copy(node)
    shell.body = []
    return ast.dump(shell)


def edits(old, new, lines, owner="<module>"):
    """Align complete statements recursively. Preserve existing text outside the change."""

    def key(tree):
        return [ast.dump(node) for node in tree]

    for kind, i, j, k, m in difflib.SequenceMatcher(
        None, key(old), key(new), autojunk=False
    ).get_opcodes():
        if kind == "equal":
            continue
        if j - i == m - k and j - i > 1:
            for a, b in zip(old[i:j], new[k:m], strict=True):
                yield from edits([a], [b], lines, owner)
            continue
        if j - i == m - k == 1:
            a, b = old[i], new[k]
            if (
                header(a) is not None
                and header(a) == header(b)
                and a.body
                and b.body
                and start(a.body[0]) > start(a)
            ):
                yield from edits(a.body, b.body, lines, getattr(a, "name", owner))
                continue
        at = start(old[i]) if i < len(old) else old[-1].end_lineno
        stop = old[j - 1].end_lineno if j > i else at
        anchor = start(old[min(i, len(old) - 1)])
        indent = lines[anchor][: len(lines[anchor]) - len(lines[anchor].lstrip())]
        # Compile expressions and statements from AST nodes. No source line template or eval.
        replacement = "".join(textwrap.indent(ast.unparse(stmt), indent) + "\n" for stmt in new[k:m])
        yield dict(
            start=at,
            end=stop,
            owner=owner,
            operation=kind,
            replacement=replacement,
            syntax=[type(stmt).__name__ for stmt in new[k:m]],
        )


def transform(before, after):
    original = ast.parse(before)
    target = ast.parse(after)
    require(original.body and target.body, "empty module")
    old = [s for s in original.body if metadata(s)]
    fresh = [s for s in target.body if metadata(s)]
    require(len(old) == len(fresh), "version declaration changed")
    for previous, current in zip(old, fresh, strict=True):
        require(ast.dump(previous.targets[0]) == ast.dump(current.targets[0]), "version alias changed")
        current.value = previous.value
    lines = before.splitlines(keepends=True)
    script = list(edits(original.body, target.body, lines))
    cursor = len(lines)
    for change in reversed(script):
        a, b = change["start"], change["end"]
        require(0 <= a <= b <= cursor, "overlapping source spans")
        cursor = a
        lines[a:b] = [change["replacement"]]
    result = "".join(lines)
    require(ast.dump(ast.parse(result)) == ast.dump(target), "unverified structural edit")
    return result, script


def plan(row, old, new, history):
    """Only a patch release, only changed implementation units, preserving the base package."""
    start_version, end_version = row["versions"]
    require(
        start_version.rsplit(".", 1)[0] == end_version.rsplit(".", 1)[0]
        and start_version.count(".") >= 2,
        "only patch releases",
    )
    before, after = map(isolated_release.archive, (old, new))

    def modules(files):
        return {
            path
            for path in files
            if path.endswith(".py")
            and not re.fullmatch(r"(test_.*|.*_test|conftest)\.py", PurePosixPath(path).name)
            and not {"test", "tests"} & set(PurePosixPath(path).parts)
            and not re.fullmatch(r"(__)?version(__)?\.py", PurePosixPath(path).name, re.I)
        }

    require(modules(before) == modules(after), "module layout changed")
    script = []
    changes = {}
    patches = []
    fingerprints = set()
    for name in sorted(modules(before)):
        if before[name] == after[name]:
            continue
        left, right = [items[name].decode("utf-8") for items in (before, after)]
        result, units = transform(left, right)
        if not units:
            continue
        for node in ast.walk(ast.parse(left)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                start(node) <= unit["start"] < node.end_lineno for unit in units
            ):
                exact, shape, size = lineage.fingerprints(node)
                if size >= 18:
                    lineage.check(history, row["project"], node=node, relatives=[row["repo"]])
                    fingerprints.update((exact, shape))
        script.extend(dict(path=name, **unit) for unit in units)
        changes[name] = result.encode("utf-8")
        patches.extend(
            difflib.unified_diff(
                left.splitlines(keepends=True),
                result.splitlines(keepends=True),
                "a/" + name,
                "b/" + name,
            )
        )
    require(
        0 < len(script) <= 64 and len(changes) <= 8 and sum(map(len, patches)) < 64000, "change budget"
    )
    name, body = isolated_release.build(old, changes, start_version)
    candidate = isolated_release.archive(body)
    require(
        all(
            candidate[path] == changes.get(path, content)
            for path, content in before.items()
            if ".dist-info/" not in path
        ),
        "unrelated code changed",
    )
    return (
        dict(
            edits=script,
            shapes=sorted(fingerprints),
            modules=sorted(changes),
            program=workshop.digest(script),
        ),
        (name, body),
        "".join(patches).encode(),
    )
