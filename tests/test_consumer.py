import io
import zipfile
from types import SimpleNamespace

import pytest

from nivri import consumer as c
from nivri import investigate as inv
from nivri import workshop as w


def archive(filename, text):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as out:
        out.writestr(zipfile.ZipInfo(filename), text)
    return data.getvalue()


def client():
    return archive(
        "test_usage.py",
        "from sample import score\ndef test_client():\n"
        + "".join(f" assert score({i}) == {abs(i)}\n" for i in range(-8, 8)),
    )


def releases():
    return [
        archive(
            "sample.py", f'def score(x):\n    """Return the score of a reading."""\n    return {body}\n'
        )
        for body in ("abs(x)", "x")
    ]


def test_only_observed_consumer_change_can_trigger_development(monkeypatch, tmp_path):
    before, after = releases()
    raw = client()
    model = SimpleNamespace(model="local")
    state = {"mode": "ok"}

    def invoke(change, blob, key, inputs, deps):
        return dict(
            results=[
                dict(value=x if blob == after and state["mode"] == "break" else abs(x)) for x in inputs
            ]
        )

    monkeypatch.setattr(inv, "invoke", invoke)
    prompts = []

    def ask(model, prompt, data, **kw):
        prompts.append(data)
        if "Diagnose" in prompt:
            return '{"hypothesis":"original","query":"reading"}'
        if "counterexamples" in prompt:
            return '{"inputs":[109,-125]}'
        return "[]" if prompt.startswith("Design") else "independent"

    monkeypatch.setattr(w, "ask", ask)

    def execute(code, x, *, batch=False):
        if batch:
            return dict(actual=[execute(code, a) for a in x])
        return dict(actual=abs(x))

    monkeypatch.setattr(w, "execute", execute)
    assert "tool" not in c.study([before, after], model, (), raw)
    assert not prompts
    state["mode"] = "break"
    path = tmp_path / "library"
    report = c.study([before, after], model, (), raw, path)
    _, visible, hidden = next(c.partitions(before, raw))
    assert prompts[0]["expected"] == visible
    assert set(report["investigations"][0]["inputs"]).isdisjoint(x for x, _ in hidden)
    with pytest.raises(ValueError, match="changed"):
        c.judge([before, after], report, (), raw + b"edited", path)
    outcome = c.judge([before, after], report, (), raw, path)
    assert outcome["passed"] and outcome["affected"] and outcome["controls"]
    assert not c.judge([before, after], report, (), raw, path)["passed"]
    report["tool"]["conjectures"].append(hidden[0])
    with pytest.raises(ValueError, match="overlap"):
        c.judge([before, after], report, (), raw, path)


def test_no_counterfactual_claim_when_all_cases_change(monkeypatch):
    before, after = releases()
    raw = client()
    monkeypatch.setattr(
        inv,
        "invoke",
        lambda change, blob, key, inputs, deps: dict(
            results=[dict(value=abs(x) + (1 if blob == after else 0)) for x in inputs]
        ),
    )
    change, visible, hidden = next(c.partitions(before, raw))
    log = dict(change=change, commitment=w.digest(hidden), counterstudy=dict(examples=[]))
    tool = dict(
        selected=0, history=[dict(source="fixture")], image=w.IMAGE, examples=visible, conjectures=[]
    )
    report = dict(
        **c.fingerprint([before, after], raw, ()), selected=0, investigations=[log], tool=tool
    )
    assert not c.judge([before, after], report, (), raw)["passed"]
