from types import SimpleNamespace

import pytest

from nivri import fieldwork as f
from nivri import investigate as inv
from nivri import workshop as w


def test_reject_multiple_outputs_even_when_frequencies_differ():
    rows = [(str(i), str(j)) for i in range(12) for j in range(4) for _ in range(1 + i % 3)]
    assert f.discover(["key", "value"], rows) == []


def test_missing_or_conflicting_heldout_never_passes(monkeypatch):
    raw = b"key,out\n" + b"".join(f"{i},{i % 3}\n".encode() for i in range(20)) * 2
    monkeypatch.setattr(f, "experiment", lambda *args: ("fixture", []))
    monkeypatch.setattr(
        w,
        "develop",
        lambda *args, **kwargs: dict(
            selected=0, image=w.IMAGE, history=[dict(source="stub")], conjectures=[]
        ),
    )
    report = f.research(raw, b"key out", SimpleNamespace(model="fixture"))
    assert report["stop"] == "candidate ready"
    assert report["attempts"][0]["selection"]["distinct"] == 20
    assert not f.verify(raw, raw, report)["passed"]
    with pytest.raises(ValueError, match="contradictory"):
        f.verify(raw, b"key,out\nx,1\nx,2\n", report)
    with pytest.raises(ValueError, match="changed"):
        f.verify(raw + b"\n", raw, report)
    monkeypatch.setattr(w, "execute", lambda source, x: dict(actual=str(int(x) % 3)))
    fresh = b"key,out\n" + b"".join(f"{i},{i % 3}\n".encode() for i in range(20, 30))
    assert f.verify(raw, fresh, report)["passed"]
    with pytest.raises(ValueError, match="contradictory"):
        f.verify(raw, fresh + b"1,2\n", report)
    monkeypatch.setattr(w, "crosscheck", lambda src, cases: {"error": "mismatch"} if cases else None)
    extended = f.verify(raw, fresh, report, extended=True)
    assert not extended["passed"] and extended["rows"] == 10


def test_only_failed_stage_retries(monkeypatch):
    answers = iter(['{"hypothesis":"one","query":"two"}', "", '{"inputs":[1,2,3],"prediction":0}'])
    calls = []

    def ask(*args, **kwargs):
        calls.append(kwargs["limit"])
        return next(answers)

    monkeypatch.setattr(w, "ask", ask)
    assert inv.plan(None, {"api": "fixture"}, "reference")["prediction"] == 0
    assert calls == [240, 240, 240]


def test_local_alignment_and_json_records():
    names, rows = f.table(
        w.pack(
            {
                "items": [
                    {"label": f"sample{i:05d}", "raw": f"id-sample{i:05d}", "hidden": [1]}
                    for i in range(50)
                ]
            }
        ).encode()
    )
    assert "hidden" in names
    assert f.discover(names, rows)
    with pytest.raises(ValueError, match="single record"):
        f.table(b'{"first":[{}],"second":[{}]}')


def test_batch_compares_on_host_and_remembers_earlier_failures(monkeypatch):
    calls = []

    def execute(source, values, *, batch):
        assert batch
        calls.append(values)
        return {"actual": [{"actual": "unexpected"} for _ in values]}

    monkeypatch.setattr(w, "execute", execute)
    failure = w.crosscheck("fixture", [["input", "unseen result"]])
    assert calls == [["input"]]
    assert failure["expected"] == "unseen result"
    prompt = w.feedback(
        "task",
        [
            dict(source="first", failure=failure),
            dict(source="second", failure={"error": "later error"}),
        ],
    )
    assert "unseen result" in prompt and "later error" in prompt


def test_batch_truncation_is_not_success(monkeypatch):
    monkeypatch.setattr(w, "execute", lambda *args, **kwargs: dict(actual=[]))
    assert w.crosscheck("fixture", [[1, 1]]) == dict(error="incomplete batch")


def test_partition_is_repeatable_and_never_overwrites(tmp_path):
    raw = b"in,out\n" + b"".join(f"{n},{n + 1}\n".encode() for n in range(42))
    a = f.partition(raw, tmp_path / "first")
    assert a == f.partition(raw, tmp_path / "second")
    assert a["open"] != a["sealed"]
    with pytest.raises(FileExistsError):
        f.partition(raw, tmp_path / "first")


def test_audit_checks_scope_before_invoking_code(monkeypatch):
    selection = dict(input="first", output="second")
    tool = dict(selected=0, image=w.IMAGE, history=[dict(source="fixture")])
    receipt = dict(passed=True, artifact=w.digest([selection, tool]))
    tool["field_check"] = dict(receipt=receipt, selection=selection)
    monkeypatch.setattr(w, "crosscheck", lambda source, sample: None)
    raw = b"first,second\nx,y\n"
    assert f.audit(raw, tool)["scheduled"] == 1
    selection["input"] = "changed"
    with pytest.raises(ValueError, match="modified"):
        f.audit(raw, tool)


def test_prediction_revision_must_earn_support_on_another_input(monkeypatch):
    sample = [[str(i), str(i + 1)] for i in range(8)]
    monkeypatch.setattr(f, "idea", lambda *a: "guess")
    monkeypatch.setattr(w, "ask", lambda *a, **k: "revised")
    seen = []

    def predict(model, statement, observations, target):
        seen.append((statement, target))
        assert target not in [x for x, y in observations]
        return "wrong" if statement == "guess" else "6"

    monkeypatch.setattr(f, "predict", predict)
    answer, trace = f.experiment(None, {}, sample, [])
    assert seen == [("guess", "4"), ("revised", "5")]
    assert answer == "revised" and len(trace) == 2


def test_no_third_repeated_truncation(monkeypatch):
    calls = []

    def ask(*args, **kwargs):
        calls.append(True)
        return ""

    monkeypatch.setattr(w, "ask", ask)
    report = w.develop(dict(goal="fixture", examples=[[1, 2]]), SimpleNamespace(model="stub"), 4)
    assert len(calls) == 3 and report["calls"] == 3 and report["selected"] is None


def test_falsification_searches_for_new_evidence_and_retests(monkeypatch):
    text = (
        "<html><nav>exception forbidden</nav><main>sensor input calibration. "
        + ("a " * 120)
        + "</main><article>exception range. 复测偏差</article><script>exception forbidden</script></html>"
    )
    library = f.passages.Library(text)
    refs = library.search("sensor")
    assert len(refs) == 1
    assert "复测" in library.search("复测")[0]["excerpt"]
    assert not library.search("forbidden")
    assert not library.search("sensor", refs)
    monkeypatch.setattr(f, "idea", lambda *a: "first")
    monkeypatch.setattr(f, "predict", lambda m, h, s, x: "bad" if h == "first" else "6")

    def ask(model, instructions, payload, **kwargs):
        if instructions.startswith("Give"):
            return "exception"
        assert "exception range" in payload["references"][0]
        return "second"

    monkeypatch.setattr(w, "ask", ask)
    sample = [[str(i), str(i + 1)] for i in range(8)]
    idea, trace = f.experiment(None, dict(input="left", output="right"), sample, refs, library)
    assert idea == "second" and len(refs) == 2
    assert trace[0]["search"]["hits"] == [refs[1]["sha256"]]
    assert trace[0]["input"] != trace[1]["input"]
