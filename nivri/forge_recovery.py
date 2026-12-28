"""Separate runtime candidates from verified lexical repairs."""

import inspect
import re
import uuid

from . import forge, forge_program, forge_resolution, forge_smoke
from .store import integer, require


def rewrite(text, origin, plan):
    new = plan["namespace"]
    require(
        re.fullmatch(re.escape(origin) + r"\.[A-Za-z]\w*", new) and origin.isidentifier(), "符号异常"
    )
    lines = text.encode().splitlines(True)
    where = integer(plan["insert"], 1, len(lines))
    for number, column, symbol in reversed(plan["sites"]):
        line = lines[integer(number, where + 1, len(lines)) - 1]
        integer(column, 0, len(line))
        expected = f"{origin}.{symbol}".encode()
        require(symbol.isidentifier() and line[column:].startswith(expected), "符号位置不符")
        lines[number - 1] = line[:column] + new.encode() + line[column + len(origin.encode()) :]
    lines.insert(
        where, b"import " + new.encode() + (b"\r\n" if lines[where - 1].endswith(b"\r\n") else b"\n")
    )
    return b"".join(lines).decode()


def investigate(root, original, changed, failure):
    name, text = next(iter(changed.items()))
    origin = failure["origin"]
    plans = forge_program.sandbox(
        inspect.getsource(forge_resolution), [text, origin, failure["symbol"]]
    )
    if len(plans) != 1:
        return dict(status="ambiguous" if plans else "unresolved")
    plan = plans[0]
    revised = rewrite(text, origin, plan)
    sites = sorted({n for n, _, _ in plan["sites"]})
    runner = inspect.getsource(forge_smoke)
    controls = []
    for legacy in (False, True):
        old = forge_program.sandbox(runner, [name, text, sites], legacy)
        new = forge_program.sandbox(runner, [name, revised, [n + 1 for n in sites]], legacy)
        controls.append(dict(before=old, after=new))
    reviewable = all(
        row["before"]["status"] == failure["blocked"]
        and row["after"]["status"] == "completed"
        and row["after"]["covered"]
        and row["after"]["size"]
        for row in controls
    )
    matching_output = controls[0]["after"]["output"] == controls[1]["after"]["output"]
    path = root / uuid.uuid4().hex
    path.mkdir()
    report = dict(
        status="candidate" if reviewable and matching_output else "unverified",
        matching_output=matching_output,
        folder=path.name,
        controls=controls,
        plan=plan,
        patch=forge.save(path, "runtime.diff", forge.patch(original, {name: revised})),
    )
    forge.save(path, "comparison.json", report)
    return report
