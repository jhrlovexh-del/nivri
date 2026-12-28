"""Public contract adapter for ISO calendar and clock parsing. No project imports."""

import ast
import datetime as dt
import itertools
import random
import re

from . import investigate, lineage
from .store import require

REFERENCES = [
    "https://www.rfc-editor.org/rfc/rfc3339#section-5.6",
    "https://www.rfc-editor.org/rfc/rfc5234#appendix-B.1",
    "https://docs.python.org/3/library/datetime.html",
]


def discover(raw, project, history):
    files = dict(lineage.sources(raw))
    meta = next(text for p, text in files.items() if p.endswith(".dist-info/METADATA"))
    require("ISO 8601" in meta and "invalid" in meta.lower(), "missing published domain")
    apis = {}
    for api, entry in investigate.index(raw).items():
        name = api.split(".")[-1]
        m = re.fullmatch("parse_(date|time|datetime)", name)
        if not m or entry["arity"] != 1 or "." + name + "(" not in meta:
            continue
        path, text, node = lineage.target(raw, entry)
        lineage.check(history, project, raw, node)
        if not node.decorator_list and node.args.args:
            apis[m[1]] = dict(
                api=api,
                path=path,
                line=node.lineno,
                claim=next(
                    s.strip() for s in meta.splitlines() if "." + name + "(" in s and ">>>" in s
                ),
            )
    require(apis, "no contract binding")
    return apis


def oracle(kind, x):
    try:
        if kind == "date" and re.fullmatch(r"[0-9]{4}-[0-9]{3}", x):
            start = dt.date(int(x[:4]), 1, 1)
            y = start + dt.timedelta(days=int(x[5:]) - 1)
            if y.year != start.year:
                return None
        else:
            y = getattr(dt, kind).fromisoformat(x)
        return [kind, y.isoformat()]
    except (ValueError, OverflowError):
        return None


def panels(kind, seed, blind):
    rng = random.Random(seed)
    dates = [
        dt.date(
            rng.randrange(2750, 2850) if blind else rng.randrange(1980, 2070),
            rng.randrange(1, 13),
            rng.randrange(1, 28),
        )
        for _ in range(6)
    ]
    times = [dt.time(rng.randrange(1, 23), rng.randrange(60), rng.randrange(60)) for _ in dates]
    values = [
        {"date": d, "time": t, "datetime": dt.datetime.combine(d, t)}[kind].isoformat()
        for d, t in zip(dates, times)
    ]
    normal = list(values)
    if kind == "date":
        normal += [d.strftime("%G-W%V-%u") for d in dates] + [d.strftime("%Y-%j") for d in dates]
    else:
        normal += [s + rng.choice([".123", ",25", "Z", "-07:30", "+03:00"]) for s in values]
    examples = {x: oracle(kind, x) for x in normal if oracle(kind, x) is not None}
    if kind == "date":
        for year in range(2721 if blind else 1995, 2733 if blind else 2001):
            for fmt in ("{}-02-29", "{}-W53-1", "{}-366"):
                x = fmt.format(year)
                examples[x] = oracle(kind, x)
    else:
        for s in values:
            for v in ("79", "99"):
                x = s[:-2] + v
                examples[x] = None
    # Mutate only a digit slot of an unambiguous full representation. No liberal delimiter comparisons.
    alphabet = (
        [" ", "\t", "_", "/", "?", "!", "\n"]
        if not blind
        else ["\r", "\u00a0", "_", "?", "!", "\t", " "]
    )
    for n, s in enumerate(values):
        positions = [i for i, c in enumerate(s) if c.isdecimal() and i > 0]
        for j, c in enumerate(alphabet):
            i = positions[(n + j) % len(positions)]
            examples[s[:i] + c + s[i + 1 :]] = None
        for zero in [0x660, 0xFF10] if not blind else [0x966, 0x6F0]:
            i = rng.choice(positions)
            examples[s[:i] + chr(zero + int(s[i])) + s[i + 1 :]] = None
    return examples


def member_cases(messages):
    for position, body in messages.items():
        for token in re.findall(
            r"(?<![0-9])(?:[0-9]{4}-(?:W[0-9]{2}-[1-7]|[0-9]{2}-[0-9]{2})(?:T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2})?)?)(?![0-9])",
            body,
        ):
            kind = "datetime" if "T" in token else "date"
            yield position, kind, token, oracle(kind, token)


def discriminate(normal, missed):
    """Find short predicates separating malformed observations from the accepted alphabet."""
    alphabet = set("".join(normal + missed))
    allowed = set("".join(normal))
    atoms = {
        f"c.{method}()": {c for c in alphabet if getattr(c, method)()}
        for method in (
            "isdecimal",
            "isdigit",
            "isspace",
            "isupper",
            "isalpha",
            "isalnum",
            "isnumeric",
            "islower",
        )
    }
    atoms["ord(c) > 127"] = {c for c in alphabet if ord(c) > 127}
    expressions = list(atoms.items())
    for char in alphabet - allowed:
        if char.isascii() and not char.isalnum() and char not in "-+:., " and not char.isspace():
            expressions.append((f"c == {char!r}", {char}))
    for (left, a), (right, b) in itertools.combinations(atoms.items(), 2):
        expressions.extend(
            [
                (left + " and " + right, a & b),
                (left + " and not " + right, a - b),
                (right + " and not " + left, b - a),
            ]
        )
    groups = {}
    for expr, chars in sorted(expressions, key=lambda row: (len(row[0]), row[0])):
        if not chars or chars & allowed:
            continue
        affected = tuple(x for x in missed if set(x) & chars)
        if len(affected) >= 2:
            groups.setdefault(affected, expr)
    return sorted(groups.items(), key=lambda row: (-len(row[0]), len(row[1]), row[1]))


def proposals(raw, entry, examples, results):
    """Induce a minimal discriminator from positive and negative evidence."""
    path, source, node = lineage.target(raw, entry)
    normal = [x for x, y in examples.items() if y is not None]
    missed = [x for x, y in examples.items() if y is None and results[x][0] != "error"]
    if not normal or not missed:
        return
    errors = [
        n.func.id
        for n in ast.walk(node)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id.endswith("Error")
    ]
    exc = next((name for name in errors if "Format" in name), None)
    if not exc or any(isinstance(n, (ast.Global, ast.Nonlocal)) for n in ast.walk(node)):
        return
    first = node.body[int(ast.get_docstring(node) is not None)]
    lines = source.splitlines(keepends=True)
    arg = node.args.args[0].arg
    indent = " " * first.col_offset
    for coverage, flag in discriminate(normal, missed):
        predicate = f"any({flag} for c in {arg})"
        for statement in node.body:
            if not isinstance(statement, ast.If) or not any(
                isinstance(n, ast.Raise)
                and isinstance(n.exc, ast.Call)
                and isinstance(n.exc.func, ast.Name)
                and n.exc.func.id == exc
                for n in statement.body
            ):
                continue
            if not any(isinstance(n, ast.Name) and n.id == arg for n in ast.walk(statement.test)):
                continue
            at = first.lineno - 1
            guard = f'{indent}if isinstance({arg}, str) and {predicate}:\n{indent}    raise {exc}("Invalid character in ISO 8601 input.")\n\n'
            updated = "".join(lines[:at] + [guard] + lines[at:])
            ast.parse(updated)
            yield dict(
                path=path,
                updated=updated,
                flag=flag,
                covered=coverage,
                normal=len(normal),
                line=at + 1,
                exception=exc,
            )
            break


def shape(x):
    return re.sub("[0-9]", "#", x)


def constructors(kind, examples, failures):
    """Infer inverse conversions by consistency with an entire observed shape."""
    import inspect

    cls = getattr(dt, kind)
    methods = [(kind, cls)] + [
        (kind + "." + name, method)
        for name, method in inspect.getmembers(cls, callable)
        if name.startswith("fromiso") and name.isidentifier()
    ]
    for problem in failures:
        signature = shape(problem)
        if not re.fullmatch("[#A-Z:-]+", signature):
            continue
        group = [(x, y) for x, y in examples.items() if shape(x) == signature]
        spans = [m.span() for m in re.finditer("#+", signature)]
        if len(spans) < 2 or sum(y is not None for x, y in group) < 3:
            continue
        for method, constructor in methods:

            def computes(x):
                try:
                    value = constructor(*(int(x[i:j]) for i, j in spans))
                    return [kind, value.isoformat()]
                except ValueError:
                    return None
                except (OverflowError, TypeError):
                    return False

            if all(computes(x) == y for x, y in group):
                yield problem, method, signature, spans
                break


def family(source, node, signature):
    """Read adjacent format declarations as data. Keep only equivalent field prefixes."""
    header = source.splitlines()[node.lineno : node.body[0].lineno - 1]
    patterns = []
    for line in header:
        m = re.fullmatch(r"\s*#\s*([a-zA-Z:-]{4,32})\s*", line)
        if not m:
            continue
        template = m[1]
        # Infer literal markers from the independently established example.
        fmt = "".join(c if c in signature else "#" for c in template)
        if re.fullmatch("[#A-Z:-]+", fmt) and signature.replace("-", "").startswith(
            fmt.replace("-", "")
        ):
            patterns.append(fmt)
    landmarks = set(re.findall("[A-Z]", signature))
    return sorted({s for s in patterns + [signature] if set(re.findall("[A-Z]", s)) == landmarks})


def siblings(raw, entry, examples, report):
    _, source, node = lineage.target(raw, entry)
    signature = shape(report)
    if not re.fullmatch("[#A-Z-]+", signature) or not re.search("[A-Z]", signature):
        return {}
    forms = family(source, node, signature)
    values = {}
    for token in list(examples):
        if shape(token) != signature:
            continue
        for form in forms:
            digits = iter(re.findall("[0-9]", token))
            variant = "".join(next(digits) if c == "#" else c for c in form)
            values[variant] = oracle(entry["api"].split("parse_")[-1], variant)
    return values


def guards(signature, spans, source, node, examples, method, kind):
    """Select a common normalization only if it agrees with all documented sibling controls."""
    variants = family(source, node, signature)
    compact = signature.replace("-", "")
    offsets = [
        (len(signature[:i].replace("-", "")), len(signature[:j].replace("-", ""))) for i, j in spans
    ]
    ctor = getattr(dt, kind)
    for part in method.split(".")[1:]:
        ctor = getattr(ctor, part)
    defaults = {}
    accepted = []
    for form in sorted(variants, key=len, reverse=True):
        pairs = [(x, y) for x, y in examples.items() if shape(x) == form]
        width = len(form.replace("-", ""))
        if width not in {j for i, j in offsets} or sum(y is not None for x, y in pairs) < 3:
            continue
        missing = [i for i, j in offsets if i >= width]
        if len(missing) > 1:
            continue

        def agrees(default):
            for x, y in pairs:
                v = x.replace("-", "")
                try:
                    output = ctor(*(int(v[i:j]) if i < len(v) else default for i, j in offsets))
                    actual = [kind, output.isoformat()]
                except ValueError:
                    actual = None
                if actual != y:
                    return False
            return True

        options = [d for d in (range(0, 10) if missing else [None]) if agrees(d)]
        if len(options) != 1:
            continue
        if missing:
            defaults[missing[0]] = options[0]
        accepted.append(form)
    if signature not in accepted:
        return None
    widths = {len(f.replace("-", "")) for f in accepted}

    def regex(text):
        return re.sub("#+", lambda m: "[0-9]{" + str(len(m[0])) + "}", text)

    minimum = min(widths)
    literal = regex(compact[:minimum])
    if minimum < len(compact):
        literal += "(?:" + regex(compact[minimum:]) + ")?"
    parts = []
    for i, j in offsets:
        expr = f"_fields[{i}:{j}]"
        if i in defaults:
            expr += f" or {defaults[i]}"
        parts.append(f"int({expr})")
    return literal, parts, accepted


def extend(raw, entry, examples, results, reports, proposals):
    """Combine an independently reported semantic failure with a compatible syntax improvement."""
    kind = entry["api"].split("parse_")[-1]
    failures = [
        x for x in reports if x in examples and examples[x] is None and results[x][0] != "error"
    ]
    if not failures:
        return
    _, source, node = lineage.target(raw, entry)
    arg = node.args.args[0].arg
    first = node.body[int(ast.get_docstring(node) is not None)]
    pad = " " * first.col_offset
    base = list(proposals)
    if not base:
        exceptions = [
            c.func.id
            for c in ast.walk(node)
            if isinstance(c, ast.Call)
            and isinstance(c.func, ast.Name)
            and c.func.id.endswith("FormatError")
        ]
        if not exceptions:
            return
        base = [dict(path=entry["path"], updated=source, exception=exceptions[0], covered=[], flag="")]
    for x, method, signature, spans in constructors(kind, examples, failures):
        for job in base:
            code = job["updated"]
            a = arg
            inferred = guards(signature, spans, source, node, examples, method, kind)
            if inferred is None:
                continue
            literal, parts, formats = inferred
            body = [
                "import datetime as _datetime",
                "import re as _re",
                "",
                f'_fields = {a}.replace("-", "") if isinstance({a}, str) else ""',
                f'if _re.fullmatch(r"{literal}", _fields):',
                "    try:",
                f"        _datetime.{method}(",
                *["            " + part + "," for part in parts],
                "        )",
                "    except ValueError as exc:",
                f'        raise {job["exception"]}("Out-of-range ISO 8601 fields.") from exc',
                "",
            ]
            lines = code.splitlines(keepends=True)
            lines.insert(first.lineno - 1, "".join((pad + s if s else "") + "\n" for s in body))
            updated = "".join(lines)
            ast.parse(updated)
            yield dict(
                job,
                updated=updated,
                covered=[x, *job["covered"]],
                flag=method + " " + signature + " " + job["flag"],
                semantic=True,
                formats=formats,
            )
