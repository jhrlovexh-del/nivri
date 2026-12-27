"""Compile each member's proposed check into an executable, distinguishing self-test."""

from fractions import Fraction as F

from . import group_checker as checker
from . import group_compiler as compiler
from . import group_lab as lab
from . import group_named as named
from . import group_rules as rules
from .group_data import BAD
from .store import digest, require

SHAPES = ("奇数条", "偶数条", "重复读数", "单个大值")
FAULTS = {"只数记录": ("count",), **{value: ("single", key, 0) for key, value in rules.FOLDS.items()}}


def samples(shape, seed):
    """Use a finite panel, keyed to the current development data, not reserved values."""
    offset = int(seed[:8], 16)
    for index in range(192):
        n = (index + offset) % 192
        base = 2 + n % 19
        delta = 2 + (n // 19)
        if shape == "奇数条":
            seq = [base + delta, base + 3 * delta + 1, base]
        elif shape == "偶数条":
            seq = [base + 5 * delta, base + 2 * delta, base, base + 3]
        elif shape == "重复读数":
            seq = [base + 1, base, base + 1, base + 4 * delta, base + 2]
        else:
            require(shape == "单个大值", BAD)
            seq = [base, base + 1, base + 2, base + 3, base + 20 * delta]
        yield tuple((F(value),) for value in seq)


def specimens(shape, seed, width):
    if width == 1:
        yield from samples(shape, seed)
        return
    streams = [samples(shape, digest([seed, i])) for i in range(width)]
    for columns in zip(*streams, strict=True):
        yield tuple(tuple(row[0] for row in group) for group in zip(*columns, strict=True))


def alternate(item):
    return tuple(item["alternate"]) if "alternate" in item else FAULTS[item["fault"]]


def design(choice, sheet, program, previous=None):
    if not choice.get("fault"):
        return None
    mutant = alternate(choice)
    require(mutant != program.rule and choice["shape"] in SHAPES, BAD)
    if previous and previous["fault"] == choice["fault"]:
        return None
    avoid = {tuple(sorted(c.rows)) for c in (*sheet.development, *sheet.reserved, *sheet.pending)}
    avoid.update(tuple(sorted(rows)) for rows, _ in program.checks)
    if previous:
        avoid.add(tuple(sorted(tuple(F(v) for v in r) for r in previous["input"])))
    seed = digest(
        [program.proof, [c.fingerprint() for c in sheet.development], choice["shape"], choice["fault"]]
    )
    for rows in specimens(choice["shape"], seed, len(sheet.fields)):
        if tuple(sorted(rows)) in avoid:
            continue
        if len(sheet.fields) == 1:
            expected = named.oracle(program.rule, rows)
            mistaken = named.oracle(mutant, rows)
        else:
            expected = rules.calculate(program.rule, rows, sheet.percent)
            mistaken = rules.calculate(mutant, rows, sheet.percent)
        if expected is None or mistaken is None or expected == mistaken:
            continue
        inputs = [[int(v) for v in r] for r in rows]
        return dict(**choice, input=inputs, value=str(expected), altered=str(mistaken))
    return None


def compile_checked(program, examples):
    """The member-designed tests are baked into the actual downloadable source."""
    require(
        len(examples) == len({e["fault"] for e in examples}) == len({e["role"] for e in examples}) == 2,
        BAD,
    )
    checks = list(program.checks)
    for item in examples:
        rows = tuple(tuple(map(F, r)) for r in item["input"])
        mutant = alternate(item)
        other = lab.make(mutant, program.header)
        observed = checker.predict(checker.parse(other.source, other.header), rows)
        require(str(observed) == item["altered"] != item["value"], BAD)
        checks.append((tuple(tuple(int(v) for v in r) for r in rows), item["value"]))
    source = compiler.render(program.header, program.rule, checks)
    code = checker.parse(source, program.header)
    for values, expected in checks:
        rows = tuple(tuple(map(F, r)) for r in values)
        require(str(checker.predict(code, rows)) == expected, BAD)
    proof = digest([list(program.header), list(program.rule), source])
    return lab.Program(program.name, program.rule, program.header, source, tuple(checks), proof)
