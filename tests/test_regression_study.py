import ast
import io
import zipfile

import pytest

from nivri import regression_study as r
from nivri import workshop as w


def fixture():
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr(
            "tiny.py",
            'def f(x):\n    """Synthetic public example.\n    >>> f(1)\n    1\n    """\n    if x<0:\n        return -x\n    return x\n',
        )
    checks = io.BytesIO()
    with zipfile.ZipFile(checks, "w"):
        pass
    return [data.getvalue()] * 2, checks.getvalue()


def test_mutants_never_reach_author(monkeypatch):
    raws, checks = fixture()

    answers = iter(
        [
            "prose is not code",
            w.pack(
                dict(name="test_fixture", probes=[dict(input=x, expected=abs(x)) for x in (-3, 2, -4)])
            ),
        ]
    )

    def ask(model, prompt, data, **kwargs):
        assert "mutation" not in w.pack(data) and "condition" not in w.pack(data)
        if "reason" in kwargs["schema"]["properties"]:
            return w.pack(dict(reason="contrast", alternative="control"))
        return next(answers)

    def simulate(raw, change, inputs, **kwargs):
        src = zipfile.ZipFile(io.BytesIO(raw)).read("tiny.py")
        return [
            dict(value=-x if b"if True" in src else x if b"if False" in src else abs(x))
            if type(x) is int
            else dict(error="TypeError")
            for x in inputs
        ]

    monkeypatch.setattr(r, "branch_witnesses", lambda *args: [])
    monkeypatch.setattr(w, "ask", ask)
    monkeypatch.setattr(r.backport, "measure", simulate)
    monkeypatch.setattr(
        r, "execute", lambda raw, key, test: "passed" if raw == raws[1] else "assertion"
    )
    report = r.study(raws, checks, None)
    assert "error" in report["attempts"][0] and len(report["attempts"]) == 2
    assert "mutations" not in report
    assert r.judge(raws, checks, report)["passed"]
    monkeypatch.setattr(r, "execute", lambda *args: "passed")
    assert not r.judge(raws, checks, report)["passed"]
    report["tool"]["diff"] = "substitution"
    with pytest.raises(ValueError, match="changed replay"):
        r.judge(raws, checks, report)


@pytest.mark.parametrize(
    "body",
    [
        "assert True",
        "import os",
        "assert f(1)==1",
        "assert f(2)==f(2)",
        "assert f(3)==3; assert f(3)==3",
    ],
)
def test_no_vacuous_or_executable_extras(body):
    with pytest.raises(ValueError):
        r.parse("def test_x(): " + body, ast.parse("def f(x): pass").body[0], [[1, 1]])


def test_multiple_tests_keep_all_assertions_and_reject_foreign_binding():
    fn = ast.parse("def f(x): pass").body[0]
    text = "def test_x(): assert pkg.f(-1)==1\ndef test_y(): assert f(2)==2"
    module, rows = r.parse(text, fn, [], "pkg.f")
    assert len(module.body) == 2 and rows == [[-1, 1], [2, 2]]
    for mismatch in [
        text.replace("pkg.f", "other.f"),
        text.replace("test_y", "test_x"),
        text + "\nraise Exception()",
    ]:
        with pytest.raises(ValueError):
            r.parse(mismatch, fn, [], "pkg.f")


def test_characterization_changes_only_repeated_expected_literals():
    fn = ast.parse("def f(x): pass").body[0]
    original, rows = r.parse("def test_x(): assert f(-2)==3; assert f(0)==0", fn, [])
    revision, changes = r.characterize(original, rows, [dict(value=2), dict(value=0)])
    assert changes == [0] and rows == [[-2, 3], [0, 0]]
    assert r.parse(ast.unparse(revision), fn, [])[1] == [[-2, 2], [0, 0]]
    assert "== 3" in ast.unparse(original)
    with pytest.raises(ValueError):
        r.characterize(original, rows, [dict(error="ValueError"), dict(value=0)])


def test_portable_pool_does_not_cast_tuples_or_accept_foreign_calls():
    fn = ast.parse("def f(x): pass").body[0]
    source = "def test_a(): assert f((1,))==1\ndef test_b(): assert f(2)==2; assert f(3)==3"
    rejected = []
    module, cases = r.parse(source, fn, [], rejected=rejected)
    assert len(rejected) == 1 and len(module.body) == 1 and cases == [[2, 2], [3, 3]]
    with pytest.raises(ValueError):
        r.parse(source.replace("f((1,))", "foreign(0)"), fn, [], rejected=[])
    with pytest.raises(ValueError):
        r.parse(source, fn, [[2, 2]], rejected=[])


def test_bound_public_source(monkeypatch, tmp_path):
    import hashlib

    from nivri import portfolio, public_source

    spec = "org/repo@" + "a" * 40 + ":pkg"
    src = b'def f(x):\n    """Example.\n    >>> f(2)\n    2\n    """\n    if x<0: return -x\n    return x\n'
    sha = hashlib.sha1(
        b"blob " + str(len(src)).encode() + b"\0" + src, usedforsecurity=False
    ).hexdigest()

    def get(url):
        if url.startswith("https://api.github.com/"):
            return w.pack(
                [
                    dict(
                        type="file",
                        size=len(src),
                        path="pkg/mod.py",
                        sha=sha,
                        download_url="not trusted",
                    )
                ]
            ).encode()
        assert url.endswith("/pkg/mod.py") and url.startswith(
            "https://raw.githubusercontent.com/org/repo/"
        )
        return src

    monkeypatch.setattr(public_source.intake, "download", get)
    root = tmp_path / "study"
    seal = portfolio.collect(root, [spec], 1, github=True, regression=True)
    assert portfolio.select(root, seal)[0]["index"] == 0
    sha = "0" * 40
    with pytest.raises(ValueError, match="changed"):
        public_source.fetch(spec, tmp_path / "changed")
    with pytest.raises(ValueError):
        public_source.scope(spec + "/..")
    with pytest.raises(ValueError):
        portfolio.collect(
            tmp_path / "bad", [spec, spec[:-3] + "other"], 1, github=True, regression=True
        )


def test_compiler_keeps_untrusted_data_as_literals():
    value = "'); import os; #"
    code = r.compile_probes(
        dict(name="test_sample", probes=[dict(input=x, expected=x) for x in (value, 1, 2)]), "f"
    )
    module, cases = r.parse(code, ast.parse("def f(x): pass").body[0], [])
    assert cases[0] == [value, value] and len(module.body[0].body) == 3
    assert not any(isinstance(n, ast.Import) for n in ast.walk(module))


def test_release_controls_require_both_stable_versions(monkeypatch):
    fn = ast.parse("def f(x): return x").body[0]
    monkeypatch.setattr(
        r.backport, "measure", lambda raw, change, inputs: [dict(value=raw) for x in inputs]
    )
    assert not r.release_controls("old", "new", {}, fn)
    monkeypatch.setattr(
        r.backport, "measure", lambda raw, change, inputs: [dict(value=x) for x in inputs]
    )
    assert r.release_controls("old", "new", {}, fn) == [["sample", "sample"]]
    monkeypatch.setattr(
        r.backport, "measure", lambda raw, change, inputs: [dict(value=len(inputs)) for x in inputs]
    )
    assert not r.release_controls("old", "new", {}, fn)


def test_coverage_is_measured_only_on_original(monkeypatch):
    fn = ast.parse("def f(x):\n    if x: return 1\n    return 2").body[0]

    def observe(raw, key, inputs, targets):
        assert raw == "original"
        if inputs == [None]:
            return dict(hits=[2, 3], results=[dict(error="Failure")])
        return dict(hits=[2] if inputs[0] else [2, 3], results=[dict(value=7)])

    monkeypatch.setattr(r.research, "observe", observe)
    assert r.branch_witnesses("original", "example.f", fn, [[1, 1]]) == [dict(input="", new_lines=[3])]


def test_mutation_screen_requires_two_actual_returns():
    base = [dict(value=1)]
    assert not r.distinguishable(base, base, 1)
    assert not r.distinguishable(base, [dict(error="TypeError")], 1)
    assert not r.distinguishable(base, [], 1)
    assert r.distinguishable(base, [dict(value=2)], 1)


def test_transfer_requires_pinned_disjoint_evidence(tmp_path, monkeypatch):
    import pytest

    from nivri import delivery, patch_lessons, portfolio

    (tmp_path / "protocol.json").write_text('{"projects":["old"]}')
    (tmp_path / "materials.json").write_text('{"captures":[{}]}')
    monkeypatch.setattr(
        delivery,
        "inspect",
        lambda *_: dict(
            mode="regression-v1",
            studies=[dict(index=0, state="verified", receipt="accepted", package="old")],
        ),
    )
    monkeypatch.setattr(portfolio, "inspect", lambda *a, **kw: None)
    monkeypatch.setattr(patch_lessons, "choose", lambda *_: dict(origin="accepted"))

    def take(receipt="accepted", name="new"):
        return patch_lessons.transfer(
            tmp_path, "seal", 0, receipt, [name], history=dict(archives=["earlier"], names=["archived"])
        )

    with pytest.raises(ValueError):
        take("changed")
    with pytest.raises(ValueError):
        take(name="old")
    with pytest.raises(ValueError):
        take(name="archived")
    assert take() == dict(origin="accepted", source_seal="seal")
    monkeypatch.setattr(patch_lessons, "choose", lambda *_: None)
    with pytest.raises(ValueError):
        take()


@pytest.mark.parametrize("action", ["reject", "Adapt.", "   ", None])
def test_empty_strategy_never_authorizes_reuse(action):
    lesson = {"origin": "checked"}
    assert r.lesson_decision(lesson, dict(choice="adapt", action=action)) == dict(
        origin="checked", choice="reject", action="insufficient evidence"
    )
    explain = "The new API takes lists. Test repeated elements."
    assert r.lesson_decision(lesson, dict(choice="adapt", action=explain))["action"] == explain
