"""A generated plan must explain every requested answer. The oracle is not shared with discovery."""

from itertools import combinations

import pytest

from nivri.relation_plan import compile_plan, execute
from nivri.relations import compare, isolated, summarize
from scripts.inspect_relations import traverse


def test_mixed_cover_beats_both_single_direction_plans():
    data = dict(
        size=7,
        edges=[[0, 2], [2, 4], [1, 3], [3, 2], [4, 2], [6, 5]],
        queries=[[0, 2], [0, 4], [0, 3], [1, 5], [2, 5], [6, 5], [0, 2]],
    )
    plan = compile_plan(data)
    assert plan["steps"] == [["forward", 0, [0, 1, 2, 6]], ["reverse", 5, [3, 4, 5]]]
    result = isolated(data, plan)
    assert result["results"] == [True, True, False, False, False, True, True]
    assert result["results"] == traverse(data["edges"], data["queries"])
    with pytest.raises(ValueError):
        isolated(dict(data, edges=data["edges"][:-1]), plan)
    for broken in [
        [["forward", 0, [0]], ["forward", 0, [0]]],
        [["write", 0, [0]], ["reverse", 5, [5]]],
    ]:
        with pytest.raises(ValueError):
            execute(data, dict(plan, steps=broken))


def test_every_small_query_graph_against_independent_cover_and_truth():
    edges = [[0, 1], [2, 1]]
    possible = [[a, b] for a in range(3) for b in range(3)]
    for n in range(1, 10):
        for queries in combinations(possible, n):
            data = dict(size=3, edges=edges, queries=list(queries))
            plan = compile_plan(data)
            shortest = min(
                mask.bit_count()
                for mask in range(64)
                if all(mask & ((1 << a) | (8 << b)) for a, b in queries)
            )
            assert len(plan["steps"]) == shortest
            assert execute(data, plan)["results"] == [a == b or b == 1 for a, b in queries]


def test_bounds_and_independent_score():
    valid = dict(size=4, edges=[[1, 2]], queries=[[1, 1]])
    for item in (
        dict(size=2050),
        dict(queries=[]),
        dict(edges=[[0, 4]]),
        dict(queries=[[True, 0]]),
        dict(op="external"),
        dict(queries=[[0, 1]] * 4097),
    ):
        with pytest.raises(ValueError):
            compile_plan({**valid, **item})
    assert compare([True, False], [False, True]) == dict(
        checked=2, false_positive=[1], missed=[0], state="stop"
    )
    with pytest.raises(ValueError):
        compare([False], [0])
    a = dict(total_ns=10, quality=dict(state="pending"))
    b = dict(total_ns=1, error="timeout")
    assert summarize([dict(baseline=a, candidate=b)])["verdict"] == "stop"
