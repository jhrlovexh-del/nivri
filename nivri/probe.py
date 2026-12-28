"""Describe changed control flow to a test designer, independently of code synthesis."""

import ast
import hashlib
from collections import Counter

from .workshop import pack


def label(node):
    try:
        return ast.unparse(node)[:120]
    except (RecursionError, ValueError):
        return type(node).__name__


def summarize(fn):
    """Stable statement fingerprints and branch labels. Do not copy implementation bodies."""
    rows = []
    body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body

    def visit(stmt, guard):
        if len(rows) >= 160:
            return
        if isinstance(stmt, (ast.If, ast.While)):
            guard = label(stmt.test)
        elif isinstance(stmt, ast.For):
            guard = "iteration over " + label(stmt.iter)[:90]
        # Exclude nested blocks so a change to a child does not mark its whole parent.
        head = [
            (field, ast.dump(value))
            for field, value in ast.iter_fields(stmt)
            if isinstance(value, ast.AST)
        ]
        mark = hashlib.sha256(repr((type(stmt).__name__, head)).encode()).hexdigest()
        rows.append((stmt.lineno, type(stmt).__name__, guard, mark))
        for field in ("body", "orelse", "finalbody"):
            for child in getattr(stmt, field, []):
                if isinstance(child, ast.stmt):
                    visit(child, ("otherwise " + guard)[:140] if field == "orelse" else guard)

    for stmt in body:
        visit(stmt, "")
    return rows


def changes(old, new):
    """A multiset subtraction identifies candidate locations, not behavioral differences."""
    remaining = Counter(r[-1] for r in old)
    result = []
    for line, kind, condition, mark in new:
        if remaining[mark]:
            remaining[mark] -= 1
        else:
            result.append(dict(line=line, operation=kind, condition=condition))
    return result[:24]


def compare(inputs, previous, current):
    if not isinstance(current.get("results"), list) or len(current["results"]) != len(inputs):
        return None
    if not previous.get("missing") and (
        not isinstance(previous.get("results"), list) or len(previous["results"]) != len(inputs)
    ):
        return None
    observations = []
    differences = []
    for i, r in enumerate(current["results"]):
        if not isinstance(r, dict):
            return None
        if "value" in r:
            observations.append([inputs[i], r["value"]])
            if previous.get("missing") or pack(previous["results"][i]) != pack(r):
                differences.append(i)
    return observations, differences
