"""Derive a traversal from the interpreter's own grammar for explicit Python imports.

Only for ordinary ast.parse trees from this interpreter. With incomplete or unknown
field types the full walk remains available. Nothing from the parsed code is run.
"""

import ast
import types
from collections import defaultdict, deque
from dataclasses import dataclass

TARGETS = (ast.Import, ast.ImportFrom)


def _children(annotation):
    if isinstance(annotation, types.GenericAlias) and annotation.__origin__ is list:
        (target,) = annotation.__args__
        yield from _children(target)
    elif isinstance(annotation, types.UnionType):
        for item in annotation.__args__:
            yield from _children(item)
    elif isinstance(annotation, type) and issubclass(annotation, ast.AST):
        yield annotation
    elif annotation not in (int, str, bytes, float, complex, object, bool, type(None)):
        raise ValueError("unknown AST field")


@dataclass(frozen=True)
class Scanner:
    fields: dict | None

    def describe(self):
        if self.fields is None:
            return {"method": "walk"}
        return {
            "method": "derived",
            "fields": sorted([cls.__name__, list(keys)] for cls, keys in self.fields.items()),
        }

    def matches(self, tree):
        if self.fields is None:
            yield from (node for node in ast.walk(tree) if isinstance(node, TARGETS))
            return
        pending = deque([tree])
        while pending:
            node = pending.popleft()
            if isinstance(node, TARGETS):
                yield node
            for key in self.fields.get(type(node), ()):
                child = getattr(node, key)
                if isinstance(child, list):
                    pending.extend(x for x in child if type(x) in self.fields)
                elif type(child) in self.fields:
                    pending.append(child)


def derive():
    incoming = defaultdict(list)
    universe = {cls for cls in vars(ast).values() if isinstance(cls, type) and issubclass(cls, ast.AST)}
    try:
        for cls in universe:
            if not cls._fields:
                continue
            hints = vars(cls).get("_field_types")
            if type(hints) is not dict or tuple(hints) != cls._fields:
                return Scanner(None)
            for field, hint in hints.items():
                for base in _children(hint):
                    incoming[base].append((cls, field))
    except (AttributeError, TypeError, ValueError):
        return Scanner(None)

    # A field annotated as a base class can carry any reachable subclass.
    selected = {cls: set() for cls in TARGETS}
    pending = deque(TARGETS)
    while pending:
        for base in pending.popleft().__mro__:
            for parent, key in incoming.pop(base, ()):
                if parent not in selected:
                    selected[parent] = set()
                    pending.append(parent)
                selected[parent].add(key)
    if not {ast.Module, ast.FunctionDef, ast.ClassDef} <= selected.keys():
        return Scanner(None)
    # Retain declaration order: ties must agree with the traversal used by ast.walk.
    return Scanner({cls: tuple(k for k in cls._fields if k in keys) for cls, keys in selected.items()})
