"""Run the module's own entry point in a fresh container and count executed lines."""

import contextlib
import hashlib
import inspect
import io
import sys


def solve(request):
    name, source, sites = request
    hits = set()

    def trace(frame, event, arg):
        if event == "line" and frame.f_code.co_filename == name and frame.f_lineno in sites:
            hits.add(frame.f_lineno)
        return trace

    out = io.StringIO()
    err = io.StringIO()
    scope = dict(__name__="__main__", __file__=name)
    extra = []
    status = "completed"
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            sys.settrace(trace)
            try:
                exec(
                    compile(source, name, "exec", dont_inherit=True),
                    scope,
                )
            finally:
                sys.settrace(None)
    except (SystemExit, Exception) as exc:
        status = type(exc).__name__
    main_hits = sorted(hits)
    if status == "completed":
        # Probe unvisited functions separately. Do not mix these calls with upstream output.
        for fn in list(scope.values()):
            if not inspect.isfunction(fn) or fn.__code__.co_filename != name:
                continue
            missing = set(sites) - set(main_hits)
            if not missing.intersection(n for _, _, n in fn.__code__.co_lines()):
                continue
            for value in ("", "alpha beta", ["alpha", "beta"], 1):
                hits.clear()
                try:
                    with (
                        contextlib.redirect_stdout(io.StringIO()),
                        contextlib.redirect_stderr(io.StringIO()),
                    ):
                        sys.settrace(trace)
                        try:
                            answer = fn(value)
                        finally:
                            sys.settrace(None)
                    if hits & missing:
                        extra.append([fn.__name__, sorted(hits & missing), type(answer).__name__])
                        break
                except (Exception, SystemExit):
                    continue
    return dict(
        errors=err.tell(),
        extra=extra,
        status=status,
        covered=main_hits,
        size=out.tell(),
        output=hashlib.sha256(out.getvalue().encode()).hexdigest(),
    )
