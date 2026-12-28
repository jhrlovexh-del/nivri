"""Counterexamples from receipt review, with separate synthetic transfer checks."""

import pytest

from nivri.connect import agent
from nivri.service import execute, state
from nivri.store import database, export_file, restore_file
from nivri.team import setup


def pair(left, right, same, domain="channel"):
    return dict(left=left, right=right, same=same, domain=domain)


TRAIN = [
    pair("run-19", "run‑19", True),
    pair("run-20", "run–20", True),
    pair("tag-a", "tag‑a", False),
    pair("run-b", "run–b", False),
    pair("case-A", "case-a", False),
    pair("trial-20", "trial-20", True),
]
HELD = [
    pair("clock-41", "clock‑41", True, "cost"),
    pair("clock-p", "clock‑p", False, "cost"),
    pair("book-66", "book–66", True, "growth"),
    pair("book-x", "book–x", False, "growth"),
]


@pytest.fixture
def s():
    with database() as db:
        setup(db, ["A", "B"])
        yield db


def discover(s, training=TRAIN):
    return execute(s, dict(op="proof_discover", role=1, samples=training))


def evaluate(s, plan, cases=HELD, reviewer=2):
    return execute(
        s,
        dict(
            op="proof_evaluate", plan=plan["id"], role=reviewer, samples=cases, basis="independent-log"
        ),
    )


def switch(s, report, enabled=True):
    return execute(s, dict(op="proof_switch", report=report["id"], enabled=enabled, checked=True))


def test_generated_program_transfers_only_after_review(s):
    plan = discover(s)
    assert plan["missed"] == 2 and len(plan["rules"]) == 2
    assert all(r["after"] == "N" for r in plan["rules"])
    assert "run-19" not in str(state(s)["proof_lab"])
    assert not state(s)["proof_lab"]["active"]
    with pytest.raises(ValueError):
        switch(s, plan)
    result = evaluate(s, plan)
    assert result["decision"] == "review" and result["before"] == 2 and result["after"] == 0
    assert result["domains"] == ["cost", "growth"] and not result["adopted"]
    with pytest.raises(ValueError):
        evaluate(s, plan)
    switch(s, result)
    assert state(s)["proof_lab"]["active"]
    with pytest.raises(ValueError):
        switch(s, result)
    switch(s, result, False)
    assert not state(s)["proof_lab"]["active"]
    with pytest.raises(ValueError):
        switch(s, result)


def test_new_alphabet_not_an_inventory(s):
    plan = discover(s, [pair("m:42", "m·42", True), pair("q:a", "q·a", False)])
    assert len(plan["rules"]) == 1 and set(plan["rules"][0]["chars"]) == {":", "·"}
    check = evaluate(
        s, plan, [pair("trial:50", "trial·50", True, "cost"), pair("time:t", "time·t", False, "cost")]
    )
    assert check["decision"] == "review"


def test_no_author_review_no_same_task_no_reversed_or_width_reuse(s):
    plan = discover(s)
    with pytest.raises(ValueError):
        evaluate(s, plan, reviewer=1)
    for bad in (
        pair("run‑19", "run-19", True, "cost"),
        pair("ＲＵＮ", "ｒun-19", False, "cost"),
        pair("clock-32", "clock‑32", True),
        pair("clock-41", "clock‑41", True, "cost"),
    ):
        with pytest.raises(ValueError):
            evaluate(s, plan, HELD + [bad])
    with pytest.raises(ValueError):
        evaluate(s, plan, HELD[:1])
    with pytest.raises(ValueError):
        agent(s, 1, dict(op="proof_discover", samples=TRAIN))


def test_contradiction_and_regression_cannot_activate(s):
    with pytest.raises(ValueError):
        discover(s, TRAIN + [pair("abc-77", "abc‑77", False)])
    plan = discover(s)
    result = evaluate(s, plan, HELD + [pair("txn-57", "txn‑57", False, "cost")])
    assert result["decision"] == "stop" and result["regressions"] == [4]
    with pytest.raises(ValueError):
        switch(s, result)
    assert not state(s)["proof_lab"]["active"]


def test_old_locator_cannot_decide_identity(s):
    from nivri.evidence import locator

    assert locator("run-19") != locator("run‑19")
    assert locator("tag-a") != locator("tag‑a")
    assert locator("run-19") == locator("run-１９")


def test_live_warning_feedback_and_restore(s, tmp_path):
    plan = discover(s)
    report = evaluate(s, plan)
    switch(s, report)
    for i, proof in enumerate(("doc-47", "doc‑47", "tag-z", "tag‑z")):
        s.put("reuse_cost", str(i), proof=proof)
    s.put("channel_event", "1", mode="muse", proof="doc‑47")
    summary = state(s)["proof_lab"]
    (warning,) = summary["warnings"]
    assert warning["domain"] == "cost" and "doc" not in str(warning)
    path = tmp_path / "saved"
    export_file(s, path)
    with database() as restored:
        restore_file(restored, path)
        assert not state(restored)["proof_lab"]["active"]
        with pytest.raises(ValueError):
            switch(restored, report)
    cmd = dict(
        op="proof_feedback", report=report["id"], warning=warning["id"], same=False, checked=True
    )
    with pytest.raises(ValueError):
        execute(s, {**cmd, "warning": "wrong"})
    execute(s, cmd)
    assert not state(s)["proof_lab"]["active"] and state(s)["proof_lab"]["reason"] == "regression"
    assert list(s.get("reuse_cost"))[1]["proof"] == "doc‑47"
    with pytest.raises(ValueError):
        execute(s, cmd)


def test_invalidated_tool_does_not_block_new_training(s, monkeypatch):
    from nivri import evidence_lab as lab

    first = discover(s)
    result = evaluate(s, first)
    switch(s, result)
    monkeypatch.setattr(lab, "engine", lambda: "changed")
    assert state(s)["proof_lab"]["reason"] == "stale"
    assert discover(s)["id"] > result["id"]


def test_worker_failure_is_retained_not_counted_as_a_method_error(s, monkeypatch):
    from nivri import evidence_lab as lab

    plan = discover(s)

    def timeout(*a, **kwargs):
        raise lab.subprocess.TimeoutExpired("offline", 4)

    monkeypatch.setattr(lab.subprocess, "run", timeout)
    assert evaluate(s, plan)["decision"] == "fault"
    assert state(s)["proof_lab"]["decision"] == "fault"
    assert not state(s)["proof_lab"]["available"]


def test_false_alert_automatically_refines_and_needs_fresh_validation(s):
    result = evaluate(s, discover(s))
    switch(s, result)
    for index, proof in enumerate(["22-65", "22‑65"]):
        s.put("reuse_cost", str(index), proof=proof)
    (alert,) = state(s)["proof_lab"]["warnings"]
    execute(
        s, dict(op="proof_feedback", report=result["id"], warning=alert["id"], same=False, checked=True)
    )
    view = state(s)["proof_lab"]
    assert not view["active"] and view["decision"] == "pending" and view["refined"]
    assert any(r["before"] == "L" for r in view["rules"])
    with pytest.raises(ValueError):
        evaluate(s, dict(id=view["plan"]), HELD[2:])
    new = [pair("copy-82", "copy‑82", True, "growth"), pair("37-82", "37‑82", False, "growth")]
    assert evaluate(s, dict(id=view["plan"]), new)["decision"] == "review"


def test_no_transfer_without_gain_in_each_domain(s):
    report = evaluate(
        s, discover(s), HELD[:2] + [pair("m1", "m1", True, "growth"), pair("n", "N", False, "growth")]
    )
    assert report["decision"] == "stop"


def test_unrelated_platforms_are_never_combined(s):
    plan = discover(s, [pair("n-13", "n‑13", True, "cost"), pair("n-b", "n‑b", False, "cost")])
    result = evaluate(s, plan, [pair("r-7", "r‑7", True), pair("r-c", "r‑c", False)])
    switch(s, result)
    s.put("channel_event", "44", mode="muse", proof="origin-5")
    s.put("channel_event", "45", mode="grok", proof="origin‑5")
    assert not state(s)["proof_lab"]["warnings"]
    s.put("channel_event", "46", mode="muse", proof="origin‑5")
    (warning,) = state(s)["proof_lab"]["warnings"]
    cmd = dict(op="proof_inspect", report=result["id"], warning=warning["id"], checked=True)
    with pytest.raises(ValueError):
        agent(s, 1, cmd)
    assert execute(s, cmd) == {"left": "origin-5", "right": "origin‑5"}
    execute(s, dict(**{**cmd, "op": "proof_feedback"}, same=True))
    assert state(s)["proof_lab"]["active"] and state(s)["proof_lab"]["reviewed"] == 1
    assert not state(s)["proof_lab"]["warnings"]
    with pytest.raises(ValueError):
        execute(s, cmd)


def test_rebinding_and_reusing_holdout_invalidates_report(s):
    first = discover(s)
    result = evaluate(s, first)
    s.put("binding", "2", mode="off", target={}, member_id=3)
    with pytest.raises(ValueError):
        switch(s, result)
    next_plan = discover(s)
    with pytest.raises(ValueError):
        evaluate(s, next_plan, HELD)
    with pytest.raises(ValueError):
        evaluate(
            s,
            next_plan,
            [
                pair("book-77", "book‑77", True, "growth"),
                pair("book‑７７", "book-77", True, "growth"),
                pair("book-A", "book‑A", False, "growth"),
            ],
        )


def test_ambiguous_origin_and_non_aligned_examples_do_not_generate_a_tool(s):
    with pytest.raises(ValueError):
        discover(s, [pair("key-7", "key-７", False), pair("run-x", "run−x", True)])
    with pytest.raises(ValueError):
        discover(s, [pair("team-7", "team-7a", True), pair("team-a", "team-ａ", False)])


def test_later_groups_never_change_recorded_evidence(s):
    from nivri import evidence_lab

    result = evaluate(s, discover(s))
    switch(s, result)
    p = s.put("project", "book", artifact="local", version="v1")
    row = dict(
        project_id=p["id"],
        course="used",
        course_basis="task-12",
        research="used",
        research_basis="task‑12",
        engineering="possible",
        competition="possible",
    )
    s.put("route_review", "book", **row)
    before = s.last("route_review", "book")
    (warning,) = evidence_lab.snapshot(s)["warnings"]
    assert warning["domain"] == "growth" and s.last("route_review", "book") == before
    s.put("project", "book", artifact="changed", version="v2")
    assert not evidence_lab.snapshot(s)["warnings"]


def test_restore_hook_failure_is_atomic_even_when_error_is_caught(s, tmp_path, monkeypatch):
    from nivri import evidence_lab

    path = tmp_path / "snapshot"
    export_file(s, path)

    def stop(db):
        db.put("proof_choice", "evidence", enabled=False)
        raise ValueError("interrupted")

    with database() as restored:
        with monkeypatch.context() as patch:
            patch.setattr(evidence_lab, "on_restore", stop)
            with pytest.raises(ValueError, match="interrupted"):
                restore_file(restored, path)
        assert restored.conn.execute("select count(*) from entries").fetchone() == (0,)
        assert restore_file(restored, path)["verified"]


def test_same_interpreter_runs_after_withdrawal_without_answer_key(s, monkeypatch):
    import json

    from nivri import evidence_lab as lab

    plan = discover(s)
    calls = []
    original = lab.subprocess.run

    def inspect(args, **kwargs):
        assert args[-1] == "--rollback" and kwargs["timeout"] == 4
        rules, pairs = json.loads(kwargs["input"])
        assert rules and all(len(row) == 2 and all(type(v) is str for v in row) for row in pairs)
        response = original(args, **kwargs)
        predicted, restored = json.loads(response.stdout)
        assert predicted != restored
        assert restored == [a == b for a, b in pairs]
        calls.append(len(pairs))
        return response

    monkeypatch.setattr(lab.subprocess, "run", inspect)
    assert evaluate(s, plan)["decision"] == "review"
    assert len(calls) == 1


@pytest.mark.parametrize("result", [[], [[]], [[True], [True]], [[0], [False]], [[False], []]])
def test_incomplete_or_non_boolean_worker_output_is_a_fault(s, monkeypatch, result):
    import json
    from types import SimpleNamespace

    from nivri import evidence_lab as lab

    plan = discover(s)
    monkeypatch.setattr(
        lab.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=json.dumps(result))
    )
    assert evaluate(s, plan)["decision"] == "fault"
    assert not state(s)["proof_lab"]["available"]
