import ast

import pytest

from nivri import lineage


def test_history_catches_new_version_fork_and_moved_renamed_function():
    old = ast.parse("def a(x):\n y = x.strip()\n return y.lower() if y else x").body[0]
    new = ast.parse("def b(s):\n t = s.strip()\n return t.lower() if t else s").body[0]
    exact, shape, size = lineage.fingerprints(old)
    assert size >= 18
    history = dict(names=["old-project"], shapes=[shape, exact])
    for name in ["OLD.project", "team/old_project@revision:other"]:
        with pytest.raises(ValueError, match="known project"):
            lineage.check(history, name)
    with pytest.raises(ValueError, match="known project"):
        lineage.check(history, "fork", relatives=["team/old_project"])
    with pytest.raises(ValueError, match="known implementation"):
        lineage.check(history, "new", node=new)
    assert old.body[0].targets[0].id == "y"
