"""Single-module differential probes. Run inside the isolated worker only."""

import ast
import hashlib
import inspect
import json
import string
import sys
import types


def corpus(source):
    # Small reproducible boundary corpus supplemented by local data examples.
    yield from ("", "A", "0", " ", "\n", "中文", "a b\nc", "0123456789")
    for c in string.punctuation:
        yield c + "a" + c
        yield f"a{c}b\n---{c}---\nc{c}d\n"
    values = {
        n.value
        for n in ast.walk(ast.parse(source))
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and 2 <= len(n.value) <= 50
    }
    yield from sorted(values)[:32]


def measure(fn, values, filename, lines):
    hits = set()

    def trace(frame, event, arg):
        if event == "line" and frame.f_code.co_filename == filename and frame.f_lineno in lines:
            hits.add(frame.f_lineno)
        return trace

    seen = set()
    records = []
    errors = 0
    for index, value in enumerate(values):
        hits.clear()
        try:
            sys.settrace(trace)
            try:
                answer = fn(value)
            finally:
                sys.settrace(None)
            if not hits:
                continue
            encoded = json.dumps(answer, allow_nan=False, sort_keys=True)
            if len(encoded) > 65536:
                continue
            records.append((index, sorted(hits), type(answer).__name__, encoded))
            seen.update(hits)
        except (Exception, SystemExit):
            errors += 1
    return len(records), sorted(seen), errors, hashlib.sha256(json.dumps(records).encode()).hexdigest()


def solve(request):
    filename, source, lines = request
    name = filename[:-3]
    module = types.ModuleType(name)
    module.__file__ = filename
    sys.modules[name] = module
    try:
        exec(compile(source, filename, "exec", dont_inherit=True), module.__dict__)
    except (Exception, SystemExit) as exc:
        result = dict(blocked=type(exc).__name__)
        if isinstance(exc, AttributeError) and isinstance(exc.obj, types.ModuleType):
            result.update(origin=exc.obj.__name__, symbol=exc.name)
        return result
    values = list(corpus(source))
    funcs = []
    for key, value in sorted(vars(module).items()):
        if key.startswith("_") or getattr(value, "__module__", None) != name:
            continue
        if inspect.isfunction(value):
            funcs.append((key, value))
        elif inspect.isclass(value) and "__call__" in vars(value):
            try:
                funcs.append((key, value()))
            except (Exception, SystemExit):
                continue
    results = {}
    attempted = 0
    errors = 0
    for key, fn in funcs[:48]:
        try:
            inspect.signature(fn).bind("")
        except (TypeError, ValueError):
            continue
        attempted += 1
        successes, covered, failures, fingerprint = measure(fn, values, filename, lines)
        errors += failures
        if successes:
            results[key] = [successes, covered, fingerprint]
    return dict(
        interface_count=attempted,
        values=len(values),
        corpus=hashlib.sha256(json.dumps(values).encode()).hexdigest(),
        errors=errors,
        results=results,
    )
