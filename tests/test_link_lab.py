"""Learn a correspondence on unordered collections. No real messages or destinations."""

import hashlib
import json

import pytest

from nivri.link_lab import check, discover
from nivri.link_review import assess, isolated


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def batch(first, size=5):
    left = [dict(text=f"line {n} + 中文", key=f"Q-{n}", minutes=n) for n in range(first, first + size)]
    right = [
        dict(
            request=digest(json.dumps(row["key"])),
            checksum=digest(row["text"]),
            seconds=60 * row["minutes"],
        )
        for row in reversed(left)
    ]
    return left, right


def test_induce_composite_check_and_audit_in_another_process():
    plan = discover(*batch(100))
    assert len(plan["rules"]) == 3
    assert "line 100" not in json.dumps(plan)
    a, b = batch(200)
    b[0]["seconds"] += 1
    proof = isolated(plan, a, b)
    assert proof["links"] == [4, 3, 2, 1, None]
    assert proof["issues"][-1] == ["seconds"]
    assert assess(plan, a, b, proof, [4, 3, 2, 1, None])["verdict"] == "review"
    assert assess(plan, a, b, proof, [4, 3, 2, 1, 0])["verdict"] == "stop"
    with pytest.raises(ValueError):
        isolated(plan, *batch(100))


def test_no_position_or_ambiguous_shortcut():
    a, b = batch(1)
    for row in a:
        row["alternative"] = row["key"]
    with pytest.raises(ValueError):
        discover(a, b)
    with pytest.raises(ValueError):
        discover([{"id": "same"}] * 4, [{"v": "same"}] * 4)
    with pytest.raises(ValueError):
        discover(*batch(1, 2))


def test_rebind_after_renaming_only_operations_actually_learned():
    plan = discover(*batch(10))
    items = [{"chapter": str(i)} for i in range(20, 25)]
    seals = [{"seal": digest(i["chapter"])} for i in reversed(items)]
    other = discover(items, seals, parent=plan)
    assert other["parent"] == plan["id"] and len(other["rules"]) == 1
    with pytest.raises(ValueError):
        discover(*batch(30), parent=other)
    a = [{"chapter": str(i)} for i in range(35, 40)]
    b = [{"seal": digest(i["chapter"])} for i in a]
    b.append(dict(b[0]))
    reply = check(other, a, b)
    assert reply["links"] == [None, 1, 2, 3, 4]
    assert reply["unused"] == [0, 5]
    with pytest.raises(ValueError):
        isolated(other, [{"chapter": "line 10 + 中文"}], [{"seal": digest("line 10 + 中文")}])


def test_fail_closed_on_duplicate_digest_during_transfer():
    from nivri.link_review import command

    plan = discover(*batch(1))
    learned = command(
        json.dumps(
            dict(
                op="discover",
                parent=plan,
                observed=[dict(document=str(i)) for i in range(11, 15)],
                records=[dict(seal=digest(str(i))) for i in range(11, 15)],
            )
        ).encode()
    )
    assert learned["source_columns"] == 3 and learned["target_columns"] == 1
    request = dict(
        op="evaluate",
        plan=learned["plan"],
        observed=[dict(document=str(i)) for i in range(30, 35)],
        records=[dict(seal=digest(str(i))) for i in [31, 31, 32, 33, 34]],
        expected=[None, 1, 2, 3, 4],
    )
    result = command(json.dumps(request).encode())
    assert result["proof"]["conflicts"] == [dict(observed=[1], records=[0, 1])]
    assert result["assessment"]["verdict"] == "stop"
    assert result["assessment"]["wrong"] == 0 and result["assessment"]["missed"] == 1
    assert result["review"]


def test_blind_score_requires_positive_and_negative_controls_and_original_data():
    p = discover(*batch(20))
    a, b = batch(40)
    proof = check(p, a, b)
    assert assess(p, a, b, proof, [4, 3, 2, 1, 0])["verdict"] == "insufficient"
    assert assess(p, a, b, proof, [4, 3, 2, 1, None])["wrong"] == 1
    for invalid in [[4, 3, 2, 1, 1], [True, 3, 2, 1, None], [4, 3, 2]]:
        with pytest.raises(ValueError):
            assess(p, a, b, proof, invalid)
    proof["links"][0] = None
    with pytest.raises(ValueError):
        assess(p, a, b, proof, [None, 3, 2, 1, 0])
    p["rules"]["seconds"][1] = ["scale", 1, 1]
    with pytest.raises(ValueError):
        check(p, a, b)


def test_ambiguous_marginals_and_training_composites_are_rejected():
    a = [dict(v=i % 3, k=i // 3 + 10) for i in range(9)]
    b = [dict(label=r["v"], position=r["k"]) for r in reversed(a)]
    plan = discover(a, b)
    with pytest.raises(ValueError):
        check(plan, a, b)
    b[0]["label"], b[3]["label"] = b[3]["label"], b[0]["label"]
    b[0]["label"], b[4]["label"] = b[4]["label"], b[0]["label"]
    with pytest.raises(ValueError):
        discover(a, b)


def test_scale_is_inferred_exactly_and_never_rounded_or_relearned():
    def rows(start, step, unit):
        xs = list(range(start, start + 5 * step, step))
        return [dict(cycles=x) for x in xs], [dict(ticks=x * unit // step) for x in xs]

    p = discover(*rows(7, 7, 37))
    assert p["rules"] == dict(ticks=["cycles", ["scale", 37, 7]])
    a, b = rows(70, 7, 37)
    assert check(p, a, b)["links"] == list(range(5))
    a[0]["cycles"] += 1
    with pytest.raises(ValueError):
        check(p, a, b)
    with pytest.raises(ValueError):
        discover(*rows(77, 7, 43), parent=p)


def test_no_training_on_expected_answers_or_out_of_scope_values():
    from nivri.link_review import command

    a, b = batch(1)
    for invalid in [
        dict(op="discover", observed=a, records=b, expected=[]),
        dict(op="audit", observed=a, records=b, plan={}, hidden=True),
        dict(op="other", observed=a, records=b),
    ]:
        with pytest.raises(ValueError):
            command(json.dumps(invalid).encode())
    with pytest.raises(ValueError):
        command(b" " * 4_000_001)
    for value in [True, 1.5, [], {}, None, "", "x" * 65537]:
        with pytest.raises(ValueError):
            discover([dict(x=value)] * 5, b)


def test_public_command_operates_without_a_home_and_never_emits_inputs(tmp_path, monkeypatch):
    import io
    from types import SimpleNamespace

    from nivri import cli

    left, right = batch(8)
    data = json.dumps(dict(op="discover", observed=left, records=right)).encode()
    home = tmp_path / "personal"
    monkeypatch.setenv("NIVRI_HOME", str(home))
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(buffer=io.BytesIO(data)))
    reply = cli.run(["link-evidence"])
    assert not home.exists()
    assert "line 8" not in json.dumps(reply)
    assert reply["target_columns"] == 3


def test_wrong_order_across_columns_does_not_create_a_valid_join():
    a, b = batch(5)
    b[0]["request"], b[1]["request"] = b[1]["request"], b[0]["request"]
    with pytest.raises(ValueError):
        discover(a, b)


def test_multiset_match_alone_cannot_prove_unique_pairing():
    a, b = batch(5)
    with pytest.raises(ValueError):
        discover(a + a, b + b)
