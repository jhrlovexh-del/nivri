"""Counterexamples must separate valid alternative programs, not encode a known answer."""

import copy
import itertools
import operator
import subprocess
import sys

import pytest

from nivri import check_program as cp
from nivri import check_search as cs


def varied():
    # Same output on both seeds for each of the plausible relations A-B and A-C.
    rows = [(30, 4, 4), (29, 3, 3)]
    return [[0, a, b, c, 0, None, a - b, 2] for a, b, c in rows]


def test_probes_are_unlabeled_and_old_equivalences_do_not_grant_a_trial():
    initial = varied()
    alternatives = [[0, 26, 7, 4], [0, 25, 3, 3], [0, 26, 2, 8], [0, 16, 11, 13]]
    result = cp.fit(initial, alternatives)
    assert result["state"] == "ambiguous" and result["program"] is None
    requests = [x for x in result["ask"] if x[0] == "value" and x[1] == 0]
    assert requests
    assert all(alternatives[q[-1]][2] != alternatives[q[-1]][3] for q in requests)
    assert cp.fit(initial + [[0, 30, 4, 4, 0, None, 25, 2]], alternatives)["state"] == "conflict"
    assert cp.fit(initial, [])["program"] is None


def test_unknown_labels_and_invalid_worker_inputs_are_never_coerced(tmp_path):
    with pytest.raises(ValueError):
        cp.fit([[0, True, 2, 3, 1, 20, 3, 1]], [])
    with pytest.raises(ValueError):
        cp.fit([[0, 5, 2, 3, 1, 20, 3, 1]], [[0, 2, 3, 1, 4]])
    with pytest.raises(ValueError):
        cp.run(
            {"value": [[1, 0, 0, 0]] * 6, "direction": [0, 1, 2, 3], "missing": 2},
            [[0, 3, 1, 0, 0, "3"]],
        )
    sentinel = tmp_path / "never"
    bad = {"op": "exec", "file": str(sentinel)}
    with pytest.raises(ValueError):
        cs.isolate(bad)
    assert not sentinel.exists()


def test_wrong_anchor_competing_answers_and_budget_fall_back(monkeypatch):
    x = cs.shape(0, 101, 2, 0, 1, 103)
    x.update(kind=3)
    with pytest.raises(ValueError):
        cs.checked(dict(x, kind=0, b=105))
    original = cs.bc.solve
    monkeypatch.setattr(cs.bc, "solve", lambda c: dict(original(c), decision="证据不足"))
    with pytest.raises(ValueError):
        cs.checked(x)

    def timeout(*args, **opts):
        assert args[0][:4] == [sys.executable, "-I", "-B", "-S"] and opts["timeout"] <= 4
        assert "PATH" not in opts["env"] and opts["close_fds"] is True
        raise subprocess.TimeoutExpired("worker", 0)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(ValueError, match="超时"):
        cs.isolate(dict(op="fit", rows=varied(), pool=[]))


def test_synthesis_does_not_have_a_fixed_formula_for_each_kind():
    comparisons = [operator.gt, operator.ge, operator.lt, operator.le]
    order = [1, 3, 2, 0]
    examples = []
    for i in range(6):
        for op, (a, b, c) in itertools.product(
            range(4), [(17, 2, 1), (42, 3, 4), (20, 8, 2), (36, 5, 5)]
        ):
            value = a + b if i in (0, 1, 2) else a - b - c + 1
            for limit in [value - 1, value, value + 1, None]:
                label = 1 if limit is None else int(comparisons[order[op]](value, limit))
                examples.append([i, a, b, c, op, limit, value, label])
    chosen = cp.fit(examples, [])
    assert chosen["state"] == "unique"
    spec = chosen["program"]
    assert spec["direction"] == order and spec["missing"] == 1
    assert cp.run(spec, [[0, 201, 7, 2, 0, 208], [4, 102, 3, 4, 3, None]]) == [[208, 1], [96, 1]]
    changed = copy.deepcopy(spec)
    changed["value"][0][0] = 2
    with pytest.raises(ValueError):
        cp.run(changed, [[0, 20, 3, 1, 1, None]])
