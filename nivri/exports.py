"""Bounded static public paths to functions implemented inside a package."""

import ast
from collections import defaultdict

DEFINITION = object()


class Catalogue:
    def __init__(self):
        self.edges = defaultdict(set)
        self.modules = set()
        self.blocked = set()
        self.public = set()
        self.implementations = {}

    def add(self, parts, init, tree):
        module = ".".join(parts)
        if module in self.modules:
            self.blocked.add(module)
            return
        self.modules.add(module)
        package = parts if init else parts[:-1]
        allowed = None
        candidates = {}
        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
                targets = self.edges[module + "." + stmt.name]
                if isinstance(stmt, ast.FunctionDef) and not targets and not stmt.decorator_list:
                    targets.add(DEFINITION)
                else:
                    targets.add(None)
                continue
            if isinstance(stmt, ast.ImportFrom):
                if any(a.name == "*" for a in stmt.names):
                    self.blocked.add(module)
                    return
                valid = stmt.level <= len(package)
                base = package[: len(package) + 1 - stmt.level] if stmt.level and valid else []
                base = [*base, *(stmt.module or "").split(".")] if stmt.module else list(base)
                for a in stmt.names:
                    name = a.asname or a.name
                    ref = ".".join([*base, a.name])
                    key = module + "." + name
                    if not valid or not base or base[0] != parts[0]:
                        self.edges[key].add(None)
                        continue
                    self.edges[key].add(ref)
                    candidates[name] = a.asname == a.name
                continue
            if (
                isinstance(stmt, ast.Assign)
                and len(stmt.targets) == 1
                and isinstance(stmt.targets[0], ast.Name)
                and stmt.targets[0].id == "__all__"
            ):
                if (
                    allowed is not None
                    or not isinstance(stmt.value, (ast.List, ast.Tuple))
                    or not all(
                        isinstance(n, ast.Constant) and type(n.value) is str for n in stmt.value.elts
                    )
                ):
                    self.blocked.add(module)
                    return
                allowed = {n.value for n in stmt.value.elts}
                continue
            for node in ast.walk(stmt):
                if isinstance(node, ast.Name) and node.id == "__all__":
                    self.blocked.add(module)
                    return
                if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                    self.edges[module + "." + node.id].add(None)
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    for a in node.names:
                        if a.name == "*":
                            self.blocked.add(module)
                        self.edges[module + "." + (a.asname or a.name.split(".")[0])].add(None)
                if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
                    self.edges[module + "." + node.name].add(None)
        if any(p.startswith("_") for p in parts):
            return
        for name, explicit in candidates.items():
            if not name.startswith("_") and (name in allowed if allowed is not None else explicit):
                self.public.add(module + "." + name)

    def resolve(self):
        for name in sorted(self.public):
            key = name
            seen = set()
            while key not in seen and len(seen) < 32 and key.rsplit(".", 1)[0] not in self.blocked:
                seen.add(key)
                targets = self.edges.get(key)
                if not targets or len(targets) != 1:
                    break
                if targets == {DEFINITION}:
                    if key in self.implementations:
                        yield name, dict(self.implementations[key], implementation=key)
                    break
                key = next(iter(targets))
                if not key:
                    break
