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


def test_resolve_only_unambiguous_static_exports():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(
            "garden/__init__.py",
            "from .bridge import leaf as show\nfrom .a import leaf as maybe\nfrom .b import leaf as maybe\nfrom .bridge import loop",
        )
        archive.writestr("garden/bridge.py", "from .a import leaf\nfrom . import loop")
        for mod in ("a", "b"):
            archive.writestr("garden/" + mod + ".py", "def leaf(x): return x")
    raw = buf.getvalue()
    tests = {
        "garden.show": [[1, 1]],
        "garden.maybe": [[2, 2]],
        "garden.loop": [[3, 3]],
        "other.leaf": [[4, 4]],
    }
    assert published.link(tests, raw, lab.index(raw)) == {"garden.a.leaf": [[1, 1]]}


def test_positional_calls_preserve_arity_and_distinguish_one_array():
    raw = bundle(
        "garden.py",
        'def join(left,right,optional=None):\n    """A fixture with two required arguments."""\n    return left + right\n',
    )
    tests = bundle(
        "test_garden.py",
        """
import garden
import pytest
@pytest.mark.parametrize("a,b,want",[(1,2,3),(2,5,7)])
def test_pair(a,b,want):
    assert garden.join(a,b)==want
def test_one():
    assert garden.join([1,2])==100
""",
    )
    after = lab.index(raw)
    suite = published.link(published.collect(tests), raw, after)
    assert suite == {"garden.join": [[[1, 2], 3], [[2, 5], 7]]}
    record = lab.rank({}, after, suite)[0]
    assert record["parameters"] == ["left", "right"]
    assert lab.call_spec(record)[1]["minItems"] == 2
    assert not lab.valid_input(record, [1])
    assert lab.literal_cases("garden.join", ">>> join(2,5)\n7", 2) == [[[2, 5], 7]]
    assert all(len(x) == 2 for x in lab.variations([[1, 2]], set(), 2))
    with pytest.raises(ValueError, match="shape"):
        lab.invoke(record, raw, "garden.join", [[1]], ())


def test_research_reuses_code_but_cannot_reuse_prior_assessments(tmp_path, monkeypatch):
    from nivri import tool_library as lib

    path = tmp_path / "scope.db"
    model = SimpleNamespace(model="fixture")
    monkeypatch.setattr(
        lab,
        "plan",
        lambda *a: dict(inputs=[1, 2, 3], prediction=2, query="fixture", hypothesis="trial"),
    )

    def observe(raw, key, inputs, deps):
        return (
            dict(results=[dict(value=x * 2) for x in inputs]) if raw != before else dict(missing=True)
        )

    before = bundle("old.py", "")
    monkeypatch.setattr(lab, "observe", observe)

    def execute(code, x, *, batch=False):
        if batch:
            return dict(actual=[execute(code, v) for v in x])
        return dict(actual=x * 2)

    monkeypatch.setattr(w, "execute", execute)
    monkeypatch.setattr(w, "ask", lambda m, i, d, **kw: "[]" if i.startswith("Design") else "first")
    first = [
        before,
        bundle(
            "a.py",
            'def f(n):\n    """First public documentation.\n\n    >>> f(90)\n    180\n    """\n    pass\n',
        ),
    ]
    second = [
        before,
        bundle(
            "b.py",
            'def g(n):\n    """Another public interface.\n\n    >>> g(120)\n    240\n    """\n    pass\n',
        ),
    ]
    report = lab.study(first, model, library=path)
    assert lab.judge(first, report, library=path)["transfer"]["registered"]
    monkeypatch.setattr(w, "develop", lambda *a, **kw: pytest.fail("generated duplicate"))
    reuse = lab.study(second, model, library=path)
    assert reuse["transfer"]["mode"] == "reuse"
    with pytest.raises(ValueError, match="different research library"):
        lab.judge(second, reuse, library=tmp_path / "other.db")
    with pytest.raises(ValueError, match="same library"):
        lab.judge(second, reuse)
    assert lab.judge(second, reuse, library=path)["passed"]
    assert not lab.judge(second, reuse, library=path)["passed"]
    with lib.library(path) as db:
        assert len(list(lib.candidates(db))) == 1
        db.execute("UPDATE versions SET state='disabled'")
    with pytest.raises(ValueError, match="disabled"):
        lab.judge(second, reuse, library=path)
