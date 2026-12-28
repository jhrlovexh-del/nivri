"""Offline Orca receipt comparison. Reads an explicitly supplied private manifest on stdin.

Run only on trusted local databases and mailbox copies. No send, retry, model,
network, update or change of the active installation. Output is aggregate only.
"""

import json
import re
import sqlite3
import sys
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import partial
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri import handoff
from nivri.replication import sensitivity
from nivri.store import Store, digest, encode, fields, integer, require, utc

ARMS = ("baseline", "candidate")


_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# Validate the written offset before datetime can carry 60+ minutes into
# hours. Keep the existing ISO forms, including basic offsets and whole hours.
_ZONE = re.compile(r"(?:Z|[+-](?:[01][0-9]|2[0-3])(?::?[0-5][0-9](?::?[0-5][0-9])?)?)\Z")
_FRACTION = re.compile(
    r"(?P<whole>.+[Tt ](?:[0-9]{2}:[0-9]{2}:[0-9]{2}|[0-9]{6}))[.,]"
    r"(?P<fraction>[0-9]{1,9})(?P<zone>Z|[+-][0-9]{2}(?::?[0-9]{2})?)"
)


class InvalidTimestamp(ValueError):
    """Report a timing format problem without echoing any receipt text."""


def _time(raw):
    """Return integer nanoseconds. datetime silently drops digits past six."""
    ns = 0
    if "." in raw or "," in raw:
        match = _FRACTION.fullmatch(raw)
        require(match is not None, "unsupported timestamp precision or offset")
        ns = int(match["fraction"].ljust(9, "0"))
        raw = match["whole"] + match["zone"]
    if not _ZONE.search(raw):
        raise InvalidTimestamp("missing timezone or invalid offset")
    dt = datetime.fromisoformat(raw)
    require(dt.utcoffset() is not None, "missing timezone")
    return ((dt - _EPOCH) // timedelta(seconds=1)) * 1_000_000_000 + ns


def _task(text, ref, method):
    # Preserve all material, the order and the location of each variable slot.
    require(len(text) <= 16000 and text.count(ref) == text.count(method) == 1, "ambiguous input")
    before, after = text.split(method)
    if ref in before:
        return digest(["ref-first", *before.split(ref), after])
    require(ref in after, "overlapping markers")
    return digest(["method-first", before, *after.split(ref)])


def _milliseconds(delta):
    if isinstance(delta, timedelta):
        return Decimal(delta // timedelta(microseconds=1)) / 1000
    return Decimal(delta) / 1_000_000


def _public_numbers(value):
    """Keep whole milliseconds integral. Convert only the final public report."""
    if isinstance(value, Decimal):
        if value == int(value):
            return int(value)
        number = float(value)
        require(Decimal(str(number)) == value, "duration exceeds report precision")
        return number
    if isinstance(value, dict):
        return {key: _public_numbers(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_public_numbers(item) for item in value]
    return value


def _verify(s, entry, method, *, timing_only=False):
    fields(entry, "ref")
    task = _task(entry["prompt"], entry["ref"], method)
    n = integer(entry["job"], 1)
    job = handoff.live(s, n)
    require(
        job["matched"]
        and not job["parent"]
        and job["status"] == "submitted"
        and job["request_hash"] == digest(entry["prompt"]),
        "not a current verified receipt",
    )
    sent = s.last("handoff_sent", str(n))
    proof = s.last("handoff_transport", str(n))
    m = entry["mail"]
    fields(m, "from_handle to_handle thread_id body")
    payload = json.loads(m["payload"])
    require(
        m["type"] == "status"
        and m["thread_id"] == payload["requestId"]
        and digest(m["thread_id"]) == sent["request"]
        and digest(m["to_handle"]) == sent["terminal"]
        and digest(payload["botAnswer"]["from"]) == sent["name"]
        and digest(m["from_handle"]) == proof["session"]
        and digest(m["body"]) == proof["envelope"]
        and handoff.reply_text(job, m["body"]) == job["reply"]["text"],
        "mail mismatch",
    )
    start, end = _time(entry["started"]), _time(m["created_at"])
    require(start <= end, "invalid time order")
    ack_ms = None
    if not timing_only or entry.get("ack") is not None:
        ack = _time(entry["ack"])
        require(start <= ack <= end, "invalid time order")
        ack_ms = _milliseconds(ack - start)
    row = dict(
        scope=(sent["recipient"], sent["provider"], sent["name"], task),
        request=sent["request"],
        session=proof["session"],
        ref=entry["ref"],
        start=start,
        elapsed_ms=_milliseconds(end - start),
        ack_ms=ack_ms,
    )
    if not timing_only:
        flags = entry["criteria"]
        require(
            type(flags) is list and len(flags) == 6 and all(integer(v, 0, 1) in (0, 1) for v in flags),
            "expected six binary scores",
        )
        row.update(quality=sum(flags), flags=flags, errors=integer(entry["errors"]))
    return row


def _read(entry, method, *, timing_only=False):
    path = Path(entry["db"]).absolute()
    require(not path.drive.startswith("\\\\") and path.is_file(), "local database required")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("pragma trusted_schema=off")
        conn.execute("pragma query_only=on")
        conn.execute("begin")
        return _verify(Store(conn, utc()), entry, method, timing_only=timing_only)


def _covered(windows):
    """Length of the union of half-open intervals. Idle gaps are excluded."""
    total = 0
    last = None
    for start, end in sorted(windows):
        if last is None or start > last:
            last = start
        if end > last:
            total += end - last
            last = end
    return total


def _coverage(pairs):
    origin = min(row["start"] for pair in pairs for row in pair)
    windows = [[], []]
    for pair in pairs:
        for i, row in enumerate(pair):
            start = _milliseconds(row["start"] - origin)
            windows[i].append((start, start + row["elapsed_ms"]))
    covered = [_covered(arm) for arm in windows]
    shared = sum(covered) - _covered(windows[0] + windows[1])
    return covered, shared


def compare(data, *, timing_only=False):
    """Keep receipt matching identical when independent grades are still unavailable."""
    read = partial(_read, timing_only=True) if timing_only else _read
    methods = data["methods"]
    fields(methods, "baseline candidate")
    require(
        set(methods) == set(ARMS) and methods["baseline"] != methods["candidate"],
        "different methods required",
    )
    entries = data["entries"]
    require(type(entries) is list and 1 <= len(entries) <= 200, "invalid number of entries")
    seen = set()
    groups = defaultdict(dict)
    counts = [0, 0]
    missing = [0, 0]
    for entry in entries:
        arm = entry["arm"]
        idx = ARMS.index(arm)
        counts[idx] += 1
        if entry.get("missing") is True:
            require(set(entry) == {"arm", "missing"}, "cannot discard receipt data")
            missing[idx] += 1
            continue
        row = read(entry, methods[arm])
        for key in ("request", "session", "ref"):
            item = (key, row[key])
            require(item not in seen, "reused record")
            seen.add(item)
        group = groups[row["scope"]]
        require(arm not in group, "ambiguous pairing")
        group[arm] = row

    pairs = [(g[ARMS[0]], g[ARMS[1]]) for g in groups.values() if len(g) == 2]
    result = dict(
        issued=len(entries),
        issued_by_arm=counts,
        missing=missing,
        verified=len(entries) - sum(missing),
        pairs=len(pairs),
        unpaired=sum(len(g) == 1 for g in groups.values()),
        order=list(ARMS),
        decision="insufficient",
        adopted=False,
        independent_review=None,
        rework_ms=None,
        fees=None,
        owner_learning=None,
        sensitivity=None,
    )
    if timing_only:
        result.update(
            timing_only=True,
            segmented_pairs=sum(all(row["ack_ms"] is not None for row in pair) for pair in pairs),
            elapsed_ms=None,
            ack_ms=None,
            after_ack_ms=None,
            criteria=None,
            quality=None,
            errors=None,
            regressions=None,
        )
    if not pairs:
        return result

    def totals(field):
        return [sum(pair[i][field] for pair in pairs) for i in range(2)]

    result["elapsed_ms"] = totals("elapsed_ms")
    # Both segments must cover the same pairs as the end-to-end totals.
    if not timing_only or result["segmented_pairs"] == len(pairs):
        result["ack_ms"] = totals("ack_ms")
        result["after_ack_ms"] = [
            a - b for a, b in zip(result["elapsed_ms"], result["ack_ms"], strict=True)
        ]
    result["slower_pairs"] = sum(b["elapsed_ms"] > a["elapsed_ms"] for a, b in pairs)
    result["candidate_first"] = sum(b["start"] < a["start"] for a, b in pairs)
    covered, shared = _coverage(pairs)
    result.update(covered_ms=covered, shared_ms=shared)
    before, after = result["elapsed_ms"]
    result["direction_conflict"] = (after < before, after > before) != (
        covered[1] < covered[0],
        covered[1] > covered[0],
    )
    if timing_only:
        return _public_numbers(result)
    result["sensitivity"] = sensitivity(pairs)
    result["quality"] = totals("quality")
    result["errors"] = totals("errors")
    result["criteria"] = [
        [sum(pair[i]["flags"][j] for pair in pairs) for j in range(6)] for i in range(2)
    ]
    result["regressions"] = sum(
        b["errors"] > a["errors"] or any(y < x for x, y in zip(a["flags"], b["flags"], strict=True))
        for a, b in pairs
    )
    if result["regressions"] or after >= before:
        result["decision"] = "retain"
    elif result["sensitivity"]["time_direction_stable"] is False:
        result["decision"] = "retain"
    elif not result["direction_conflict"] and not any(missing) and not result["unpaired"]:
        result["decision"] = "review"
    return _public_numbers(result)


def _share(gap, total):
    rounded = f"{gap / total:.2%}"
    return "不足 0.01%" if rounded == "0.00%" else "约 " + rounded


def explain(report):
    """Summarize only verified comparisons. Keep missing data and losses visible."""
    pairs = report["pairs"]
    heading = f"历史任务复查 · 清单列出投递 {report['issued']} 次，原件 {report['verified']} 份，配成 {pairs} 对。"
    if not pairs:
        return heading + "缺少可比较的原件，保持现状。"
    detail = report["sensitivity"]
    changes = detail["all_pairs"]
    before, after = (Decimal(str(value)) for value in report["elapsed_ms"])
    values = [
        Decimal(str(v))
        for v in (*report["elapsed_ms"], *report["ack_ms"], *report["covered_ms"], report["shared_ms"])
    ]
    precision = 3
    if any(value % 1 for value in values):
        precision = 9 if any((value * 1000) % 1 for value in values) else 6
    first, last = report["quality"]
    title = {
        "retain": "保留通常流程。",
        "insufficient": "证据不足，保留通常流程。",
        "review": "只供独立复核，尚未采用。",
    }[report["decision"]]
    lines = [
        title + heading,
        f"覆盖 {detail['materials']} 份不同材料。逐件累计耗时 {before / 1000:.{precision}f} → {after / 1000:.{precision}f} 秒，"
        f"满足项 {first}/{pairs * 6} → {last}/{pairs * 6}。",
    ]
    usual, candidate = (Decimal(str(value)) / 1000 for value in report["covered_ms"])
    shared = Decimal(str(report["shared_ms"])) / 1000
    lines.append(
        f"同一流程内重叠只计一次，在途时间 {usual:.{precision}f} → {candidate:.{precision}f} 秒。"
        f"两流程同时有任务在途 {shared:.{precision}f} 秒。未计空档，不能推算本人投入。"
    )
    if report["direction_conflict"]:
        lines.append("逐件累计与去重后的方向不一致，保留通常流程，先核对并发安排与时钟。")
    if precision == 9:
        lines.append("按原时间戳保留纳秒，显示位数不能证明时钟准确。")
    elif precision == 6:
        lines.append("按原时间戳保留微秒，显示位数不能证明时钟准确。")
    if detail["time_direction_stable"] is None:
        lines.append("只有一种材料，无法检查换题后是否重现。")
    elif not detail["time_direction_stable"]:
        lines.append("逐种移除材料后，耗时方向不稳定，先检查是否依赖单题。")
    else:
        direction = "慢" if after > before else "快"
        lines.append(f"逐种移除材料后，候选逐件累计耗时仍更{direction}。")
    labels = ("行为", "反例", "正常对照", "依据定位", "可执行性", "适用范围")
    gaps = [
        f"{labels[i]}少满足 {n} 次，涉及 {detail['affected'][i]} 种材料"
        for i, n in enumerate(changes["losses"])
        if n
    ]
    if gaps:
        lines.append("。".join(gaps) + "。先查已有原件，逐种材料各复现一个失败和一个正常对照。")
    if changes["errors_added"]:
        lines.append(f"逐对检查发现新增错误 {changes['errors_added']} 个，其他题目的改善不抵扣。")
    if after > before:
        gap = after - before
        lines.append(
            f"同等质量下，逐件累计持平需节省 {gap / 1000:.{precision}f} 秒（候选总耗时的{_share(gap, after)}）。"
            "以下假设另一段耗时不变，未计人工返工。"
        )
        for label, duration in (("受理前", report["ack_ms"][1]), ("受理后", report["after_ack_ms"][1])):
            duration = Decimal(str(duration))
            if duration < gap:
                lines.append(
                    f"仅优化{label}，即使降至零仍差 {(gap - duration) / 1000:.{precision}f} 秒。"
                )
            else:
                lines.append(f"仅优化{label}，需削减该段{_share(gap, duration)} 才能持平。")
        early, late = (Decimal(str(changes[k])) for k in ("before_ack_ms", "after_ack_ms"))
        lines.append(
            f"受理前 {early / 1000:+.{precision}f} 秒，受理后 {late / 1000:+.{precision}f} 秒。"
            + ("先区分排队与执行，不能据此归因于推理。" if late > early else "先查启动和受理记录。")
        )
    return "\n".join(lines + ["旧材料离线复算。未投递，独立性、人工返工与本人掌握程度仍待核实。"])


if __name__ == "__main__":
    try:
        raw = sys.stdin.buffer.read(8_000_001)
        require(len(raw) <= 8_000_000, "oversize")
        args = sys.argv[1:]
        require(args in ([], ["--explain"], ["--timing-only"]), "unexpected arguments")
        report = compare(json.loads(raw), timing_only=args == ["--timing-only"])
        print(explain(report) if args == ["--explain"] else encode(report))
    except InvalidTimestamp:
        sys.exit("无法复核。请核对开始、受理和原件时间的时区偏移，分和秒须为 00–59。未发起投递。")
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OSError,
        sqlite3.Error,
        RecursionError,
        OverflowError,
    ):
        sys.exit("无法复核。请检查本机原件、任务、时序和评分。未发起投递。")
