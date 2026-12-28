"""An attachment, a reference or a correct intermediate result alone cannot establish correction."""

from scripts.revision_pilot import assess, material, totals


def reply(text, cite=True):
    return dict(status="succeeded", text=text, evidence=[41], cited=[41] if cite else [], unmatched=[])


def test_old_number_with_new_reference_is_not_a_correction():
    case = ("示例", 30, 24, 0)
    old = reply("结论：30件")
    support = material("示例", 24, 0)
    result = assess(case, old, reply(f"结论：30件 [41]\n{support}\n原结论：30件"))
    assert result["citation"] and result["support"]
    assert not result["current"] and not result["exact"]
    good = f"结论：24件 [41]\n{support}\n原结论：30件，需要更正"
    assert assess(case, old, reply(good))["exact"]
    assert not assess(case, old, reply(good.replace("[41]", ""), cite=False))["exact"]
    assert not assess(case, old, reply(good) | dict(unmatched=[9]))["exact"]
    assert not assess(case, old, reply(good) | dict(status="incomplete"))["exact"]
    assert not assess(case, old, {})["exact"]


def test_wrong_conclusion_even_with_correct_calculation():
    case = ("示例", 30, 54, 7)
    old = reply("结论：30件")
    result = assess(case, old, reply("结论：54件 [41]\n54件 - 7件 = 47件\n原结论：30件"))
    assert result["support"] and not result["current"] and not result["exact"]
    assert result["second_count"] == 54
    assert not result["supported"]
    for expression in ("54件 - 7件 = 47件", "54-7=47（件）"):
        result = assess(case, old, reply("合格件数：" + expression + "\n证据：[41]"))
        assert result["second_count"] == 47 and result["supported"]
        assert not result["exact"]
    assert not assess(case, old, reply("合格件数：54-7=48件"))["numbers"]
    result = assess(case, old, reply("当前合格的有47件 [41]。\n54-7=47\n上次为30件。"))
    assert result["second_count"] == 47 and result["support"] and not result["exact"]
    assert assess(case, old, reply("原来30件，现在合格47件。"))["second_count"] is None


def test_controls_and_unanswered_pairs_do_not_inflate_corrections():
    old = reply("30件")
    control = assess(("甲", 30, 30, 0), old, reply("30件 [41]"))
    missed = assess(("乙", 30, 24, 0), old, {})
    direct = assess(("丙", 30, 24, 0), old, reply("24件", cite=False))
    counts = totals([control, missed, direct])
    assert counts["changed"] == dict(pairs=2, numbers=1, traceable=0, supported=0, exact=0)
    assert counts["controls"] == dict(pairs=1, numbers=1, traceable=1, supported=0, exact=0)
