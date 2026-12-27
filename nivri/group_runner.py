"""Standalone program. Feed UTF-8 CSV on stdin. Only exact integers, decimals or fractions."""

import csv
import io
import re
import sys
from fractions import Fraction

HEADER = ()  # generated header
EXAMPLES = ()  # generated selfcheck


def span(values):
    return max(values) - min(values)


def size(values):
    return Fraction(len(values))


def add(left, right):
    return [a + b for a, b in zip(left, right, strict=True)]


def difference(left, right):
    return [a - b for a, b in zip(left, right, strict=True)]


def multiply(left, right):
    return [a * b for a, b in zip(left, right, strict=True)]


def divide(left, right):
    return [a / b for a, b in zip(left, right, strict=True)]


def measure(rows):
    raise ValueError("No program selected")  # generated formula


def calculate(text):
    if not HEADER or not text or len(text) > 1000000 or "\x00" in text:
        raise ValueError("invalid input")
    data = csv.reader(io.StringIO(text.removeprefix("\ufeff"), newline=""), strict=True)
    names = next(data, [])
    if tuple(s.strip() for s in names) != HEADER[:-1]:
        raise ValueError("expected header " + ",".join(HEADER[:-1]))
    groups = {}
    for pos, items in enumerate(data, 2):
        row = [v.strip() for v in items]
        if pos > 8193 or len(row) != len(names) or any("\n" in s or "\r" in s for s in items):
            raise ValueError(f"invalid CSV row {pos}")
        if not re.fullmatch(r"[A-Za-z0-9_\u4e00-\u9fff][A-Za-z0-9_.\-\u4e00-\u9fff]{0,29}", row[0]):
            raise ValueError(f"invalid key at row {pos}")
        current = groups.setdefault(row[0], [])
        if len(current) >= 32 or len(groups) > 1024:
            raise ValueError(f"group size or count limit at row {pos}")
        if not all(
            re.fullmatch(
                r"(?:[+-]?(?:[0-9]{1,12}(?:\.[0-9]{1,10})?|\.[0-9]{1,10})|[+-]?[0-9]{1,12}/[1-9][0-9]{0,11})",
                v,
            )
            for v in row[1:]
        ):
            raise ValueError(f"invalid number at row {pos}")
        current.append(tuple(Fraction(v) for v in row[1:]))
    if not groups:
        raise ValueError("no groups")
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([HEADER[0], HEADER[-1]])
    for key, rows in groups.items():
        try:
            writer.writerow([key, str(measure(rows))])
        except ZeroDivisionError:
            raise ValueError(f"division by zero in {key}") from None
    return output.getvalue()


def check():
    if not EXAMPLES:
        raise ValueError("no check")
    for inputs, want in EXAMPLES:
        if str(measure([tuple(Fraction(n) for n in row) for row in inputs])) != want:
            raise ValueError("self-check failed")


def main():
    check()
    if sys.argv[1:] == ["--check"]:
        print("OK")
        return
    if len(sys.argv) != 1:
        raise ValueError("feed a UTF-8 CSV on standard input or use --check")
    raw = sys.stdin.buffer.read(4000001)
    if len(raw) > 4000000:
        raise ValueError("input too large")
    sys.stdout.buffer.write(calculate(raw.decode("utf-8")).encode("utf-8"))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, csv.Error, ArithmeticError) as exc:
        sys.exit(str(exc))
