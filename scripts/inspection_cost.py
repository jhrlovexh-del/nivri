"""Compare local quiet ticks with synthetic history. No user data, schedules or model calls."""

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from time import perf_counter_ns

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nivri.store import database, require
from nivri.team import setup, tick


def compare():
    with database(now=datetime(2024, 1, 1, tzinfo=UTC)) as s:
        setup(s, ["Example"])
        for day in range(730):
            if day:
                s.now += timedelta(days=1)
            tick(s)
        require(len(list(s.get("inspection", "team"))) == 730, "incomplete history")
        latest = s.last

        def previous(kind, key):
            return next(reversed(list(s.get(kind, key))), None)

        times = [[], []]
        reads = (previous, latest)
        before = s.conn.total_changes
        for i in range(26):
            for mode in (0, 1) if i % 2 == 0 else (1, 0):
                s.last = reads[mode]
                start = perf_counter_ns()
                result = tick(s)
                elapsed = perf_counter_ns() - start
                require(result == {"created": 0} and s.conn.total_changes == before, "not quiet")
                if i >= 2:
                    times[mode].append(elapsed)
        return [round(median(arm) / 1000, 1) for arm in times]


if __name__ == "__main__":
    print("Synthetic quiet tick, median microseconds [previous, latest]", compare())
