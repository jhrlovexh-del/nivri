"""Isolated introspection worker for missing public attributes. No project imports."""

import ast
import importlib
import importlib.util
import sys


def solve(request):
    text, origin, symbol = request
    if origin not in sys.stdlib_module_names or not origin.isidentifier() or symbol.startswith("_"):
        return []
    tree = ast.parse(text)
    imports = [
        n
        for n in tree.body
        if isinstance(n, ast.Import) and any(a.name == origin and a.asname is None for a in n.names)
    ]
    if len(imports) != 1:
        return []
    module = importlib.import_module(origin)
    if hasattr(module, symbol):
        return []
    targets = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Attribute)
        and isinstance(n.ctx, ast.Load)
        and isinstance(n.value, ast.Name)
        and n.value.id == origin
        and n.lineno == n.end_lineno
        and not n.attr.startswith("_")
        and not hasattr(module, n.attr)
    ]
    if not any(n.attr == symbol for n in targets):
        return []
    # Enumerate public child namespaces on disk. Avoid executing unrelated children.
    import pkgutil

    names = {
        p.name
        for p in pkgutil.iter_modules(getattr(module, "__path__", []))
        if not p.name.startswith("_")
    }
    candidates = []
    for child in sorted(names)[:16]:
        qualified = origin + "." + child
        try:
            spec = importlib.util.find_spec(qualified)
            if not spec or not spec.origin or not spec.origin.endswith(".py"):
                continue
            listing = spec.loader.get_source(qualified)
            if symbol not in listing and "import *" not in listing:
                continue
            namespace = importlib.import_module(qualified)
        except (Exception, SystemExit):
            continue
        if not hasattr(namespace, symbol):
            continue
        matches = [n for n in targets if hasattr(namespace, n.attr)]
        candidates.append(
            dict(
                namespace=qualified,
                insert=imports[0].end_lineno,
                sites=sorted([n.lineno, n.col_offset, n.attr] for n in matches),
            )
        )
    return candidates[:4]
