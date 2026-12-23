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
    if not isinstance(names, list) or not 2 <= len(names) <= 5 or len(set(names)) != len(names):
        return []
    if set(names) != {a.arg for a in fn.args.args}:
        return []
    table = deco.args[1]
    if not isinstance(table, (ast.Tuple, ast.List)) or len(table.elts) > 128:
        return []
    return [
        dict(zip(names, row.elts, strict=True))
        for row in table.elts
        if isinstance(row, (ast.Tuple, ast.List)) and len(row.elts) == len(names)
    ]


def functions(tree, aliases):
    for stmt in tree.body:
        if isinstance(stmt, ast.FunctionDef):
            yield stmt, None
        elif isinstance(stmt, ast.ClassDef) and not stmt.decorator_list and not stmt.keywords:
            unit = len(stmt.bases) == 1 and resolve(stmt.bases[0], aliases) == "unittest.TestCase"
            if not unit and (stmt.bases or not stmt.name.startswith("Test")):
                continue
            if any(
                isinstance(n, ast.FunctionDef)
                and n.name in ("__init__", "assertEqual", "setUp", "setup_method")
                for n in stmt.body
            ):
                continue
            for method in stmt.body:
                if (
                    isinstance(method, ast.FunctionDef)
                    and len(method.args.args) == 1
                    and not method.decorator_list
                ):
                    yield method, method.args.args[0].arg if unit else None


def equality(statement, receiver):
    if isinstance(statement, ast.Assert):
        test = statement.test
        if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
            return test.left, test.comparators[0]
    if receiver and isinstance(statement, ast.Expr):
        call = statement.value
        if (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Attribute)
            and isinstance(call.func.value, ast.Name)
            and call.func.value.id == receiver
            and call.func.attr == "assertEqual"
            and len(call.args) == 2
            and not call.keywords
        ):
            return tuple(call.args)
    return None


def table_loop(stmt, receiver, aliases):
    if stmt.orelse or len(stmt.body) != 1 or not isinstance(stmt.iter, (ast.Tuple, ast.List)):
        return None
    if not isinstance(stmt.target, (ast.Tuple, ast.List)) or not 2 <= len(stmt.target.elts) <= 5:
        return None
    names = [n.id for n in stmt.target.elts if isinstance(n, ast.Name)]
    if (
        len(set(names)) != len(stmt.target.elts)
        or set(names).intersection(aliases)
        or receiver in names
    ):
        return None
    if len(stmt.iter.elts) > 128 or not all(
        isinstance(n, (ast.Tuple, ast.List)) and len(n.elts) == len(names) for n in stmt.iter.elts
    ):
        return None
    return stmt.body[0], [dict(zip(names, row.elts, strict=True)) for row in stmt.iter.elts]


def assertions(tree):
    aliases = imports(tree)
    for fn, receiver in functions(tree, aliases):
        if not isinstance(fn, ast.FunctionDef) or not fn.name.startswith("test_"):
            continue
        try:
            rows = parameters(fn, aliases)
        except (TypeError, ValueError, RecursionError):
            continue
        if not rows:
            continue
        for i, statement in enumerate(fn.body):
            if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant):
                continue
            if isinstance(statement, ast.For):
                if i != len(fn.body) - 1 or rows != [{}]:
                    break
                table = table_loop(statement, receiver, aliases)
                if not table:
                    break
                statement, rows = table
            pair = equality(statement, receiver)
            if not pair:
                break
            call, expected = pair
            if isinstance(expected, ast.Call) and not isinstance(call, ast.Call):
                call, expected = expected, call
            if not (isinstance(call, ast.Call) and 1 <= len(call.args) <= 4 and not call.keywords):
                continue
            key = resolve(call.func, aliases)
            if not key:
                continue
            for row in rows:
                try:
                    *args, y = [
                        literal(row.get(node.id, node) if isinstance(node, ast.Name) else node)
                        for node in [*call.args, expected]
                    ]
                    x = args[0] if len(args) == 1 else args
                    if x is not None and len(w.pack([x, y])) <= 900:
                        yield key if len(args) == 1 else (key, len(args)), x, y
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


def link(suite, raw, entries):
    """Resolve explicit module-level re-exports, without importing the wheel.

    Never guess a destination from the last component of a dotted name.
    """
    if not suite:
        return {}
    edges = defaultdict(set)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        items = archive.infolist()
        if len(items) > 1500 or sum(i.file_size for i in items) > 12000000:
            raise ValueError("archive budget exceeded")
        for item in items:
            path = PurePosixPath(item.filename)
            if path.suffix != ".py" or item.file_size > 400000:
                continue
            parts = path.with_suffix("").parts
            if not parts or not all(p.isidentifier() for p in parts):
                continue
            module = parts[:-1] if parts[-1] == "__init__" else parts
            package = parts[:-1]
            if not module:
                continue
            try:
                tree = ast.parse(archive.read(item).decode("utf-8-sig"))
            except (SyntaxError, UnicodeError, RecursionError):
                continue
            for stmt in tree.body:
                if isinstance(stmt, ast.ImportFrom):
                    if stmt.level > len(package):
                        continue
                    base = package[: len(package) + 1 - stmt.level] if stmt.level else ()
                    if stmt.module:
                        base = (*base, stmt.module)
                    for part in stmt.names:
                        if part.name != "*":
                            edges[".".join((*module, part.asname or part.name))].add(
                                ".".join((*base, part.name))
                            )
                elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    edges[".".join((*module, stmt.name))].add(None)
                elif isinstance(stmt, (ast.Assign, ast.AnnAssign, ast.If, ast.Try, ast.For, ast.With)):
                    for node in ast.walk(stmt):
                        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                            edges[".".join((*module, node.id))].add(None)
                        if isinstance(node, ast.ImportFrom):
                            for part in node.names:
                                edges[".".join((*module, part.asname or part.name))].add(None)
    result = defaultdict(list)
    for symbol, rows in suite.items():
        key, arity = symbol if isinstance(symbol, tuple) else (symbol, 1)
        seen = set()
        while key not in seen and len(seen) < 32:
            seen.add(key)
            targets = edges.get(key, set())
            if key in entries:
                if (not targets or targets == {None} or entries[key].get("implementation")) and entries[
                    key
                ].get("arity", 1) == arity:
                    result[key].extend(rows)
                break
            if len(targets) != 1 or None in targets:
                break
            key = next(iter(targets))
    return dict(result)
