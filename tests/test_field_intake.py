from types import SimpleNamespace

import pytest

from nivri import alignment, field_study, records, table_watch
from nivri import workshop as w
from scripts import local_model


def public_data():
    names = ["note" + str(i) for i in range(128)] + ["key", "measure"]
    lines = [",".join(names)]
    for i in range(120):
        lines.append(",".join([""] * 128 + [str(i), f"m{i}" if i % 4 else ""]))
    return "\n".join(lines).encode()


def test_wide_table_and_search_before_abstaining(tmp_path, monkeypatch):
    raw = records.training(public_data())
    header, rows = records.read_table(raw)
    assert len(header) == 130
    calls = []

    def infer(model, task, payload, schema):
        calls.append(payload)
        return dict(
            target="measure", inputs=["key"], value="unknown", query="缺失原因", decision="abstain"
        )

    monkeypatch.setattr(field_study.investigate, "structured", infer)
    result = field_study.study(
        raw,
        "无关信息不应入选。\n本节解释缺失原因和采样范围。",
        SimpleNamespace(model="stub"),
        tmp_path / "db",
    )
    assert result["stop"] == "not worth predicting"
    assert "measure" in calls[0]["sample"][0] and "key" in calls[0]["sample"][0]
    assert calls[1]["notes"][0]["line"] == 2
    assert result["retrieval"][0]["hits"] == calls[1]["notes"]
    assert not (tmp_path / "db").exists()


def test_no_silent_skips_or_consumed_study_on_start_failure(tmp_path, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    work = tmp_path / "work"
    bad = root / "unreadable.csv"
    bad.write_bytes(b"\xff,secret-content")

    def fail():
        raise RuntimeError("out of memory")

    [result] = table_watch.observe(root, work, prepare=fail)
    assert result["state"] == "incomplete scan"
    assert "secret-content" not in str(result)
    bad.write_bytes(public_data())
    monkeypatch.setattr(table_watch.intake, "check_runtime", lambda: dict(ready=True))
    monkeypatch.setattr(w.LocalModel, "configured", lambda: True)
    with pytest.raises(RuntimeError, match="out of memory"):
        list(table_watch.observe(root, work, prepare=fail))
    assert not list(work.iterdir())
    assert table_watch.freeze(root, work)


def test_low_memory_is_explicit(tmp_path, monkeypatch):
    seen = []
    exe = tmp_path / "server"
    exe.touch()
    monkeypatch.setattr(local_model, "available", lambda port: None)

    def inspect(cmd, **kwargs):
        seen.append(cmd)
        raise RuntimeError("stop here")

    monkeypatch.setattr(local_model.subprocess, "Popen", inspect)
    for mode in (False, True):
        with pytest.raises(RuntimeError, match="stop here"):
            local_model.launch(exe, exe, 12345, "fixture", 4, low_memory=mode)
    assert "--no-repack" not in seen[0]
    assert "--no-repack" in seen[1] and "none" in seen[1]
    assert all("--offline" in cmd and "127.0.0.1" in cmd for cmd in seen)


def test_search_multiple_public_sources_preserves_provenance_and_seal(tmp_path):
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "one.md").write_text("General instructions for readers.")
    source = notes / "other.txt"
    source.write_text("General instructions for readers.\nUndocumented offsets are invalid.")
    text = records.references(notes)
    hits = records.search(text, "offsets general")
    assert len(hits) == 2 and hits[0]["line"] == 2 and hits[0]["source"] == source.name
    source.write_text("Changed rule for offsets.")
    assert records.references(notes) != text
    assert records.search(text, "offsets")[0] == hits[0]
    source.write_bytes(b"\0{}")
    with pytest.raises(ValueError, match="invalid"):
        records.references(notes)


def test_migration_alignment_and_independent_copy_control(tmp_path, monkeypatch):
    old = tmp_path / "old"
    new = tmp_path / "new"
    work = tmp_path / "work"
    old.mkdir()
    new.mkdir()
    (old / "feed.csv").write_text("key,value\n" + "".join(f"id{i},{i}\n" for i in range(90)))
    (new / "feed.csv").write_text("value,key\n" + "".join(f"v{i},id{i}\n" for i in reversed(range(90))))
    folder, seal = table_watch.freeze(new, work, prior=old)
    original, _ = table_watch.verify(folder, seal, judge=True)
    visible, _ = table_watch.verify(folder, seal, judge=False)
    assert w.load(folder / "freeze.json")["alignment"]["key"] == "key"
    assert visible != original
    model = w.LocalModel("fixture", 15432)
    monkeypatch.setattr(w.LocalModel, "configured", lambda: model)

    def ask(model, prompt, data, *, schema=None, limit=None):
        if schema and "target" in schema["properties"]:
            return w.pack(
                dict(
                    target="current value",
                    inputs=["prior value"],
                    decision="investigate",
                    query="feed",
                    value="format",
                )
            )
        if schema:
            return w.pack(
                dict(
                    hypothesis="format",
                    alternative="constant",
                    index=1,
                    prediction="v" + data["trials"][1],
                    rival="other",
                )
            )
        return "[]" if "edge case" in prompt else "fixture"

    def execute(source, x, *, batch=False):
        return dict(actual=[execute(source, v) for v in x] if batch else "v" + x)

    monkeypatch.setattr(w, "ask", ask)
    monkeypatch.setattr(w, "execute", execute)
    candidate = table_watch.phase(folder, seal)
    assert candidate["state"] == "candidate"
    verdict = table_watch.phase(folder, seal, candidate["next_step"])
    assert verdict["state"] == "verified" and verdict["suggestions"] == 0
    judgment = w.load(folder / "judgment.json")
    assert judgment["unchanged_errors"] == judgment["cases"] >= 8
    fresh = tmp_path / "incoming.csv"
    content = b"key,value\nA,42\nB,991\nC,992\n"
    fresh.write_bytes(content)
    delivery = alignment.convert(folder, original, fresh)
    assert delivery["unverified"] and delivery["skipped"] == 1
    assert delivery["proposals"] == [dict(record=2, value="v991"), dict(record=3, value="v992")]
    assert fresh.read_bytes() == content
    with alignment.transfer.lib.library(work / "tools.sqlite") as db:
        db.execute("UPDATE versions SET state='disabled'")
    with pytest.raises(ValueError, match="inactive"):
        alignment.convert(folder, original, fresh)
    (folder / "prior.csv").write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed releases"):
        table_watch.verify(folder, seal, judge=True)


def test_refuse_incompatible_join_keys():
    header = ["id", "code"]
    earlier = [[str(i), str(i)] for i in range(50)]
    later = [[str(i), str(49 - i)] for i in range(50)]
    assert alignment.align((header, earlier), (header, later)) is None


def test_composite_keys_and_new_field_preserve_input_order(tmp_path, monkeypatch):
    old = tmp_path / "previous"
    new = tmp_path / "current"
    old.mkdir()
    new.mkdir()
    work = tmp_path / "work"
    values = [(str(i), str(j)) for i in range(12) for j in range(10)]
    (old / "readings.csv").write_text("a,b\n" + "".join(f"{a},{b}\n" for a, b in values))
    (new / "readings.csv").write_text(
        "b,added,a\n" + "".join(f"{b},{b}-{a},{a}\n" for a, b in reversed(values))
    )
    folder, seal = table_watch.freeze(new, work, prior=old)
    assert w.load(folder / "freeze.json")["alignment"]["key"] == ["a", "b"]
    full, _ = table_watch.verify(folder, seal, judge=True)
    model = w.LocalModel("fixture", 15432)
    monkeypatch.setattr(w.LocalModel, "configured", lambda: model)

    def ask(model, prompt, data, *, schema=None, limit=None):
        if schema and "target" in schema["properties"]:
            assert data["opportunities"][0]["added"]
            return w.pack(
                dict(
                    target="current added",
                    inputs=["prior b", "prior a"],
                    decision="investigate",
                    query="readings",
                    value="display",
                )
            )
        if schema:
            return w.pack(
                dict(
                    hypothesis="format",
                    alternative="constant",
                    index=0,
                    prediction="-".join(data["trials"][0]),
                    rival="other",
                )
            )
        return "[]" if "edge case" in prompt else "fixture"

    def execute(source, x, *, batch=False):
        return dict(actual=[execute(source, v) for v in x] if batch else "-".join(x))

    monkeypatch.setattr(w, "ask", ask)
    monkeypatch.setattr(w, "execute", execute)
    proposal = table_watch.phase(folder, seal)
    assert table_watch.phase(folder, seal, proposal["next_step"])["state"] == "verified"
    incoming = tmp_path / "input.csv"
    incoming.write_text("a,b\n3,8\n61,93\n5,\n61,93\n")
    result = alignment.convert(folder, full, incoming)
    assert result["skipped"] == 2
    assert result["proposals"] == [dict(record=i, value="93-61") for i in (2, 4)]


def test_dependencies_exclude_unique_ids_and_contradictions():
    header = ["id", "x", "y", "added"]
    rows = [[str(i), str(i % 5), str(i % 7), str(i % 35)] for i in range(140)]
    assert alignment.dependencies(header, rows, range(len(rows))) == [["x", "y"]]
    rows[-1][-1] = "contradiction"
    assert not alignment.dependencies(header, rows, range(len(rows)))
