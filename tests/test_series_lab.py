import json
import subprocess
import sys

import pytest

from nivri.series_lab import investigate


def sample(start, count, offset=0):
    return (
        "step,reading,change\n"
        + "".join(f"{i},{i**3 + offset},{i**3 - (i - 1) ** 3}\n" for i in range(start, start + count))
    ).encode()


def test_recurrence_and_untouched_trial():
    train = sample(1, 24)
    good = sample(40, 10, 12)
    bad = good.replace(b",64012,", b",64013,")
    a, b = [investigate(train, x) for x in (good, bad)]
    assert a["tool"] == b["tool"]
    assert a["decision"] == "review" and b["decision"] == "stop"
    assert any("p[" in m["expression"] for m in a["rules"])
    assert b["failures"][0]["row"] == 3
    assert a["mutations"] == len(a["rules"])
    assert subprocess.check_output(
        [sys.executable, "-I", "-S", "-c", a["tool"]], input=json.dumps([[0, 0, 0], [1, 2, 2]]).encode()
    )


def test_invalid_and_replayed():
    a = sample(1, 24)
    for b in [
        a,
        sample(5, 10),
        sample(40, 10).replace(b"reading", b"other"),
        sample(40, 10).replace(b"64000", b"inf"),
        b"x,y\n0,1",
    ]:
        with pytest.raises(ValueError):
            investigate(a, b)


def test_no_code_from_headers():
    label = b"__import__('os')"
    report = investigate(*(sample(i, 18).replace(b"reading", label) for i in (1, 40)))
    assert label.decode() not in report["tool"]


def test_quiet_and_rejected():
    def rows(start):
        return (
            "x,y\n" + "".join(f"{i**3},{(i * 11) % 17}\n" for i in range(start, start + 21))
        ).encode()

    assert investigate(rows(1), rows(40))["decision"] == "quiet"
    first = sample(1, 24).replace(b",13824,", b",13829,")
    assert investigate(first, sample(40, 10))["rejected"]


def test_replace_run_specific_fit_before_fresh_trial():
    def series(scale):
        return (
            "time,x,y,z\n"
            + "".join(f"{i},{scale * i},{i**3},{scale * i - i**3}\n" for i in range(1, 23))
        ).encode()

    a, b, c = map(series, [3, 7, 13])
    assert investigate(a, b)["decision"] == "stop"
    report = investigate(a, c, counterexample=b)
    assert report["decision"] == "review"
    assert any(r["refuted_by"] == "counterexample" for r in report["rejected"])
    assert any(r["column"] == 1 and "r[3]" in r["expression"] for r in report["rules"])
    with pytest.raises(ValueError):
        investigate(a, b, counterexample=b)
