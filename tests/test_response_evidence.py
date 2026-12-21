"""An exact source location is a reason to check, never a verdict or a vote."""

import pytest
from test_handoff import complete, confirm
from test_model import fixture

from nivri import handoff
from nivri.service import execute, state
from nivri.store import database, encode
from nivri.team import setup


def seat(s, role, position, evidence):
    return execute(
        s,
        dict(
            op="opinion",
            key="round",
            role=role,
            position=position,
            evidence=evidence,
            falsifier="measure again",
            unknowns="loss",
        ),
    )


def meeting(s):
    setup(s, ["First", "Second", "Third"])
    execute(
        s,
        dict(
            op="council",
            key="round",
            role=1,
            panel=[1, 2, 3],
            question="Use measured values.\nFormat A|B only.",
            material="A|B is also cited here.",
        ),
    )


def test_repeated_template_and_lossy_evidence_match_are_different(tmp_path):
    db = tmp_path / "state"
    with database(db) as s:
        meeting(s)
        seat(s, 1, "A|B", "rate 1.5")
        assert "source_matches" not in encode(state(s))
        seat(s, 2, "A|B", "rate 15")
        seat(s, 3, "4|9", "rate 15")
        assert "source_matches" not in encode(state(s))
        assert "rate 1.5" not in encode(state(s))
        view = execute(s, dict(op="reveal", key="round", chair=True))
        p = view["pressure"]
        assert p["same_evidence"] == [[2, 3]]
        assert p["source_matches"] == [
            dict(roles=[1, 2], line=2, source="question", count=1, material=dict(line=1, count=1))
        ]
        assert p["differences"] == [dict(roles=[1, 2], left="rate 1.5", right="rate 15")]
        assert not view["decision"] and not view["challenges"]
    with database(db) as s:
        assert execute(s, dict(op="meeting", key="round")) == view
        execute(
            s,
            dict(
                op="challenge",
                key="round",
                role=2,
                target=1,
                reason="check decimal",
                evidence="new measurement",
            ),
        )
        choice = execute(
            s,
            dict(
                op="decide",
                key="round",
                chair=True,
                decision="hold",
                dissent="wait",
                reopen="new sample",
            ),
        )
        after = execute(s, dict(op="meeting", key="round"))
        assert after["pressure"] == dict(p, decided=True)
        assert len(after["challenges"]) == 1 and after["decision"]["id"] == choice["id"]


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("x=-8", "x=8"),
        ("1 2", "12"),
        ("ID-13", "ID13"),
        ("x=1/2", "x=12"),
        ("甲、乙", "甲乙"),
        ("3.4", "34"),
        ("8%", "8"),
    ],
)
def test_different_marks_do_not_become_same_evidence(a, b):
    with database() as s:
        meeting(s)
        for r, v in enumerate([a, b, "other"], 1):
            seat(s, r, "ok", v)
        p = execute(s, dict(op="reveal", key="round", chair=True))["pressure"]
        assert p["same_evidence"] == []
        assert p["differences"][0]["roles"] == [1, 2]
        assert not p["source_matches"]


def test_no_part_of_identifier_as_evidence_and_no_single_vote():
    with database() as s:
        meeting(s)
        seat(s, 1, "also cited here", "evidence A")
        seat(s, 2, "also cited here", "independent B")
        seat(s, 3, "A|B", "third")
        p = execute(s, dict(op="reveal", key="round", chair=True))["pressure"]
        assert p["source_matches"] == [dict(roles=[1, 2], source="material", line=1, count=1)]
        assert not p["differences"]


def test_task_match_does_not_grant_or_invalidate_review(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        item = execute(
            s,
            dict(
                op="note",
                kind="request",
                role=1,
                key="demo",
                expected=d["expected"],
                message="Send one row.\nExample: width|height.\nwidth|height",
            ),
        )
        job = confirm(
            s, dict(op="handoff", key="demo", expected=d["expected"], note=item["id"], memory_ids=[])
        )["id"]
        assert "source_match" not in handoff.live(s, job)
        complete(s, job, text="width|height")
        a = handoff.live(s, job)
        assert a["status"] == "submitted"
        assert a["source_match"] == dict(line=2, count=2)
        review = confirm(s, dict(op="handoff_review", job=job, reviewer=2))["id"]
        complete(s, review, 2, result="pass", text="legitimate citation", counterexample="another row")
        assert handoff.live(s, review)["status"] == "pass"
        assert "source_match" not in handoff.live(s, review)
        assert not handoff.live(s, review)["accepted"]
        assert handoff.rows(s)[0]["source_match"] == dict(line=2, count=2)


@pytest.mark.parametrize(
    ("source", "reply"),
    [
        ("old UNIT|RESULT", "IT|RESULT"),
        ("A|B1", "A|B"),
        ("1.50", "1.5"),
        ("v -1.5", "1.5"),
        ("1.5.0", "1.5"),
        ("1/2/3", "2/3"),
        ("ok", "ok"),
        ("yes", "yes"),
        ("......", "..."),
        ("x\ny", "x\ny"),
        ("unit|result", "UNIT|result"),
        ("A B", "A|B"),
        ("1234", "2"),
    ],
)
def test_prompt_substrings_and_short_labels_are_not_sufficient(source, reply):
    from nivri.response_evidence import locate

    assert locate(source, reply) is None


def test_only_location_no_copy_or_evaluation():
    from nivri.response_evidence import locate

    assert locate("context\r\nCopy [name]|[unit] here.", " [name]|[unit] ") == dict(line=2, count=1)
    assert locate("sample\n格式为「甲；乙」", "甲；乙") == dict(line=2, count=1)
    assert locate("x\n 23.9, counts", "23.9") == dict(line=2, count=1)
    assert locate("row 1\nfirst field row 1", "row 1") == dict(line=1, count=2)


def test_preserve_significant_unit_case_and_show_small_excerpt():
    from nivri.response_evidence import compare

    prefix = "z" * 400
    groups, differences = compare(
        [dict(role=1, evidence=prefix + " 5 mW"), dict(role=2, evidence=prefix + " 5 MW")]
    )
    assert not groups and len(differences) == 1
    assert len(differences[0]["left"]) < 32 and differences[0]["right"].endswith("MW")


def test_first_capital_and_whitespace_do_not_hide_the_actual_differing_value():
    from nivri.response_evidence import compare

    rows = [
        dict(role=1, evidence="Study " + ("a   " * 30) + "1.5 mm"),
        dict(role=2, evidence="study " + ("a " * 30) + "15 mm"),
    ]
    _, [witness] = compare(rows)
    assert witness["left"].endswith("1.5 mm") and witness["right"].endswith("15 mm")


def test_requested_quote_keeps_separate_source_counts():
    from nivri.response_evidence import shared

    quote = "tool version 3.4.5"
    answers = [dict(position=quote, role=r) for r in (1, 2)]
    sources = dict(question=f"Quote [{quote}]", material=f"{quote}0\n{quote}\n{quote}")
    assert shared(answers, sources) == [
        dict(roles=[1, 2], source="question", line=1, count=1, material=dict(line=2, count=2))
    ]
    sources["material"] = quote + ".1"
    assert shared(answers, sources) == [dict(roles=[1, 2], source="question", line=1, count=1)]


def test_distinct_claims_can_cite_the_same_page_only_after_reveal(tmp_path):
    path = tmp_path / "round"
    url = "https://example.invalid/record"
    with database(path) as s:
        meeting(s)
        seat(s, 1, "approved", "majority\n" + url + "\n" + url)
        seat(s, 2, "objected", url + "\ndissent")
        seat(s, 3, "defer", url + "/separate")
        hidden = encode(state(s))
        assert url not in hidden and "shared_links" not in hidden
        view = execute(s, dict(op="reveal", key="round", chair=True))
        check = view["pressure"]
        assert check["shared_links"] == [[dict(role=1, line=2), dict(role=2, line=1)]]
        assert not check["same_evidence"] and not check["decided"]
        assert url not in encode(check)
    with database(path) as s:
        assert execute(s, dict(op="meeting", key="round")) == view


@pytest.mark.parametrize("suffix", ["?q=sample", "#excerpt", " as an example", ""])
def test_no_extra_notice_for_ambiguous_or_identical_evidence(suffix):
    url = "https://example.invalid/article" + suffix
    with database() as s:
        meeting(s)
        seat(s, 1, "hold", "one\n" + url)
        seat(s, 2, "act", ("two" if suffix else "one") + "\n" + url)
        seat(s, 3, "other", "another source")
        check = execute(s, dict(op="reveal", key="round", chair=True))["pressure"]
        assert not check["shared_links"]
        if not suffix:
            assert check["same_evidence"] == [[1, 2]]


@pytest.mark.parametrize("symbol", ["Mmol", "Mmol/L", "Mrad", "Plm", "Ykat", "Zsr", "Qlx", "Rcd"])
def test_case_sensitive_prefixes_remain_distinct_in_leading_units(symbol):
    with database() as s:
        meeting(s)
        a, b = symbol + " = 2", symbol[0].lower() + symbol[1:] + " = 2"
        seat(s, 1, "hold", a)
        seat(s, 2, "compare", b)
        seat(s, 3, "wait", b)
        assert symbol not in encode(state(s))
        check = execute(s, dict(op="reveal", key="round", chair=True))["pressure"]
        assert check["same_evidence"] == [[2, 3]]
        assert check["differences"] == [dict(roles=[1, 2], left=a, right=b)]
        assert not check["decided"]


def test_units_keep_a_common_page_visible_without_merging_the_claims():
    from nivri.response_evidence import compare, shared_links

    page = "https://example.invalid/table"
    claims = [dict(role=i, evidence=unit + "\n" + page) for i, unit in enumerate(("Mmol", "mmol"), 1)]
    assert shared_links(claims) == [[dict(role=1, line=2), dict(role=2, line=2)]]
    similar, differences = compare(claims)
    assert not similar and differences == [dict(roles=[1, 2], left="Mmol…", right="mmol…")]
    for claim in claims:
        claim["evidence"] = page + "\u2028" + claim["evidence"]
    assert compare(claims)[1] == [dict(roles=[1, 2], left="…Mmol…", right="…mmol…")]
    for word in ("Study", "Radial", "Molecular"):
        similar, differences = compare(
            [dict(role=1, evidence=word + " source."), dict(role=2, evidence=word.lower() + " source")]
        )
        assert similar == [[1, 2]] and not differences
