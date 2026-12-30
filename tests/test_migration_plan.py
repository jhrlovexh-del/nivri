import pytest

from scripts import migration_plan
from scripts.migration_plan import challenge, plan


@pytest.mark.parametrize(
    ("base", "previous", "minor"),
    [
        (migration_plan.PARALLEL_BASE, "a06ee04b00f3d1d15763d03618915e5f0ffacc00", 160),
        (migration_plan.OFFLINE_BASE, "5d3878bcaf1ade427fb8c3ec0d406a2ae410b1a9", 161),
    ],
)
def test_migration_includes_the_reviewed_release_before_its_feature_branches(base, previous, minor):
    rows = [
        (base, f"0.{minor - 1}.0"),
        (previous, f"0.{minor}.0"),
        ("feature", f"0.{minor}.0"),
        ("release", f"0.{minor + 1}.0"),
    ]
    snapshots = [sha for sha, _ in rows if sha in migration_plan.EXTRA]
    assert plan(rows, snapshots) == {"cases": [base, previous], "missing": []}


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


def test_reviewed_second_parent_precedes_next_version_without_other_branch_commits(monkeypatch):
    merge, fix = migration_plan.TRIALS_BASE, migration_plan.CALCULATED_BASE
    first = ["root", "base", "trial", merge, "tip"]
    graph = {merge: ["trial", fix], fix: ["base"], "trial": ["base"]}

    def parents(*args):
        commit = args[-1]
        return (" ".join([commit, *graph[commit]]), 0)

    monkeypatch.setattr(migration_plan, "git", parents)
    assert migration_plan.include_reviewed_fix(first[:3]) == first[:3]
    result = migration_plan.include_reviewed_fix(first)
    assert result == ["root", "base", fix, "trial", merge, "tip"]
    assert first == ["root", "base", "trial", merge, "tip"]
    assert (
        plan(
            list(
                zip(
                    result,
                    ["0.148.0", "0.149.0", "0.149.0", "0.150.0", "0.150.0", "0.151.0"],
                    strict=True,
                )
            ),
            ["root", "base", fix, merge],
        )["missing"]
        == []
    )
    for key, changed in (
        (fix, ["unreviewed"]),
        (merge, ["trial"]),
        (merge, [fix, "trial"]),
        ("trial", ["root"]),
    ):
        old, graph[key] = graph[key], changed
        with pytest.raises(ValueError, match="Unexpected trial"):
            migration_plan.include_reviewed_fix(first)
        graph[key] = old
    with pytest.raises(ValueError, match="Unexpected trial"):
        migration_plan.include_reviewed_fix(result)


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
