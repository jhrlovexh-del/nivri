import ast
import io
import zipfile

import pytest

from nivri import backport, causal_repair, engineering, lineage, refine


def test_contextual_edits_and_unchanged_docs():
    head = 'def keep(x, y, z):\n    """Public rule."""\n    if y and z:\n        x += 1\n    if '
    tail = ":\n        return x\n    return y\n"
    source = head + "x and y and z" + tail
    left, right = head + "x and y" + tail, head + "x and z" + tail
    assert causal_repair.merge_terms(source, 5, left, right) == head + "x" + tail
    assert causal_repair.merge_terms(source, 5, left, left) is None
    fn = ast.parse(source).body[0]
    edits = list(refine.edits(source, fn, fn.body[2].test, ast.Name(id="x", ctx=ast.Load())))
    assert edits and all(
        ast.get_docstring(ast.parse(text).body[0]) == "Public rule." for _, text in edits
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("module.py", source)
    changed, _ = backport.patch(
        buf.getvalue(), "module.py", source, fn, "def keep(x,y,z): return z", preserve_doc=True
    )
    assert "Public rule." in dict(lineage.sources(changed))["module.py"]


def test_challenge_uses_positions_and_preserves_positive_context():
    pair = dict(start="a", end="b")
    matches = [dict(a=1, b=2)]
    assert engineering.delete_spans("abc", dict(value=matches), pair) == "ac"
    with pytest.raises(ValueError):
        engineering.delete_spans("abc", dict(value=matches * 2), pair)
    rows = [dict(input="abc", matches=matches), dict(input="a!", matches=[], before=dict(value="a"))]
    assert engineering.boundary_controls(dict(evidence=dict(pair=pair, observations=rows))) == [
        "b",
        "b!",
    ]


def test_workflow_suspension_cannot_enter_repair(tmp_path, monkeypatch):
    plan = dict(engine=engineering.checkpoint.engine())
    engineering.record(tmp_path, "plan.json", plan)

    def blocked(*args):
        return dict(state="suspended")

    monkeypatch.setattr(engineering, "_run", blocked)
    result = engineering.workflow(tmp_path, None, engineering.w.digest(plan), None, None, None)
    assert result["state"] == "suspended"
    with pytest.raises(ValueError, match="changed workflow"):
        engineering.workflow(tmp_path, None, "new", None, None, None)
