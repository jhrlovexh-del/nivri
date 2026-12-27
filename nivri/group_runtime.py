"""Preserve old source hashes while issuing self-contained new group programs."""

import ast
from contextlib import contextmanager
from contextvars import ContextVar

from .group_data import BAD
from .store import require

CURRENT = 2
OLD = "原版本程序缺少独立运行所需的统计函数，已停止下载。历史判断保留。"
_edition = ContextVar("group_compiler_edition", default=CURRENT)


@contextmanager
def edition(run):
    version = run.get("compiler", 1)
    require(type(version) is int and version in (1, CURRENT), BAD)
    token = _edition.set(version)
    try:
        yield
    finally:
        _edition.reset(token)


def supported(source):
    tree = ast.parse(source)
    declared = {"sum", "min", "max"}
    called = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "statistics" and not stmt.level:
            declared.update(p.name for p in stmt.names if p.name in ("mean", "median") and not p.asname)
        if isinstance(stmt, ast.FunctionDef):
            declared.add(stmt.name)
            if stmt.name == "measure":
                for c in ast.walk(stmt):
                    if isinstance(c, ast.Call):
                        if not isinstance(c.func, ast.Name):
                            return False
                        called.add(c.func.id)
    return bool(called) and called <= declared


def complete(source, formula):
    if _edition.get() == 1:
        return source
    if "mean(" in formula or "median(" in formula:
        anchor = "from fractions import Fraction\n"
        require(source.count(anchor) == 1, BAD)
        source = source.replace(anchor, anchor + "from statistics import mean, median\n", 1)
    require(supported(source), BAD)
    return source
