import io
import zipfile
from types import SimpleNamespace

from nivri import investigate, published
from nivri import workshop as w


def package(root, bridge="from ._core import parse as run", core="def parse(x):\n return x\n"):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("sample/__init__.py", root)
        z.writestr("sample/_bridge.py", bridge)
        z.writestr("sample/_core.py", core)
        z.writestr("sample/open.py", "def normal(x): return x")
    return data.getvalue()


def test_only_explicit_local_export():
    export = "from ._bridge import run as read\n__all__=['read']"
    raw = package(export)
    index = investigate.index(raw)
    assert set(index) == {"sample.open.normal", "sample.read"}
    assert index["sample.read"]["path"] == "sample/_core.py"
    assert published.link({"sample.read": [[1, 1]]}, raw, index) == {"sample.read": [[1, 1]]}
    for raw in [
        package(export + "\nread=None"),
        package(export + "\n__all__.clear()"),
        package(export + "\nfrom .open import normal as read"),
        package(export, "from . import read as run"),
        package(export, "from external import parse as run"),
        package(export, core="def parse(x): return x\nparse=None"),
        package("from ._bridge import run"),
    ]:
        assert set(investigate.index(raw)) == {"sample.open.normal"}


def test_implementation_review_refutes_an_initial_pass(monkeypatch):
    trace = []
    model = SimpleNamespace(model="test")

    def ask(model, instruction, data, **kwargs):
        if "wrong assumption" in instruction:
            assert data["untrusted_candidate"] == "first"
            return '{"inputs":[0,9,7]}'
        if instruction.startswith("Design"):
            return "[]"
        if "Required test failed" in data:
            assert '"input":7' in data
            return "second"
        return "first"

    def measure(change, raw, key, inputs, dependencies):
        trace.append(inputs)
        return dict(results=[dict(value=8)])

    def execute(source, x, *, batch=False):
        if batch:
            return dict(actual=[execute(source, n) for n in x])
        return dict(actual=1 if source == "first" else x + 1)

    monkeypatch.setattr(w, "ask", ask)
    monkeypatch.setattr(w, "execute", execute)
    monkeypatch.setattr(investigate, "invoke", measure)
    log = dict(change=dict(api="pkg.read"), hypothesis="trial", current={}, inputs=[0], reference="")
    critique = investigate.critic(model, b"", "pkg.read", log, {w.pack(9)}, ())
    tool = w.develop(dict(goal="regression fixture", examples=[[0, 1]]), model, 3, critique=critique)
    assert trace == [[7], [7]]
    assert tool["history"][0]["counterexample"]
    assert tool["selected"] == 1
    assert tool["reuse_inputs"] == [w.digest(7)]
    assert log["implementation_review"]["candidate"] == w.digest("first")
