"""Carry verified binary64 inputs across math libraries, never code or a new approval."""

import base64
import csv
import hashlib
import io
import math
import struct
from dataclasses import dataclass

from . import bpsk_replay as replay
from .store import digest, require

KIND = "experiment_binary64"
FORMAT = "bpsk/float64-be/1"
BLOCK = 640
BAD = "迁移数值、逐位判断或原交付文件不一致。"


def _stamp(run, end):
    return digest([FORMAT, run, end])


def _files(files, expected):
    for name in ("raw.csv", "counts.csv"):
        require(hashlib.sha256(files[name].encode("utf8")).hexdigest() == expected[name], BAD)


@dataclass(frozen=True)
class Observations:
    values: tuple
    theory: tuple
    hashes: dict

    def samples(self, spec):
        # Regenerate the seed and integer draws independently. A small cross-libm
        # discrepancy is permitted ONLY for this auxiliary numerical comparison.
        # Every original CSV byte, decision, dependency and approval must still match.
        for (db, index, bit, native), original in zip(replay.samples(spec), self.values, strict=True):
            require(
                math.isfinite(native)
                and math.isfinite(original)
                and abs(original - native) <= 8 * math.ulp(max(1.0, abs(native)))
                and (native >= 0) == (original >= 0)
                and (abs(native - 1) <= abs(native + 1)) == (abs(original - 1) <= abs(original + 1)),
                BAD,
            )
            yield db, index, bit, original

    def rebuild(self, spec, bits, native_rows):
        raw = list(self.samples(spec))
        measured, files = replay.tables(spec, raw, [int(v) for v in bits[: len(raw)]])
        require(measured == native_rows, BAD)
        rows = []
        counts = io.StringIO()
        writer = csv.writer(counts, lineterminator="\n")
        writer.writerow(("eb_n0_db", "bits", "errors", "ber", "theory"))
        for row, y in zip(measured, self.theory, strict=True):
            require(0 <= y <= 1 and abs(row[-1] - y) <= 8 * math.ulp(row[-1]), BAD)
            saved = (*row[:-1], y)
            writer.writerow(saved)
            rows.append(saved)
        files["counts.csv"] = counts.getvalue()
        _files(files, self.hashes)
        return rows, files


def _size(spec):
    n = spec["n"]
    levels = len(spec["db"])
    require(type(n) is int and 2 <= levels <= 8 and 64 <= n and n * levels <= 2560, BAD)
    return n * levels, levels


def read(s, run, end):
    frames = list(s.get(KIND, str(run["id"])))
    if not frames:
        return None
    n, levels = _size(run["protocol"])
    expected = _stamp(run, end)
    require(len(frames) == (n + levels + BLOCK - 1) // BLOCK, BAD)
    values = []
    for i, frame in enumerate(frames):
        require(
            frame["id"] > end["id"]
            and frame["version"] == FORMAT
            and type(frame["part"]) is int
            and frame["part"] == i
            and frame["origin"] == expected
            and isinstance(frame["numbers"], str)
            and len(frame["numbers"]) <= 7000,
            BAD,
        )
        raw = base64.b64decode(frame["numbers"], validate=True)
        count = min(BLOCK, n + levels - i * BLOCK)
        require(
            len(raw) == 8 * count and base64.b64encode(raw).decode("ascii") == frame["numbers"], BAD
        )
        values.extend(struct.unpack(f">{count}d", raw))
    require(all(math.isfinite(x) for x in values), BAD)
    return Observations(tuple(values[:n]), tuple(values[n:]), end["artifact"]["hashes"])


def retain(s, run, end):
    """Only for a new copy of a source already verified on its original machine."""
    if read(s, run, end):
        return
    spec = run["protocol"]
    n, levels = _size(spec)
    raw = list(replay.samples(spec))
    _, files = replay.tables(spec, raw, [int(x >= 0) for *_, x in raw])
    _files(files, end["artifact"]["hashes"])
    numbers = [x for *_, x in raw] + [replay.theory(x) for x in spec["db"]]
    require(len(numbers) == n + levels, BAD)
    stamp = _stamp(run, end)
    for i in range(0, len(numbers), BLOCK):
        part = numbers[i : i + BLOCK]
        encoded = base64.b64encode(struct.pack(f">{len(part)}d", *part)).decode("ascii")
        s.put(KIND, str(run["id"]), origin=stamp, version=FORMAT, part=i // BLOCK, numbers=encoded)
