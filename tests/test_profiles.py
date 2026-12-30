"""An identity is not a transport. All targets are synthetic and isolated."""

import json

import pytest
from test_dispatch import draft
from test_handoff import complete, confirm
from test_model import fixture

from nivri.connect import agent
from nivri.engine import LocalModel, Runtime
from nivri.handoff import live
from nivri.owner import OwnerChanges
from nivri.service import execute, state
from nivri.store import database, export_file, restore_file

DATA = dict(
    version=1,
    name="Proof",
    lens=4,
    mission="Check assumptions",
    question="What changed?",
    test="Reproduce independently",
    boundary="No uploads",
    skills=["nivri-research"],
)


def profile(**kw):
    return dict(op="profile_import", template=json.dumps({**DATA, **kw}), include_skills=False)


def prepare(gate, s, change):
    return gate.action(s, "personal", dict(op="owner_preview", change=change))


def apply(gate, s, change, view):
    return gate.action(s, "personal", dict(op="owner_confirm", permit=view["permit"], change=change))


def binding(s, person, mode="adapter", **kw):
    d = dict(op="binding", role=person["role"], expected=person["id"], mode=mode)
    if mode != "off":
        d.update(key="demo", project_id=s.last("project", "demo")["id"])
    return {**d, **kw}


def test_preview_cancel_collision_rollback_and_identity(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        gate = OwnerChanges()
        ch = profile()
        before = s.conn.total_changes
        view = prepare(gate, s, ch)
        assert view["view"]["candidate"]["skills"] == []
        assert view["view"]["references"] == DATA["skills"]
        assert s.conn.total_changes == before
        gate.action(s, "personal", dict(op="owner_cancel", permit=view["permit"]))
        with pytest.raises(ValueError):
            apply(gate, s, ch, view)
        with pytest.raises(ValueError):
            execute(s, ch)
        with pytest.raises(ValueError):
            agent(s, 1, ch)
        p = confirm(s, ch)
        m = state(s)["members"][-1]
        assert m["id"] == p["id"] and m["number"] == 3 and m["binding"]["mode"] == "off"
        assert prepare(gate, s, ch)["view"]["conflict"] == 3
        with pytest.raises(ValueError):
            confirm(s, ch)
        with pytest.raises(ValueError):
            confirm(s, dict(draft(d), role=3))
        confirm(s, dict(op="profile_undo", role=3, expected=p["id"]))
        assert len(state(s)["members"]) == 2
        new = confirm(s, dict(ch, include_skills=True))
        assert new["role"] == 4 and state(s)["members"][-1]["skills"] == DATA["skills"]
        with pytest.raises(ValueError):
            confirm(s, binding(s, p))


def test_scoped_claim_review_and_revoke(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        person = confirm(s, dict(op="profile_create", name="Proof", lens=4))
        gate = OwnerChanges()
        req = dict(draft(d), role=3)
        target = binding(s, person)
        b = confirm(s, target)
        view = prepare(gate, s, req)
        assert view["view"]["job"]["binding_id"] == b["id"]
        assert view["view"]["message"] == req["message"]
        other = execute(s, dict(op="project", role=1, key="b", title="B", goal="B", version="v1"))
        with pytest.raises(ValueError):
            confirm(s, dict(req, key="b", expected=other["id"]))
        job = apply(gate, s, req, view)["id"]
        with pytest.raises(ValueError):
            agent(s, 1, dict(op="handoff_claim", job=job))
        complete(s, job, n=3)
        with pytest.raises(ValueError):
            confirm(s, dict(op="handoff_review", job=job, reviewer=3))
        review = confirm(s, dict(op="handoff_review", job=job, reviewer=2))["id"]
        complete(s, review, n=2, result="pass", counterexample="one missing")
        gate.action(s, "personal", dict(op="handoff_accept", job=review))
        assert live(s, review)["status"] == "accepted"
        new = dict(req, message="fresh")
        late = prepare(gate, s, new)
        pending = confirm(s, dict(req, message="pending"))["id"]
        export_file(s, tmp_path / "backup")
    with database(db) as s:
        confirm(s, binding(s, person, "off"))
        confirm(s, target)
        with pytest.raises(ValueError):
            apply(gate, s, new, late)
        assert live(s, pending)["status"] == "stale"
        with pytest.raises(ValueError):
            agent(s, 3, dict(op="handoff_claim", job=pending))
        assert state(s)["members"][-1]["id"] == person["id"]
        assert live(s, review)["accepted"]
    with database() as s:
        restore_file(s, tmp_path / "backup")
        assert state(s)["members"][-1]["binding"]["mode"] == "off"
        with pytest.raises(ValueError):
            confirm(s, req)


def test_model_does_not_activate_on_import(tmp_path):
    db, d = fixture(tmp_path)
    model = LocalModel("offline-v1", 17317)
    runtime = Runtime(model)
    with database(db) as s:
        person = confirm(s, profile())
    ask = dict(d, role=3)
    with pytest.raises(ValueError):
        runtime.action(db, "personal", ask)
    with database(db) as s:
        gate = OwnerChanges(model)
        change = binding(s, person, "model")
        view = prepare(gate, s, change)
        assert view["view"]["target"]["model"] == "offline-v1"
        apply(gate, s, change, view)
        with pytest.raises(ValueError):
            confirm(s, dict(draft(d), role=3))
    preview = runtime.action(db, "personal", ask)
    assert "No uploads" in str(preview["messages"])
    with pytest.raises(ValueError):
        Runtime(LocalModel("offline-v2", 17317)).action(db, "personal", ask)
    with database(db) as s:
        confirm(s, binding(s, person, "off"))
    with pytest.raises(ValueError):
        runtime.action(db, "personal", dict(ask, op="model_run", permit=preview["permit"]))


@pytest.mark.parametrize(
    "payload",
    [
        dict(version=2),
        dict(version=True),
        dict(lens=True),
        dict(grant=True),
        dict(provider="remote"),
        dict(secret="synthetic"),
        dict(skills=["../tool"]),
        dict(skills=["nivri-research"] * 2),
        dict(skills=[{"cmd": "run"}]),
        dict(name="C:\\private"),
        dict(mission="api_key=example"),
        dict(question="<script>"),
        dict(boundary="token: synthetic"),
        dict(test="file:///private"),
        dict(test="bad\u202ename"),
        dict(mission="..\u002fdata"),
    ],
)
def test_no_implicit_import_capabilities(tmp_path, payload):
    db, _ = fixture(tmp_path)
    with database(db) as s:
        with pytest.raises(ValueError):
            confirm(s, profile(**payload))
        assert s.conn.total_changes == 0


def test_import_permit_is_bound_to_content_and_workspace(tmp_path):
    db, _ = fixture(tmp_path)
    gate = OwnerChanges()
    with database(db) as s:
        ch = profile()
        with pytest.raises(ValueError):
            prepare(gate, s, dict(ch, template='{"lens":1,' + ch["template"][1:]))
        for bad in (dict(ch, include_skills=True), profile(name="Changed")):
            view = prepare(gate, s, ch)
            with pytest.raises(ValueError):
                apply(gate, s, bad, view)
            with pytest.raises(ValueError):
                apply(gate, s, ch, view)
        view = prepare(gate, s, ch)
        with pytest.raises(ValueError):
            gate.action(s, "demo", dict(op="owner_confirm", change=ch, permit=view["permit"]))
        assert s.conn.total_changes == 0
        one = prepare(gate, s, ch)
        concurrent = prepare(gate, s, ch)
        apply(gate, s, ch, one)
        for old in (one, concurrent):
            with pytest.raises(ValueError):
                apply(gate, s, ch, old)


def test_orca_binding_checks_recipient_before_lookup(tmp_path):
    from test_orca_handoff import Mail

    from scripts.orca_handoff import relay

    db, d = fixture(tmp_path)
    with database(db) as s:
        person = confirm(s, profile())
        confirm(s, binding(s, person, "orca", recipient="one"))
        job = confirm(s, dict(draft(d), role=3))["id"]
        for cmd in [dict(op="handoff_claim", job=job), dict(op="context")]:
            with pytest.raises(ValueError):
                agent(s, 3, cmd)
    with pytest.raises(ValueError):
        relay(db, 3, job, "wrong", call=lambda *a: pytest.fail("wrong target lookup"))
    offline = Mail()
    view = relay(db, 3, job, "one", call=offline)
    assert not view["sent"] and offline.sent == []
    relay(db, 3, job, "one", view["confirm"], call=offline, attempts=1)
    with database(db) as s:
        assert live(s, job)["matched"] and len(offline.sent) == 1
        confirm(s, binding(s, person, "off"))
        assert live(s, job)["status"] == "stale"
        with pytest.raises(ValueError):
            confirm(s, dict(op="profile_undo", role=3, expected=person["id"]))


def test_new_model_cannot_inherit_assessment_or_complete_old_run(tmp_path):
    import threading

    from test_model import answer, wait

    db, d = fixture(tmp_path)
    model = LocalModel("model-one", 17317)
    gate = OwnerChanges(model)
    with database(db) as s:
        person = confirm(s, profile())
        change = binding(s, person, "model")
        apply(gate, s, change, prepare(gate, s, change))
        exam = dict(op="exam", role=3, version="v1")
        ticket = execute(s, exam)
        grade = dict(
            op="grade",
            role=3,
            answers=["one", "two"],
            receipt="synthetic",
            seconds=1,
            cost_milli=0,
            repeats=0,
            fit=1,
        )
        execute(s, dict(grade, key=ticket["key"]))
        assert state(s)["members"][-1]["latest_grade"]
        pending = execute(s, exam)
    started = threading.Event()
    release = threading.Event()

    def slow(body, control):
        started.set()
        release.wait(5)
        return answer(body, control)

    rt = Runtime(model, infer=slow)
    ask = dict(d, role=3)
    permit = rt.action(db, "personal", ask)["permit"]
    rt.action(db, "personal", dict(ask, op="model_run", permit=permit))
    try:
        assert started.wait(2)
        with database(db) as s:
            other = OwnerChanges(LocalModel("model-two", 17317))
            apply(other, s, change, prepare(other, s, change))
            assert state(s)["members"][-1]["latest_grade"] is None
            assert len(state(s)["grades"]) == 1 and state(s)["exams"] == []
            with pytest.raises(ValueError):
                execute(s, dict(grade, key=pending["key"]))
    finally:
        release.set()
    row = wait(db)
    assert row["status"] == "stale" and "text" not in row


def test_member_revision_invalidates_binding_and_does_not_free_number(tmp_path):
    db, d = fixture(tmp_path)
    with database(db) as s:
        p = confirm(s, profile())
        confirm(s, binding(s, p))
        job = confirm(s, dict(draft(d), role=3))["id"]
        ticket = agent(s, 3, dict(op="handoff_claim", job=job))
        execute(
            s,
            dict(
                op="member",
                role=3,
                expected=p["id"],
                lens=1,
                name="New",
                why="work",
                authority="operator",
            ),
        )
        assert state(s)["members"][-1]["binding"]["mode"] == "off"
        with pytest.raises(ValueError):
            agent(
                s,
                3,
                dict(op="handoff_reply", job=job, claim=ticket["claim"], result="done", text="late"),
            )
        assert live(s, job)["status"] == "stale"


def test_foreign_fields_are_data_only(tmp_path):
    db, _ = fixture(tmp_path)
    with database(db) as s:

        def copy(raw):
            return confirm(s, dict(op="agent_copy", template=raw, lens=4))

        data = dict(name="Writer", instructions="Write concise prose")
        for bad in (
            dict(data, tools=[]),
            dict(data, model="other"),
            dict(data, instructions="password: value"),
        ):
            with pytest.raises(ValueError):
                copy(json.dumps(bad))
        result = copy(json.dumps(data))
        row = s.last("member", result["key"])
        assert row["source_format"] == "name_instructions" and row["managed"]
        assert row["mission"] == data["instructions"] and not row["skills"]
        with pytest.raises(ValueError):
            copy(json.dumps(data))
