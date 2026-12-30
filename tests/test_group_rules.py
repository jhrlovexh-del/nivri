"""Search, independently parse, then exercise the generated file in a fresh interpreter."""

import dataclasses
import subprocess
import sys
from fractions import Fraction as F

import pytest

from nivri import group_checker as audit
from nivri import group_compiler as compiler
from nivri import group_data as data
from nivri import group_rules as rules

GOAL = "请根据项目样例，生成按测点计算有效速率的 Python 工具。"
HEADER = "测点,流量,时长,有效速率"
RAW = (
    HEADER
    + """
北,8,2,4
南,15,3,5
西,5,1,3
东,11,3,4
西,7,3,
东,9,2,
中,10,2,2
中,2,4,
新,8,1,
新,7,2,"""
)


UNIQUE = RAW.replace("西,7,3,", "西,8,4,\n西,11,3,")


def dataset(text=UNIQUE, goal=GOAL):
    return data.read(text, *data.instruction(goal))


def search(d):
    return rules.learn(d.development, d.fields, d.percent)


def test_two_rows_cannot_distinguish_ratio_of_medians_from_ratio_of_sums():
    d = dataset(RAW)
    r = search(d)
    assert r["state"] == "ambiguous" and r["remaining"] >= 2
    for name in ("sum", "median"):
        assert all(
            rules.calculate(["group", name, 0, "/", 1], item.rows, False) == item.value
            for item in d.development
        )


def test_breaks_cheap_ties_without_opening_reserved_or_future_answers():
    d = dataset()
    r = search(d)
    assert r["state"] == "chosen" and r["rule"] == ["group", "sum", 0, "/", 1]
    assert r["history"][0]["counter"]["group"] == "西"
    assert r["history"][0]["rule"] != r["rule"]
    assert [c.name for c in d.reserved] == ["东", "中"] and d.pending[0].name == "新"
    assert search(dataset(UNIQUE.replace("11,3,4", "11,3,32").replace("新,7,2", "新,7,3"))) == r
    assert all(c.name not in str(r) for c in d.reserved + d.pending)


def test_ambiguity_supplies_a_feasible_distinguishing_group():
    d = dataset(RAW.replace("5,1,3", "5,1,5").replace("西,7,3", "西,15,3"))
    r = search(d)
    assert r["state"] == "ambiguous" and r["remaining"] > 1
    point = r["question"]
    assert point and len(point["options"]) == 2
    assert len({t["value"] for t in point["options"]}) == 2
    rows = tuple(tuple(map(F, row)) for row in point["rows"])
    for t in point["options"]:
        assert all(rules.calculate(t["rule"], c.rows, False) == c.value for c in d.development)
        assert rules.calculate(t["rule"], rows, False) == F(t["value"])


def test_all_programs_agree_with_separate_ast_checker_even_on_invalid_divisors():
    rows = ((F(3, 2), F(0), F(-3), F(2)), (F(-9), F(7), F(3), F(1, 2)), (F(1), F(1), F(0), F(5)))
    for percent in (False, True):
        fields = ("号", "A", "B", "C", "D", "结果%" if percent else "结果")
        space = rules.space(4, percent)
        assert len(set(space)) == len(space) < rules.LIMIT
        assert sorted(map(rules.cost, space)) == list(map(rules.cost, space))
        for r in space:
            src = compiler.render(fields, r, ())
            parsed = audit.parse(src, fields)
            assert audit.predict(parsed, rows) == rules.calculate(r, rows, percent), r


@pytest.mark.parametrize(
    "replacement",
    [
        "__import__('os')",
        "c0[0]",
        "mean(c1, key=None)",
        "pow(c0,c1)",
        "size(c3)",
        "sum(c0) + 4",
        "(lambda: 0)()",
    ],
)
def test_parser_rejects_unexpected_syntax(replacement):
    d = dataset()
    src = compiler.render(d.header, search(d)["rule"], ())
    with pytest.raises(ValueError):
        audit.predict(
            audit.parse(src.replace("return sum(c0) / sum(c1)", "return " + replacement), d.header),
            d.development[0].rows,
        )
    with pytest.raises(ValueError):
        compiler.render(d.header, [replacement], ())


@pytest.mark.parametrize(
    "raw",
    [
        RAW.replace("西,7,3,", "西,7,3,9"),
        RAW.replace("西,7,3,", "西,7,0.0.,"),
        RAW.replace("西,7,3,", "西,,3,"),
        RAW.replace("北,8,2,4", "北,15,3,4"),
        RAW.replace("东,11,3,4", "东,7,3,3").replace("东,9,2,", "东,5,1,"),
        RAW.replace("南,15,3,5", "南,15,3,"),
        RAW.replace("南,15,3,5", "=南,15,3,5"),
        RAW.replace("流量", "时长"),
        RAW.replace("北,8,2,4", "北,8,2,1/0"),
        RAW.replace("北,8,2,4", "北,8,2,NaN"),
        RAW.replace("时长", "x');print(1)"),
        RAW.replace("北,8,2,4", "北,8,2,2e99"),
    ],
)
def test_invalid_records_have_no_degraded_mode(raw):
    with pytest.raises(ValueError):
        dataset(raw)


def test_no_made_up_constants_or_unknown_algorithm():
    d = dataset()
    fixed = tuple(dataclasses.replace(c, value=F(6)) for c in d.development)
    assert search(dataclasses.replace(d, development=fixed))["state"] == "constant"
    assert search(dataset(RAW.replace("北,8,2,4", "北,8,2,1234567")))["state"] == "unexplained"
    assert rules.calculate(["single", "sum", 0], ((F(1, 10),), (F(2, 10),)), False) == F(3, 10)


def launch(tmp_path, source, raw, *args):
    f = tmp_path / "measure.py"
    f.write_text(source, encoding="utf8")
    return subprocess.run(
        [sys.executable, "-I", "-B", str(f), *args],
        cwd=tmp_path,
        input=raw.encode("utf8"),
        capture_output=True,
        timeout=10,
    )


def test_portable_output_runs_and_has_no_partial_success(tmp_path):
    d = dataset()
    src = compiler.render(d.header, search(d)["rule"], [(((3, 2),), "3/2")])
    assert launch(tmp_path, src, "", "--check").stdout.strip() == b"OK"
    raw = "测点,流量,时长\n新,8,1\n新,7,2\n测点2,1,3\n"
    result = launch(tmp_path, src, raw)
    assert result.returncode == 0 and result.stdout.decode() == "测点,有效速率\n新,5\n测点2,1/3\n"
    for bad in (raw + "坏,1,0", raw + "坏,-,2", raw.replace("流量,时长", "时长,流量")):
        result = launch(tmp_path, src, bad)
        assert result.returncode and not result.stdout
