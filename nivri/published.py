"""Read literal examples from a separately supplied upstream test archive.

No imports, eval, test collection, fixture loading or file extraction.
"""

import ast
import io
import json
import zipfile
from collections import defaultdict
from pathlib import PurePosixPath

from . import workshop as w


def imports(tree):
    result = defaultdict(set)
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module and not node.level:
            for part in node.names:
                result[part.asname or part.name].add(node.module + "." + part.name)
        if isinstance(node, ast.Import):
            for part in node.names:
                name = part.name.split(".")[0]
                result[part.asname or name].add(part.name if part.asname else name)
    return {key: next(iter(names)) for key, names in result.items() if len(names) == 1}


def resolve(node, aliases):
    fields = []
    while isinstance(node, ast.Attribute):
        fields.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name) and node.id in aliases:
        return ".".join([aliases[node.id], *reversed(fields)])
    return None


def literal(node):
    if sum(1 for _ in ast.walk(node)) > 256:
        raise ValueError("large literal")
    value = ast.literal_eval(node)
    if len(w.pack(value)) > 800 or json.loads(w.pack(value)) != value:
        raise ValueError("not a portable literal")
    return value


def parameters(fn, aliases):
    if not fn.decorator_list:
        return [{}]
    if len(fn.decorator_list) != 1:
        return []
    deco = fn.decorator_list[0]
    if not (
        isinstance(deco, ast.Call)
        and len(deco.args) == 2
        and not deco.keywords
        and resolve(deco.func, aliases) == "pytest.mark.parametrize"
    ):
        return []
    spec = literal(deco.args[0])
    names = [word.strip() for word in spec.split(",")] if isinstance(spec, str) else spec
    if not isinstance(names, list) or len(names) != 2 or len(set(names)) != 2:
        return []
    if set(names) != {a.arg for a in fn.args.args}:
        return []
    table = deco.args[1]
    if not isinstance(table, (ast.Tuple, ast.List)) or len(table.elts) > 128:
        return []
    return [
        dict(zip(names, row.elts, strict=True))
        for row in table.elts
        if isinstance(row, (ast.Tuple, ast.List)) and len(row.elts) == 2
    ]


def assertions(tree):
    aliases = imports(tree)
    for fn in tree.body:
        if not isinstance(fn, ast.FunctionDef) or not fn.name.startswith("test_"):
            continue
        try:
            rows = parameters(fn, aliases)
        except (TypeError, ValueError, RecursionError):
            continue
        if not rows:
            continue
        for statement in fn.body:
            if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant):
                continue
            if not isinstance(statement, ast.Assert):
                break
            test = statement.test
            if not (
                isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)
            ):
                continue
            call = test.left
            if not (isinstance(call, ast.Call) and len(call.args) == 1 and not call.keywords):
                continue
            key = resolve(call.func, aliases)
            if not key:
                continue
            for row in rows:
                try:
                    x, y = [
                        literal(row.get(node.id, node) if isinstance(node, ast.Name) else node)
                        for node in [call.args[0], test.comparators[0]]
                    ]
                    if x is not None and len(w.pack([x, y])) <= 900:
                        yield key, x, y
                except (ValueError, TypeError, RecursionError):
                    continue


def collect(raw):
    if raw is None:
        return {}
    result = defaultdict(list)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        files = archive.infolist()
        if len(files) > 3000 or sum(f.file_size for f in files) > 16000000:
            raise ValueError("test archive exceeds budget")
        count = 0
        for entry in files:
            path = PurePosixPath(entry.filename)
            if not (path.match("test_*.py") or path.match("*_test.py")) or entry.file_size > 250000:
                continue
            try:
                tree = ast.parse(archive.read(entry).decode("utf-8-sig"))
            except (UnicodeError, SyntaxError, RecursionError):
                continue
            for key, x, y in assertions(tree):
                count += 1
                if count > 4096:
                    raise ValueError("too many test cases")
                result[key].append([x, y])
    return dict(result)
