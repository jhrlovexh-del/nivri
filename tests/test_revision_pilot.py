"""An attachment, a reference or a correct intermediate result alone cannot establish correction."""

from scripts.revision_pilot import assess, material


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
    result = assess(case, old, reply("当前合格的有47件 [41]。\n54-7=47\n上次为30件。"))
    assert result["second_count"] == 47 and result["support"] and not result["exact"]
    assert assess(case, old, reply("原来30件，现在合格47件。"))["second_count"] is None
