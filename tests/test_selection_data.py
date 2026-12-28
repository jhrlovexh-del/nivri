"""Choice of method must follow explicit goals, source identity, bounds and missing values."""

import pytest

from nivri import selection_data as data

TABLE = "方案,来源,工期(天),费用(元),覆盖率(%)\n甲,账单A,5,301,98\n乙,测量B,5,300,95\n丙,测量B,4,260,88"
GOAL = "请选出工期不超过5天、费用不超过300元且覆盖率最高的方案。初选甲。"


def solve(raw=TABLE, goal=GOAL):
    task = data.prepare(goal, raw)
    return data.certified(task)


def test_exhaustive_small_contenders_and_off_by_one_money_time_limits(monkeypatch):
    from itertools import product

    times = ["4", "5", "6", "?"]
    costs = ["290", "300", "301", "?"]
    qualities = ["?", "94", "95", "96"]
    checks = 0
    for rel in ("小于", "不超过", "大于", "不少于", "等于"):
        for direction in ("最低", "最高"):
            for a, b, c in product(times, costs, qualities):
                goal = f"请选出工期{rel}120小时、费用不超过300元且覆盖率{direction}的方案"
                raw = TABLE.replace("4,260,88", f"{a},{b},{c}")
                task = data.prepare(goal, raw)
                answer = data.certified(task)
                permuted = data.prepare(
                    goal, "\n".join([raw.splitlines()[0], *reversed(raw.splitlines()[1:])])
                )
                other = data.certified(permuted)
                assert (answer["decision"], set(answer["shortlist"]), answer["issues"]) == (
                    other["decision"],
                    set(other["shortlist"]),
                    other["issues"],
                )
                checks += 1
    assert checks == 640
    monkeypatch.setattr(data, "independently", lambda t: (["甲"], {}))
    with pytest.raises(ValueError, match="两种核算"):
        data.certified(data.prepare(GOAL, TABLE))


def test_source_bound_edges_beat_a_preferred_but_invalid_option():
    task = data.prepare(GOAL, TABLE)
    answer = data.judge(task)
    assert answer["decision"] == "乙" and answer["shortlist"] == ["乙"]
    assert answer["disqualified"] == ["甲"]
    assert answer["issues"] == {} and task.preference == "甲"
    assert answer["why"]["甲"] == ["R1C2"]
    assert answer["reserve"] == ["丙"]
    assert answer["sources"] == 2 and len(task.facts) == 9
    assert solve(TABLE.replace("301", "300"))["decision"] == "甲"
    assert (
        solve(goal="请在费用不超过300元、工期不超过120小时的条件下，选出覆盖率最高的方案。")["decision"]
        == "乙"
    )
    assert solve(goal="帮我选择覆盖率不低于80%且费用最低的方案")["decision"] == "丙"


def test_material_unknowns_stop_the_decision_but_irrelevant_unknowns_do_not():
    # A cheaper contender cannot beat the best feasible quality even if its missing duration is short.
    hidden = TABLE.replace("4,260,88", "?,260,88")
    assert solve(hidden)["decision"] == "乙"
    assert solve(TABLE.replace("301,98", "301,?"))["decision"] == "乙"
    for value in ("?", "95", "96"):
        pending = solve(hidden.replace(",88", "," + value))
        assert pending["decision"] == "待补证" and "工期" in pending["issues"]["丙"]
    tied = solve(TABLE.replace("260,88", "260,95"))
    assert tied["decision"] == "并列" and tied["shortlist"] == ["乙", "丙"]
    assert solve(goal="选出工期小于4天且费用最低的方案")["decision"] == "均不满足"


def test_copying_does_not_create_a_second_witness_and_conflict_does_not_average_away():
    repeat = TABLE + "\n乙,测量B,5,300,95"
    assert solve(repeat)["sources"] == 2 and solve(repeat)["decision"] == "乙"
    for source in ("测量B", "新账单"):
        changed = solve(TABLE + f"\n乙,{source},5,350,95")
        assert changed["decision"] == "待补证" and "费用" in changed["issues"]["乙"]


@pytest.mark.parametrize(
    "text",
    [
        "例如" + GOAL,
        "先不要执行，" + GOAL,
        "能不能" + GOAL,
        "如果预算合适就" + GOAL,
        GOAL + "再把结果发出",
        "请选出费用不超过3天且覆盖率最高的方案",
        "选出工期不超过2且覆盖率最高的方案",
        "推荐费用最低且覆盖率最高的方案",
        "选出费用低于1 0元并且覆盖率最高的方案",
        "选出工期不超过3天、工期大于4天且费用最低的方案",
        GOAL.replace("初选甲", "初选新人"),
    ],
)
def test_no_unparsed_hold_condition_dimension_or_preference(text):
    with pytest.raises(ValueError):
        data.prepare(text, TABLE)


@pytest.mark.parametrize(
    "change",
    [
        ("覆盖率(%)", "工期(天)"),
        ("301", "=300+1"),
        ("95", "0.0.5"),
        ("95", "101"),
        ("测量B", ""),
        ("甲", "=X"),
        ("5,300", "5"),
        ("301", "NaN"),
        ("5,301", "-1,301"),
    ],
)
def test_table_parser_cannot_invent_fields_clip_invalid_numbers_or_run_formulas(change):
    with pytest.raises(ValueError):
        data.prepare(GOAL, TABLE.replace(*change))
