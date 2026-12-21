import json
import sys
from types import SimpleNamespace

import pytest

from nivri import workshop as w

SPEC = {"goal": "development fixture", "examples": [[0, 1]]}


def test_unreliable_replay_is_not_repair_evidence(monkeypatch):
    failure = dict(input="source", expected="label", error="ValueError")
    assert not w.reproduces("fixture", dict(error="incomplete batch"))
    for trace in (
        "execution limit",
        'File "candidate.py", line 1\nTypeError: changed',
        'File "runner.py", line 2\nValueError: incompatible response',
    ):
        monkeypatch.setattr(w, "execute", lambda _, x, error=trace: dict(error=error))
        assert not w.reproduces("fixture", failure)

    def execute(source, x, *, batch=False):
        if batch:
            return dict(actual=[dict(actual="label")])
        return dict(error='File "candidate.py", line 2\nValueError: unstable')

    monkeypatch.setattr(w, "execute", execute)
    assert not w.reproduces("fixture", failure)
    monkeypatch.setattr(w, "execute", lambda source, x: dict(actual=False))
    assert not w.reproduces("fixture", dict(input="source", expected=1, actual=0))


def test_repair_and_untrusted_probe(monkeypatch):
    replies = iter(["[[2,99]]", "bad", "good", "bad revision"])
    prompts = []

    def ask(model, instructions, data):
        prompts.append(data)
        return next(replies)

    monkeypatch.setattr(w, "ask", ask)
    monkeypatch.setattr(
        w, "execute", lambda source, x: {"actual": x + 1 if source == "good" else False}
    )
    report = w.develop(SPEC, SimpleNamespace(model="stub"), 3)
    assert report["selected"] == 1 and report["calls"] == 4
    assert "Required test failed" in prompts[2]
    assert "untrusted hypothesis" in prompts[3]
    assert report["history"][1]["conjecture_failure"]["actual"] == 3


def test_no_leak_or_reuse(tmp_path, monkeypatch, capsys):
    artifact = tmp_path / "tool"
    data = tmp_path / "cases"
    artifact.write_text(
        w.pack(
            dict(
                selected=0,
                image=w.IMAGE,
                history=[dict(source="opaque")],
                examples=[[0, 1]],
                conjectures=[[1, 2]],
            )
        )
    )
    monkeypatch.setattr(sys, "argv", ["workshop", "verify", str(artifact), str(data)])
    for x in (0, 1):
        data.write_text(w.pack([[x, 4]]))
        with pytest.raises(SystemExit):
            w.main()
    data.write_text(w.pack([[5, 123456]]))
    seen = []
    monkeypatch.setattr(w, "execute", lambda s, x: seen.append(x) or {"actual": False})
    assert w.main() == 1 and seen == [5]
    assert "123456" not in capsys.readouterr().out


def test_isolated_transport(monkeypatch):
    def run(cmd, **kwargs):
        assert "--network=none" in cmd and "--read-only" in cmd and "--pull=never" in cmd
        assert "opaque" not in cmd and json.loads(kwargs["input"]) == ["opaque", 7]
        return SimpleNamespace(returncode=0, stdout=b"true")

    monkeypatch.setattr(w.subprocess, "run", run)
    assert w.check("opaque", [[7, 1]]) is not None


def test_invalid_spec_before_inference():
    for rows in ([], [[0, 1], [0, 2]], [[1]]):
        with pytest.raises(ValueError):
            w.develop(dict(SPEC, examples=rows), None, 2)
    with pytest.raises(ValueError):
        w.develop(dict(SPEC, hidden=[]), None, 2)
