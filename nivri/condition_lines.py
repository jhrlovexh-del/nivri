"""Shared grammar for reading a single measured value and a documented bound."""

import re

from . import selection_data as units
from .store import require

_WIDTH = {i: i - 0xFEE0 for i in range(0xFF01, 0xFF5F)}
PERIOD = re.compile(r"(?!0000)[0-9]{4}-(?:0[1-9]|1[0-2])")


def parts(line):
    # Do not turn 10² into 102 or collapse separate metric identifiers.
    return tuple(field.strip() for field in line.translate(_WIDTH).split("|"))


def amount(field):
    m = re.fullmatch(f"({units.NUMBER})\\s*({units.UNIT})", field)
    require(m and m[2] in units.UNITS, "缺少数值或单位尚未支持。")
    return units.scale(m[2])[0], units.numeric(m[1], m[2])


def ruling(observed, condition, threshold):
    op = units.RELATIONS.get(condition)
    require(op in units.OP, "需要人工核对判据。")
    dimension, limit = amount(threshold)
    require(observed[0] == dimension, "原读数与门槛的量纲不同。")
    passed = units.OP[op](observed[1], limit)
    return op, limit, "通过" if passed else "退回"
