from nivri import priority as p


def test_constant_similarity_has_no_explanatory_power():
    xs = [p.fragments("constant a" + str(i)) for i in range(15)]
    ys = [p.fragments("constant b" + chr(97 + i)) for i in range(15)]
    assert p.variation(xs, ys) == 0
    assert p.variation(xs, xs) == 1


def test_diversify_redundant_sources_and_reallocate_skipped_slots():
    names = ["a", "b", "c", "d", "e", "f"]
    rows = [
        (str(i) * 4, str(i) * 4, str(i) * 4, chr(i + 65) * 5, chr(i + 65) * 6, chr(i + 300) * 4)
        for i in range(10)
    ]
    choices = [
        dict(input=x, output=y, distinct=10, repeated=0, score=value)
        for x, y, value in [("a", "b", 10), ("a", "c", 9), ("b", "c", 8), ("d", "e", 7), ("e", "f", 6)]
    ]
    stream = p.agenda(names, rows, choices, limit=2)
    first, estimate = next(stream)
    assert first == choices[0]
    estimate["skipped"] = True
    rest = list(stream)
    assert len(rest) == 2 and rest[0][0] == choices[3]
