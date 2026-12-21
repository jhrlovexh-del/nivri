import json
from types import SimpleNamespace

from nivri import repair
from nivri import workshop as w


def test_stalled_behavior_restarts_from_observations(monkeypatch):
    contexts = []
    snippets = iter(["first", "cosmetic", "fixed"])

    def ask(model, instructions, data, **options):
        if options.get("schema"):
            return json.dumps(dict(cause="defect", query="str.casefold", revision="alternative"))
        if instructions.startswith("Design"):
            return "[]"
        contexts.append(data)
        return next(snippets)

    def execute(src, x, *, batch=False):
        if src == repair.TRACE:
            assert x[1] == "in"
            return dict(actual=dict(actual="wrong", steps=[{"before": 3}]))
        if batch:
            return dict(actual=[execute(src, v) for v in x])
        return dict(actual="correct" if src == "fixed" else "wrong")

    monkeypatch.setattr(w, "ask", ask)
    monkeypatch.setattr(w, "execute", execute)
    report = w.develop(
        dict(goal="derive", examples=[["in", "correct"]]),
        SimpleNamespace(model="fixture"),
        3,
        research=True,
        hypothesis="abandoned",
    )
    assert report["selected"] == 2 and report["calls"] == 6
    diagnosis = report["history"][1]["diagnosis"]
    assert diagnosis["repeated"] and diagnosis["reproduced"]
    assert "str.casefold" in contexts[-1] and "wrong" in contexts[-1]
    assert "cosmetic" not in contexts[-1] and "abandoned" not in contexts[-1]


def test_inconsistent_trace_cannot_explain_a_failure():
    def execute(*args, **kwargs):
        return dict(actual=dict(actual="inconsistent", steps=["misleading"]))

    row = dict(source="candidate", failure=dict(input=1, actual=2, expected=3))
    result = repair.explain(None, [row], [[1, 3]], execute, lambda *a, **kw: "{}", w.pack, w.digest)
    assert not result["reproduced"] and result["steps"] == "[]"
    assert not result["references"]
