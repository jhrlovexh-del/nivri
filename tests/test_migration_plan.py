import pytest

from scripts import migration_plan
from scripts.migration_plan import challenge, plan


def test_consolidation_preserves_archive_and_rejects_partial_history(monkeypatch):
    tip = migration_plan.ARCHIVE_TIP
    paths = {tip: ["base", "early", tip], "live": ["base", "new"]}
    monkeypatch.setattr(migration_plan, "first_parent_history", lambda root, end: paths[end])
    expected = ["base", "early", tip, "new"]
    assert migration_plan.release_path("base", "live") == expected
    paths["live"] = ["base", "early", "new"]
    with pytest.raises(ValueError, match="Unexpected split"):
        migration_plan.release_path("base", "live")
    paths["live"] = expected
    assert migration_plan.release_path("base", "live") == expected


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
