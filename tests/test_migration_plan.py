import pytest

from scripts.migration_plan import challenge, plan


def test_hidden_release_and_return_to_same_version():
    rows = list(zip("abcdef", ["1.0.0", "1.1.0", "1.1.0", "1.0.0", "1.2.0", "1.3.0"], strict=True))
    assert plan(rows, ["a", "e"]) == {
        "cases": ["a", "e"],
        "missing": [
            {"version": "1.1.0", "first": "b", "proposed": "c"},
            {"version": "1.0.0", "first": "d", "proposed": "d"},
        ],
    }
    assert plan(rows, list("abcde")) == {"cases": list("abcde"), "missing": []}


@pytest.mark.parametrize("pins", [[], ["b"], ["a", "x"], ["a", "b", "b"], ["a", "c", "b"]])
def test_refuse_ambiguous_approvals(pins):
    with pytest.raises(ValueError):
        plan([(s, "1.2.0") for s in "abc"], pins)


def test_unchanged_version_needs_no_new_pin():
    assert plan([("a", "1.2.0"), ("b", "1.2.0")], ["a"])["missing"] == []
    with pytest.raises(ValueError):
        plan([("a", "1.2.0"), ("b", "unknown")], ["a"])


def test_generate_and_run_missing_snapshot_experiments():
    rows = list(zip("abcde", ["1.0.0", "1.1.0", "1.1.0", "1.2.0", "1.3.0"], strict=True))
    report = challenge(rows, list("abcd"))
    assert [len(t["gaps"]) for t in report["trials"]] == [0, 0, 1]
    assert report["trials"][-1]["gaps"][0]["proposed"] == "d"
    assert "trials" not in challenge(rows, ["a"])
