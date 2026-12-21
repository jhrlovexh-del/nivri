import io
import zipfile
from types import SimpleNamespace

import pytest

from nivri import investigate as lab
from nivri import workshop as w


def archive(body):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as f:
        f.writestr("demo.py", body)
    return stream.getvalue()


def releases():
    return [
        archive(""),
        archive(
            'def sample(x):\n    """An independent fixture callable.\n\n    >>> sample(105)\n    994\n    """\n    pass\n'
        ),
    ]


def test_no_executable_examples_or_source_leak():
    assert not lab.literal_cases("demo.sample", ">>> sample(open('x'))\n9\n")
    queue = lab.rank(*map(lab.index, releases()))
    assert queue[0]["api"] == "demo.sample"
    assert "994" not in lab.index(releases()[1])["demo.sample"]["text"]
    assert not lab.rank(*map(lab.index, releases()[::-1]))


def test_model_repairs_a_late_counterexample(monkeypatch):
    replies = iter(["[]", "first", "second"])
    messages = []

    def reply(model, system, data):
        messages.append(w.pack(data))
        return next(replies)

    monkeypatch.setattr(w, "ask", reply)
    monkeypatch.setattr(
        w, "execute", lambda code, x: {"actual": x if code == "second" or x == 1 else 0}
    )
    tool = w.develop(
        {"goal": "fixture", "examples": [[1, 1]]},
        SimpleNamespace(model="fixture"),
        2,
        challenges=[[765, 765]],
    )
    assert tool["selected"] == 1
    assert tool["history"][0]["counterexample"]
    assert "765" not in messages[1] and "765" in messages[2]


def test_no_delta_no_development(monkeypatch):
    monkeypatch.setattr(
        lab, "plan", lambda *args: dict(inputs=[105, 1, 2], query="fixture", hypothesis="test")
    )

    def observe(raw, key, inputs, dependencies):
        assert 105 not in inputs
        return {"results": [{"value": 1}, {"value": 2}]}

    monkeypatch.setattr(lab, "observe", observe)
    report = lab.study(releases(), SimpleNamespace(model="fixture"))
    assert "tool" not in report
    assert report["investigations"][0]["stop"] == "no reproducible opportunity"


def test_judge_rejects_changed_original_and_seen_answers(monkeypatch):
    monkeypatch.setattr(
        lab, "plan", lambda *args: dict(inputs=[1, 2], query="fixture", hypothesis="test")
    )
    raw = releases()
    monkeypatch.setattr(
        lab,
        "observe",
        lambda data, *a: (
            {"missing": True} if data == raw[0] else {"results": [{"value": 1}, {"value": 2}]}
        ),
    )
    monkeypatch.setattr(
        w,
        "develop",
        lambda *a, **k: dict(
            selected=0,
            image=w.IMAGE,
            history=[{"source": "stub"}],
            examples=[[105, 994]],
            conjectures=[],
        ),
    )
    record = lab.study(raw, SimpleNamespace(model="fixture"))
    with pytest.raises(ValueError, match="release"):
        lab.judge(raw[::-1], record)
    with pytest.raises(ValueError, match="overlap"):
        lab.judge(raw, record)


def test_dependency_order_is_part_of_verification(monkeypatch):
    raw = releases()
    monkeypatch.setattr(lab, "plan", lambda *args: None)
    monkeypatch.setattr(lab, "observe", lambda *args: dict(results=[]))
    record = lab.study(raw, SimpleNamespace(model="fixture"), (b"first", b"second"))
    with pytest.raises(ValueError, match="dependencies"):
        lab.judge(raw, record, (b"second", b"first"))


def test_verification_mutations_exclude_seen_inputs():
    result = lab.variations(["ab", [7, 6]], {w.pack("ba"), w.pack([6, 7])})
    assert "ba" not in result and [6, 7] not in result and len(result) >= 2
    assert lab.variations([True, None, []], set()) == []


def test_blocked_module_does_not_consume_model_budget(monkeypatch):
    raw = releases()
    original = raw[1]
    with zipfile.ZipFile(io.BytesIO(original)) as f:
        text = f.read("demo.py").decode()
    raw[1] = archive(text + text.replace("sample", "other"))
    calls = []
    monkeypatch.setattr(
        lab, "observe", lambda *args: calls.append(args[1]) or {"dependency": "fixture"}
    )
    monkeypatch.setattr(lab, "plan", lambda *args: pytest.fail("unexpected model call"))
    result = lab.study(raw, SimpleNamespace(model="fixture"))
    assert len(calls) == 1 and result["proposal_calls"] == 0
    assert len(result["investigations"]) == 2
