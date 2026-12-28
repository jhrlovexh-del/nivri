"""Review hints never substitute for the full suite or for an independent behavioral assertion."""

import inspect
from types import SimpleNamespace

import pytest

from nivri.impact import changed, cover, evidence, other_changes
from scripts.review_impact import Observer


def test_parse_untrusted_text_without_executing_and_separate_nonfunction_changes():
    text = "raise SystemExit(1)\nclass Group:\n    @decorator\n    def read(self):\n        return 3\n"
    assert changed(text, "# different line\n" + text) == ({}, [])
    assert changed(text, text.replace("return 3", "return 4")) == ({"Group.read": 3}, [])
    assert not other_changes(text, text.replace("return 3", "return 4"))
    assert other_changes(text, text.replace("Exit(1)", "Exit(2)"))
    assert changed("def gone(): pass", "async def fresh(): pass") == ({"fresh": 1}, ["gone"])
    assert changed("", "def f():\n    def g():pass\n    return g") == ({"f": 1}, [])
    with pytest.raises(ValueError):
        changed("", "def f():pass\ndef f():pass")
    with pytest.raises(ValueError):
        changed("", "x" * 1000001)
    with pytest.raises(SyntaxError):
        changed("def bad!", "")


def test_exact_cover_avoids_the_greedy_trap_and_marks_its_limit():
    data = {"big": "abcd", "b": "abf", "c": "cde", "d": "abf"}
    assert cover(data) == dict(cases=["b", "c"], strategy="minimum", observed=list("abcdef"))
    assert cover(dict(reversed(list(data.items())))) == cover(data)
    assert cover({"empty": []})["strategy"] == "empty"
    large = {str(i): [i] for i in range(16)}
    assert cover(large)["strategy"] == "greedy"
    assert set(cover(large)["cases"]) == set(large)


def test_witnesses_do_not_claim_unseen_targets_and_reject_outside_calls():
    rows = {"test_a::first": {"a:f", "b:g"}, "test_a::other": {"a:f"}}
    proof = evidence(["a:f", "a:h", "b:g"], rows)
    assert proof["test_module_pairs"] == [("test_a", "a"), ("test_a", "b")]
    assert proof["cases"] == ["test_a::first"] and proof["not_seen"] == ["a:h"]
    with pytest.raises(ValueError):
        evidence(["a:f"], rows)


def test_incomplete_replay_is_not_an_empty_or_successful_plan():
    obs = Observer()
    obs.before = "a"
    obs.current = "b"
    code = inspect.currentframe().f_code
    obs.lines[(code.co_filename, code.co_firstlineno, code.co_qualname)] = "probe:call"
    obs.event(code)
    assert not obs.hits
    obs.active = "test_case::trial"
    obs.profile(inspect.currentframe(), "call", None)
    obs.pytest_runtest_logreport(SimpleNamespace(when="call", passed=True, failed=False, skipped=False))
    assert obs.summary(0)["report"]["observed"] == ["probe:call"]
    assert obs.summary(1)["report"] is None
    obs.pytest_runtest_logreport(
        SimpleNamespace(when="setup", passed=False, failed=False, skipped=True)
    )
    assert not obs.summary(0)["complete"] and obs.summary(0)["report"] is None
