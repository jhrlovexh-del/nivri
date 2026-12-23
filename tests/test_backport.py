import io
import zipfile

import pytest

from nivri import backport, workshop


def package(new, body=None):
    buf = io.BytesIO()
    docs = "\n".join(f"    >>> transform({n})\n    {abs(n)}" for n in range(-6, 7) if n)
    body = body or ("abs(x)" if new else "x")
    text = (
        'def transform(x):\n    """Transform a sample.\n'
        + docs
        + '\n    """\n    return '
        + body
        + "\n"
    )
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("sample.py", text)
    return buf.getvalue()


def answer(source):
    return workshop.pack(
        dict(reason="fixture", alternative="contrast", input=-51, expected=51, source=source)
    )


def test_patch_is_local():
    raws = [package(False), package(True)]
    change, old, node, source, rows, _ = next(backport.targets(raws, None))
    for replacement in ["def transform(y): return y", "def transform(x): return x\nraise Exception()"]:
        with pytest.raises(ValueError):
            backport.patch(raws[0], old["path"], source, node, replacement)
    _, diff = backport.patch(raws[0], old["path"], source, node, "def transform(x): return abs(x)")
    assert "+    return abs(x)" in diff and "a/sample.py" in diff


def test_backport_blind_replay(monkeypatch):
    raws = [package(False), package(True)]
    checks = io.BytesIO()
    with zipfile.ZipFile(checks, "w"):
        pass
    checks = checks.getvalue()
    seen = []
    responses = iter(
        [answer("def transform(x): return x+1"), answer("def transform(x): return abs(x)")]
    )

    def ask(model, instruction, data, **kwargs):
        seen.append(data["examples"])
        return next(responses)

    monkeypatch.setattr(workshop, "ask", ask)

    def measure(raw, change, inputs, **kwargs):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            src = z.read("sample.py")
        return [
            dict(value=abs(i) if b"abs(x)" in src else i + 1 if b"x + 1" in src else i) for i in inputs
        ]

    monkeypatch.setattr(backport, "measure", measure)
    report = backport.study(raws, checks, None)
    assert len(report["attempts"]) == 2 and "acceptance" not in report
    result = backport.judge(raws, checks, report)
    assert result["passed"]
    assert not set(result["acceptance"]["inputs"]) & {x for x, _ in seen[0]}
    report["tool"]["diff"] += "forged"
    with pytest.raises(ValueError, match="changed execution"):
        backport.judge(raws, checks, report)


def test_simplify_requires_fewer_decisions(monkeypatch):
    raw = package(True, "-x if x < 0 else (0 if x == 0 else x)")
    checks = io.BytesIO()
    with zipfile.ZipFile(checks, "w"):
        pass
    monkeypatch.setattr(
        backport, "measure", lambda raw, change, inputs, **kwargs: [dict(value=abs(i)) for i in inputs]
    )
    replies = iter(
        [
            answer("def transform(x): return -x if x < 0 else (x if x else 0)"),
            answer("def transform(x): return abs(x)"),
        ]
    )

    def generate(model, instruction, data, **kwargs):
        assert data["limits"]["max_decisions"] == 1
        if "feedback" in data:
            assert data["feedback"]["measured"]["decisions"] == 2
        return next(replies)

    monkeypatch.setattr(workshop, "ask", generate)
    report = backport.study([raw, raw], checks.getvalue(), None, simplify=True)
    assert report["attempts"][0]["decisions"] == [2, 2]
    assert report["attempts"][1]["decisions"] == [2, 0]
    assert backport.judge([raw, raw], checks.getvalue(), report)["passed"]


def test_module_doctest_conflict_and_holdout():
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as archive:
        archive.writestr(
            "pkg/__init__.py",
            '"""Module.\n'
            + "".join(f">>> f({n})\n{n}\n" for n in range(4))
            + '"""\ndef f(x):\n    if x:\n        if x>0: return x\n    return x\n',
        )
    raw = z.getvalue()
    entries = backport.research.index(raw)
    suite = backport.module_examples(raw, entries, {"pkg.f": [[0, 1]]})
    assert not backport.research.withheld("pkg.f", entries["pkg.f"], suite)
    [candidate] = backport.targets([raw, raw], None, simplify=True)
    assert len(candidate[4]) == 4 and candidate[1]["path"] == "pkg/__init__.py"


def test_rejected_selftest_cannot_enter_judgment(monkeypatch):
    import json

    raw = package(True, "-x if x < 0 else (0 if x == 0 else x)")
    checks = io.BytesIO()
    with zipfile.ZipFile(checks, "w"):
        pass
    monkeypatch.setattr(
        backport, "measure", lambda raw, change, inputs, **kwargs: [dict(value=abs(i)) for i in inputs]
    )
    exposed = set()

    def generate(model, instruction, context, **kwargs):
        first = not exposed
        exposed.update(context["unused_test_options"])
        if not first:
            assert "excluded_attempt" in context
            return answer("def transform(x): return abs(x)")
        proposal = json.loads(answer("def transform(x): return abs(x)"))
        proposal["input"] = context["examples"][0][0]
        return json.dumps(proposal)

    monkeypatch.setattr(workshop, "ask", generate)
    monkeypatch.setattr(
        backport.research, "structured", lambda *args: dict(choice="adapt", action="review limits")
    )
    lesson = dict(origin="prior", scope="unrelated")
    report = backport.study([raw, raw], checks.getvalue(), None, simplify=True, lesson=lesson)
    assert report["lesson"]["choice"] == "adapt" and len(report["attempts"]) == 2
    receipt = backport.judge([raw, raw], checks.getvalue(), report, lesson=lesson)
    assert receipt["passed"] and not exposed.intersection(receipt["acceptance"]["inputs"])
    with pytest.raises(ValueError, match="lesson"):
        backport.judge([raw, raw], checks.getvalue(), report)


def test_lesson_pause_and_refutation(tmp_path):
    from nivri import patch_lessons, portfolio

    a, b = tmp_path / "0", tmp_path / "1"
    a.mkdir()
    b.mkdir()
    tool = dict(selected=0)
    portfolio.save(a / "outcome.json", dict(state="verified", artifact={"study.json": "example"}))
    portfolio.save(
        a / "study.json",
        dict(
            mode="simplify",
            packages=["a", "b"],
            observations=[dict(change=dict(api="fixture.f"))],
            tool=tool,
            attempts=[dict(answer=answer("not shared"))],
        ),
    )
    portfolio.save(a / "judgment.json", dict(passed=True))
    portfolio.save(a / "verified.json", tool)
    prior = patch_lessons.choose(tmp_path, [0], "simplify")
    assert prior["rollback"] == "b" and "not shared" not in str(prior)
    portfolio.save(b / "outcome.json", dict(state="unverified", artifact={"study.json": "example"}))
    portfolio.save(b / "study.json", dict(lesson=dict(origin=prior["origin"], choice="adapt")))
    assert patch_lessons.choose(tmp_path, [0, 1], "simplify") is None
    (a / "PAUSE").touch()
    assert patch_lessons.choose(tmp_path, [0], "simplify") is None


def test_missing_dependency_is_not_a_negative_finding(monkeypatch):
    monkeypatch.setattr(workshop, "execute", lambda *args: dict(actual=dict(dependency="external")))
    report = backport.experiment([package(False), package(True)], None, None)
    assert report["stop"] == "dependency" and not report["attempts"]
    assert "external" not in workshop.pack(report)
