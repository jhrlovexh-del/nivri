"""Distinct signals, incomplete evidence, conflicts and an independent assessment."""

import hashlib
import json
import os
import subprocess
import sys

import pytest

from nivri.link_lab import discover
from nivri.link_review import command


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def observed(i):
    return dict(location=f"place-{i}", edition=f"text-{i}", group=f"set-{i}")


def target(i):
    r = observed(i)
    return dict(index=sha(r["location"]), text=r["edition"], category=sha(r["group"]))


def request():
    plan = discover([observed(i) for i in (1, 2, 3)], [target(i) for i in (3, 1, 2)])
    return dict(
        op="challenge",
        plan=plan,
        anchor="index",
        observed=[observed(i) for i in (8, 7, 4, 6, 5)],
        records=[target(i) for i in (5, 6, 7, 8)],
    )


def run(data):
    return command(json.dumps(data).encode())


def test_preserve_conflict_and_never_confirm_from_the_address_alone():
    data = request()
    data["observed"][0]["edition"] = "changed"
    data["observed"][1].update(edition=None, group=None)
    data["observed"][3]["group"] = None
    proof = run(data)["proof"]
    assert proof["links"] == [None, None, None, 1, 0]
    assert proof["leads"] == [None, 2, None, None, None]
    assert proof["states"] == ["conflict", "partial", "missing", "supported", "supported"]
    assert proof["issues"][0] == ["text"] and proof["request"][1]["column"] in ("text", "category")
    assert "place-" not in json.dumps(proof) and "changed" not in json.dumps(proof)


def test_ask_only_for_a_column_that_separates_alternatives():
    x = request()
    x["records"] += [dict(target(8), text="other"), dict(target(8), text="third")]
    proof = run(x)["proof"]
    assert proof["states"][0] == "ambiguous" and proof["links"][0] is None
    assert proof["request"][0] == dict(column="text", separates=3)
    x["records"][-2:] = [target(8), target(8)]
    assert run(x)["proof"]["request"][0] is None


def test_duplicate_query_or_absent_anchor_never_allocates_a_record():
    x = request()
    x["observed"][0]["location"] = None
    x["observed"].append(observed(7))
    p = run(x)["proof"]
    assert p["states"][0] == "missing"
    assert p["states"][1] == p["states"][-1] == "ambiguous"
    assert p["links"][1] is p["leads"][1] is None


def test_null_is_not_a_wildcard_or_a_permitted_legacy_value():
    x = request()
    x["records"][3]["text"] = None
    p = run(x)["proof"]
    assert p["links"][0] is None and p["states"][0] == "partial"
    x.pop("anchor")
    with pytest.raises(ValueError):
        run(dict(x, op="audit"))


def test_extra_ambiguity_only_for_explicitly_unique_identifiers():
    x = request()
    x["observed"][0]["edition"] = x["records"][3]["text"] = "shared"
    x["observed"][1]["edition"] = x["records"][2]["text"] = "shared"
    assert run(x)["proof"]["links"][:2] == [3, 2]
    p = run(dict(x, unique=["text"]))["proof"]
    assert p["states"][:2] == ["ambiguous", "ambiguous"]
    assert p["links"][:2] == [None, None]


@pytest.mark.parametrize(
    "edit", ["mask", "field", "legacy", "anchor", "bool", "replay", "plan", "dup", "unique", "spoof"]
)
def test_incomplete_schema_mixed_types_and_training_leakage_are_rejected(edit):
    x = request()
    if edit == "mask":
        del x["records"][0]["category"]
    elif edit == "field":
        x["anchor"] = "not_present"
    elif edit == "legacy":
        x["op"] = "audit"
    elif edit == "anchor":
        del x["anchor"]
    elif edit == "bool":
        x["observed"][0]["edition"] = True
    elif edit == "replay":
        x["observed"][0] = dict(observed(1), edition=None)
    elif edit == "plan":
        x["plan"]["rules"]["text"][0] = "not_input"
    elif edit == "dup":
        x["unique"] = ["text", "text"]
    elif edit == "unique":
        x["unique"] = ["unexpected"]
    else:
        x["expected"] = [1]
    with pytest.raises(ValueError):
        run(x)


def test_one_input_cannot_corroborate_itself():
    a = [dict(key=i) for i in ("p", "q", "r")]
    b = [dict(one=i, two=sha(i)) for i in ("p", "q", "r")]
    plan = discover(a, b)
    x = dict(
        op="challenge",
        plan=plan,
        anchor="one",
        observed=[dict(key="s")],
        records=[dict(one="s", two=sha("s"))],
    )
    assert run(x)["proof"]["links"] == [None]
    assert run(x)["proof"]["states"] == ["partial"]
    assert run(x)["proof"]["request"] == [None]


def test_recompute_sparse_outcome_hold_back_labels_and_keep_failures(monkeypatch):
    from nivri import link_review

    x = request()
    x["op"] = "evaluate-challenge"
    x["observed"][0]["edition"] = "typo"
    x["expected"] = [None, 2, None, 1, 0]
    real = subprocess.run

    def check(args, **kw):
        assert not {"expected", "labels"}.intersection(json.loads(kw["input"]))
        assert "NIVRI_PRIVATE_SAMPLE" not in kw.get("env", os.environ)
        return real(args, **kw)

    monkeypatch.setenv("NIVRI_PRIVATE_SAMPLE", "excluded")
    monkeypatch.setattr(subprocess, "run", check)
    result = run(x)
    audit = result["assessment"]
    assert audit["verdict"] == "review" and audit["wrong"] == audit["missed"] == 0
    x["expected"][0] = 3
    assert run(x)["assessment"]["verdict"] == "stop"
    x["expected"][0] = 2
    with pytest.raises(ValueError):
        run(x)
    x["expected"][0] = 3
    old = link_review.isolated

    def tampered(*a, **kw):
        p = old(*a, **kw)
        p["links"][0] = 3
        return p

    monkeypatch.setattr(link_review, "isolated", tampered)
    with pytest.raises(ValueError):
        run(x)


def test_explanation_uses_indices_not_private_values(tmp_path):
    data = request()
    data["observed"][0]["edition"] = "not-in-output"
    env = dict(os.environ, NIVRI_HOME=str(tmp_path / "absent"))
    res = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", "nivri.py", "link-evidence", "--explain"],
        input=json.dumps(data).encode(),
        capture_output=True,
        env=env,
        timeout=30,
    )
    assert res.returncode == 0, res.stderr
    body = res.stdout.decode()
    assert "第 1 行" in body and "冲突" in body and "not-in-output" not in body
    assert not (tmp_path / "absent").exists()


def test_a_partial_result_needs_its_own_independent_target_and_cannot_inflate_quality():
    x = request()
    x["observed"][0].update(edition=None, group=None)
    x.update(op="evaluate-challenge", expected=[None, 2, None, 1, 0])
    verdict = run(x)["assessment"]
    assert verdict["wrong_leads"] == 1 and verdict["verdict"] == "stop"
    x["expected_leads"] = [3, None, None, None, None]
    checked = run(x)["assessment"]
    assert checked["verdict"] == "review" and checked["positives"] == 3 and checked["controls"] == 1
    assert checked["leads"] == 1 and checked["wrong_leads"] == 0
    x["expected_leads"][0] = 1
    with pytest.raises(ValueError):
        run(x)
    x["expected_leads"] = [None, None, 3, None, None]
    a = run(x)["assessment"]
    assert a["missed_leads"] == 1 and a["verdict"] == "stop"


def test_identifier_claimed_by_another_location_even_if_a_cell_is_absent():
    x = request()
    x["records"][3]["text"] = None
    x["observed"][0]["edition"] = x["records"][2]["text"]
    x["observed"][1]["edition"] = None
    p = run(dict(x, unique=["text"]))["proof"]
    assert p["states"][:2] == ["ambiguous", "ambiguous"]
    assert p["links"][:2] == p["leads"][:2] == [None, None]


def test_unknown_signal_on_both_sides_cannot_count_as_agreement():
    x = request()
    x["observed"][0].update(edition=None, group=None)
    x["records"][3].update(text=None, category=None)
    assert run(x)["proof"]["states"][0] == "partial"
    x["observed"][1].update(edition="set-7")
    assert run(x)["proof"]["states"][1] == "conflict"


def test_a_distinct_identifier_is_not_inferred_from_two_column_names():
    x = request()
    x["observed"][0].update(edition="place-8", group=None)
    x["records"][3]["text"] = "place-8"
    assert run(x)["proof"]["states"][0] == "partial"
