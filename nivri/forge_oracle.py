"""Independent worker. Receives pairs of raw sources, never an author program or its scores."""

import ast
import types
import warnings


def semantics(code):
    constants = tuple(
        semantics(c) if isinstance(c, types.CodeType) else (type(c), repr(c)) for c in code.co_consts
    )
    return (
        code.co_code,
        code.co_names,
        code.co_varnames,
        code.co_freevars,
        code.co_cellvars,
        code.co_flags,
        code.co_argcount,
        code.co_posonlyargcount,
        code.co_kwonlyargcount,
        code.co_name,
        code.co_firstlineno,
        tuple(code.co_lines()),
        getattr(code, "co_exceptiontable", None),
        constants,
    )


def inspect_code(source):
    with warnings.catch_warnings(record=True) as notices:
        warnings.simplefilter("always")
        try:
            tree = ast.dump(ast.parse(source))
            notices.clear()
            program = compile(source, "audit.py", "exec", dont_inherit=True)
        except (SyntaxError, ValueError, RecursionError, OverflowError):
            return None
    return (tree, semantics(program)), [
        (w.category.__name__, w.lineno, str(w.message)) for w in notices
    ]


def solve(pairs):
    from collections import Counter

    results = []
    for before, after in pairs:
        a = inspect_code(before)
        b = inspect_code(after) if before != after else a
        if not a or not b:
            results.append(None)
            continue
        old, new = Counter(a[1]), Counter(b[1])
        results.append(
            [
                a[0] == b[0],
                len(a[1]),
                len(b[1]),
                not bool(new - old),
                [n for _, n, _ in (old - new).elements()],
            ]
        )
    return results
