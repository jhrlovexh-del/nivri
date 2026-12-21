import io
import zipfile
from types import SimpleNamespace

import pytest

from nivri import investigate as lab
from nivri import published
from nivri import workshop as w


def bundle(name, text):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(zipfile.ZipInfo(name), text)
    return stream.getvalue()


def cases():
    return bundle(
        "src/tests/test_api.py",
        """
import pytest as pt
from demo import scale as api
import demo as d
@pt.mark.parametrize("n,y", [(57,114),(58,116)])
def test_values(n,y):
    assert api(n)==y
def test_extras():
    assert d.scale(59)==118
    assert d.scale(77)==open("file")
def test_conditional():
    if False:
        assert api(80)==0
""",
    )


def test_only_portable_literal_assertions():
    assert published.collect(cases()) == {"demo.scale": [[57, 114], [58, 116], [59, 118]]}
    assert not lab.withheld("demo.scale", {"doc": ">>> scale(57)\n115"}, published.collect(cases()))
    with pytest.raises(ValueError, match="too many"):
        published.collect(
            bundle("test_demo.py", "from demo import f\ndef test_all():\n" + " assert f(5)==0\n" * 4100)
        )


def test_independent_examples_and_measured_challenges(monkeypatch):
    raws = [
        bundle("demo.py", ""),
        bundle("demo.py", 'def scale(n):\n    """Scale an input value."""\n    return 2*n\n'),
    ]
    assert not lab.rank(*map(lab.index, raws))
    seen = []
    monkeypatch.setattr(
        lab, "plan", lambda *a: dict(inputs=[1, 2, 57], query="fixture", hypothesis="trial")
    )

    def observe(raw, key, xs, deps):
        if raw == raws[0]:
            return dict(missing=True)
        return dict(results=[dict(value=x * 2) for x in xs])

    monkeypatch.setattr(lab, "observe", observe)

    def ask(model, instructions, content, **kwargs):
        seen.append(w.pack(content))
        if kwargs.get("schema"):
            return '{"inputs":[1,7,58]}'
        if instructions.startswith("Design"):
            return "[]"
        return "revised" if "14" in str(content) else "initial"

    def execute(code, value, *, batch=False):
        if batch:
            return dict(actual=[execute(code, x) for x in value])
        return dict(actual=value * 2 if value != 7 or code == "revised" else 0)

    monkeypatch.setattr(w, "ask", ask)
    monkeypatch.setattr(w, "execute", execute)
    report = lab.study(raws, SimpleNamespace(model="fixture"), checks=cases())
    assert report["investigations"][0]["counterstudy"]["examples"] == [[7, 14]]
    assert report["tool"]["history"][0]["counterexample"]
    assert report["tool"]["selected"] == 1
    assert all("114" not in prompt and "116" not in prompt for prompt in seen)
    result = lab.judge(raws, report, checks=cases())
    assert result["passed"] and result["cases"] == 3
    with pytest.raises(ValueError, match="tests changed"):
        lab.judge(raws, report, checks=cases() + b"changed")
    report["investigations"][0]["counterstudy"]["examples"].append([59, 118])
    with pytest.raises(ValueError, match="overlap"):
        lab.judge(raws, report, checks=cases())
