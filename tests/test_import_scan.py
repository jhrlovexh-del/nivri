"""Independent import locations, grammar fallback and evidence outside the query slice."""

import ast
import sys

import pytest

from nivri import import_scan


def expected(tree):
    stack = [tree]
    while stack:
        cur = stack.pop()
        if isinstance(cur, (ast.Import, ast.ImportFrom)):
            yield cur
        for value in vars(cur).values():
            if isinstance(value, list):
                stack.extend(n for n in value if isinstance(n, ast.AST))
            elif isinstance(value, ast.AST):
                stack.append(value)


def signatures(nodes):
    return sorted(ast.dump(node, include_attributes=True) for node in nodes)


NESTED = """
from . import header as hdr
if False:
    from not_taken import name
class Suite:
    async def run(self, queue):
        async for entry in queue:
            async with entry:
                import inbox as mail
        else:
            from .tools import report
        match queue:
            case []:
                import empty
            case _:
                from package import first, second
def cleanup():
    try:
        with thing:
            from . import paired
    except* Exception:
        import error
    else:
        import success
    finally:
        from clean import end
    while False:
        def later():
            import nested
    else:
        import fallback
    for x in items:
        import entry
    else:
        import done
    fake = 'import bogus'
    # import ignored
"""


def test_match_independent_nodes_and_generic_order():
    tree = ast.parse(NESTED)
    plan = import_scan.derive()
    if sys.version_info[:2] == (3, 14):
        assert plan.fields
        assert ast.BinOp not in plan.fields
        assert "handlers" in plan.fields[ast.TryStar]
        assert "cases" in plan.fields[ast.Match]
    matches = list(plan.matches(tree))
    assert len(matches) == 14
    assert signatures(matches) == signatures(expected(tree))
    assert matches == [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert plan.describe() == import_scan.derive().describe()


@pytest.mark.parametrize("schema", [{}, {"body": list[ast.stmt]}, None])
def test_unknown_schema_cannot_drop_a_branch(monkeypatch, schema):
    tree = ast.parse(NESTED)
    monkeypatch.setattr(ast.Match, "_field_types", schema, raising=False)
    plan = import_scan.derive()
    assert plan.describe() == {"method": "walk"}
    assert signatures(plan.matches(tree)) == signatures(expected(tree))


def test_new_field_type_never_means_no_imports(monkeypatch):
    tree = ast.parse("import keep")
    monkeypatch.setattr(
        ast.Module, "_field_types", {key: object() for key in ast.Module._fields}, raising=False
    )
    plan = import_scan.derive()
    assert plan.fields is None and list(plan.matches(tree)) == tree.body


def test_data_only_no_dynamic_or_string_execution(tmp_path):
    sentinel = tmp_path / "untouched"
    data = f"open({str(sentinel)!r},'w').write('bad')\n__import__('runtime')\n# import comment\n'import decoy'\nfrom .real import x as alias"
    result = list(import_scan.derive().matches(ast.parse(data)))
    assert not sentinel.exists()
    assert len(result) == 1 and result[0].module == "real" and result[0].names[0].asname == "alias"


def test_the_whole_source_matters_even_when_queries_miss_the_edit(monkeypatch, tmp_path):
    from scripts import inspect_relations as audit
    from scripts.review_experiment import verify_extraction

    for folder in ("nivri", "tests"):
        (tmp_path / folder).mkdir()
    (tmp_path / "nivri/base.py").write_text("value = 1", encoding="utf8")
    src = tmp_path / "tests/test_join.py"
    monkeypatch.setattr(audit, "ROOT", tmp_path)

    def extract(text, scanner=None):
        src.write_text(text, encoding="utf8")
        *_, edges, digest = audit.dependencies(scanner)
        return dict(import_digest=digest, edge_digest=audit.stamp(sorted(edges)), scan_mode="walk")

    first = "from nivri import base\nimport os"
    reference = extract(first)
    assert extract(first, import_scan.derive()) == reference
    moved = extract("\n" + first)
    changed = extract(first.replace("base", "absent"))
    assert moved["edge_digest"] == reference["edge_digest"] != changed["edge_digest"]
    with pytest.raises(ValueError):
        verify_extraction(moved, reference)
    with pytest.raises(ValueError):
        verify_extraction(dict(changed, import_digest=reference["import_digest"]), reference)


def current_report():
    from test_opportunities import report

    item = report()
    evidence = dict(import_digest="e" * 64, edge_digest="f" * 64)
    item.update(version=2, implementation="7" * 64, extraction=evidence)
    for pair in item["pairs"]:
        pair["baseline"].update(scan_mode="walk", **evidence)
        pair["candidate"].update(scan_mode="derived", **evidence)
    return item


def test_method_change_keeps_legacy_without_reusing_previous_forecast():
    from test_opportunities import report

    from nivri.opportunities import history, inspect
    from nivri.service import execute
    from nivri.store import database

    old = report()
    assert "scan_mode" not in inspect(old)
    with database() as s:
        for revision in ("1", "2", "3"):
            execute(
                s,
                dict(
                    op="keep_report",
                    report=dict(
                        old, implementation="2" * 64, revision=revision * 40, frozen=revision * 64
                    ),
                ),
            )
        execute(s, dict(op="keep_report", report=current_report()))
        rows = history(s)
        assert len(rows) == 4 and rows[0]["new_method"] and "forecast" not in rows[0]
        assert rows[0]["scan_mode"] == "derived" and rows[0]["edge_digest"] == "f" * 64
        assert not list(s.get("adoption"))


@pytest.mark.parametrize(
    "key", ["position", "edge", "missing", "mix", "oracle", "mode", "legacy", "identity", "other"]
)
def test_answer_match_alone_is_not_evidence(key):
    from nivri.opportunities import inspect

    item = current_report()
    row = item["pairs"][-1]["candidate"]
    if key == "position":
        row["import_digest"] = "6" * 64
    elif key == "edge":
        item["pairs"][1]["baseline"]["edge_digest"] = "4" * 64
    elif key == "missing":
        for k in ("edge_digest", "import_digest", "scan_mode"):
            del row[k]
    elif key == "mix":
        row["scan_mode"] = "walk"
    elif key == "oracle":
        item["extraction"]["import_digest"] = "7" * 64
    elif key == "mode":
        item["pairs"][0]["baseline"]["scan_mode"] = "derived"
    elif key == "legacy":
        item["version"] = 1
        del item["extraction"]
    elif key == "identity":
        del item["implementation"]
    else:
        item["task"] = "integration"
    with pytest.raises(ValueError):
        inspect(item)


def test_missing_trial_is_kept_as_failure_not_verified_scan():
    from nivri.opportunities import inspect
    from nivri.relations import summarize

    item = current_report()
    item["pairs"][2]["baseline"] = dict(method="baseline", error="ValueError", total_ns=5)
    item["summary"] = summarize(item["pairs"])
    result = inspect(item)
    assert "scan_mode" not in result and result["failed"] == 1 and result["verdict"] == "stop"


def test_neither_silent_fallback_nor_more_queries_predict_a_faster_walk():
    from datetime import UTC, datetime

    from nivri.forecast import derive
    from nivri.opportunities import influence, inspect
    from nivri.relations import summarize

    item = current_report()
    for pair in item["pairs"]:
        pair["baseline"].update(total_ns=17, execute_ns=17)
        pair["candidate"]["scan_mode"] = "walk"
    item["summary"] = summarize(item["pairs"])
    assert item["summary"]["verdict"] == "recheck"
    assert influence(inspect(item))["decision"] == "stop"
    now = datetime.now(UTC)
    for pair in item["pairs"]:
        pair["candidate"]["scan_mode"] = "derived"
    prior = dict(inspect(item), at=now.isoformat())
    recent = dict(prior, frozen="7" * 64, revision="6" * 40)
    assert derive([prior, recent], now)["state"] == "source_size"
