import ast

import pytest

from nivri import autonomous, temporal
from scripts import engineering_orca


def test_contract_inference_includes_related_shapes_and_preserves_controls():
    src = "def parse(x):\n    # YYYY-MM-DD\n    # YYYYMMDD\n    # YYYY\n    return x\n"
    node = ast.parse(src).body[0]
    fmt = temporal.shape("1981-02-29")
    forms = temporal.family(src, node, fmt)
    examples = {
        x: temporal.oracle("date", x) for x in ("1981-02-29", "1980-02-29", "2001-03-01", "2002-04-01")
    }
    examples.update({x.replace("-", ""): y for x, y in examples.items()})
    _, method, signature, spans = next(temporal.constructors("date", examples, ["1981-02-29"]))
    _, _, supported = temporal.guards(signature, spans, src, node, examples, method, "date")
    assert "########" in forms and set(supported) == {"########", "####-##-##"}
    baseline = {"x": ["date", "a"], "y": ["date", "b"]}
    after = {"x": ["error", "Bad"], "y": ["error", "Bad"]}
    judgment = autonomous.evaluate({"x": None, "y": ["date", "b"]}, baseline, after)
    assert judgment["fixed"] == ["x"] and judgment["regressions"] == ["y"]


def test_unknown_delivery_slot_cannot_be_reissued(tmp_path, monkeypatch):
    from nivri import workshop as w

    target = dict(agent="local", name="one", id="001")
    row = dict(target=target, position=1, request="r")
    plan = dict(rows=[row], terminal=w.digest("h"))
    (tmp_path / "plan.json").write_text(w.pack(plan))
    (tmp_path / "r").mkdir()
    monkeypatch.setattr(engineering_orca, "inventory", lambda *_: ([target], "h", [], {}))
    monkeypatch.setattr(engineering_orca, "orca", lambda *_a, **_k: pytest.fail("duplicate"))
    engineering_orca.execute(tmp_path, None, None, w.digest(plan), [1], [1], False)
    with pytest.raises(ValueError):
        engineering_orca.execute(tmp_path, None, None, "other", [1], [1], False)
