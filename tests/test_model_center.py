import pytest
from test_handoff import confirm
from test_model import fixture
from test_profiles import apply, binding, prepare, profile

from nivri.engine import Runtime
from nivri.owner import OwnerChanges
from nivri.store import database


def test_two_members_and_one_question(tmp_path):
    db, question = fixture(tmp_path)
    gate = OwnerChanges()

    def commit(s, change):
        return apply(gate, s, change, prepare(gate, s, change))

    with database(db) as s:
        a, b = confirm(s, profile()), confirm(s, profile(name="Other"))

        def add(name, port):
            return commit(s, dict(op="model_add", model=name, port=port, tokens=128, timeout=60))["key"]

        one, two = add("one", 18201), add("two", 18202)
        with pytest.raises(ValueError):
            add("one", 18201)
        for person, key in ((a, one), (b, two)):
            commit(s, binding(s, person, "model", model_key=key))

    rt = Runtime(None)

    def preview(person, **kw):
        return rt.action(db, "personal", dict(question, role=person["role"], **kw))

    old = preview(a)
    assert old["model"] == "one"
    assert preview(b)["port"] == 18202
    with database(db) as s:
        commit(s, binding(s, a, "model", model_key=two))
    with pytest.raises(ValueError):
        preview(a, op="model_run", permit=old["permit"])
    rt = Runtime(None)
    assert preview(a, once=one)["port"] == 18201
    assert preview(a)["port"] == preview(b)["port"] == 18202
    with pytest.raises(ValueError):
        preview(a, once="unknown")
    with pytest.raises(ValueError):
        preview(a, once=one, memory_ids=[1])
    with database(db) as s:
        commit(s, binding(s, a, "model", model_key=one))
    assert preview(a)["model"] == "one"
    assert preview(b)["model"] == "two"
    permit = preview(b, once=one)["permit"]
    toggle = dict(op="model_pause", model_key=one, paused=True)
    with database(db) as s:
        commit(s, toggle)
    with pytest.raises(ValueError):
        preview(a)
    assert preview(b)["model"] == "two"
    with database(db) as s:
        commit(s, dict(toggle, paused=False))
    assert preview(a)["model"] == "one"
    with pytest.raises(ValueError):
        preview(b, once=one, op="model_run", permit=permit)


def test_review_only_for_other_plain_reply(tmp_path):
    from test_model import answer, wait

    from nivri.provider import LocalModel

    db, d = fixture(tmp_path)
    rt = Runtime(LocalModel("unit", 8081), infer=answer)

    def send(change):
        permit = rt.action(db, "personal", change)["permit"]
        rt.action(db, "personal", dict(change, op="model_run", permit=permit))
        return wait(db)

    denied = send(d)
    first = send(dict(d, evidence=[]))
    review = dict(d, role=1, message="Critique", critique=first["receipt"], evidence=[])
    messages = str(rt.action(db, "personal", review)["messages"])
    assert "unverified" in messages and d["message"] not in messages
    for bad in (
        dict(review, role=2),
        dict(review, critique=denied["receipt"]),
        dict(review, memory_ids=[1]),
    ):
        with pytest.raises(ValueError):
            rt.action(db, "personal", bad)
    rt.infer = lambda body, control: dict(text=review["message"], finish="stop")
    result = send(review)
    assert result["echoed_question"]
    assert result["source_run"] == first["id"]
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(d, critique=result["receipt"]))


def test_restore_keeps_locations_inactive_until_owner_review(tmp_path):
    from nivri.model_center import catalog
    from nivri.store import export_file, restore_file

    path, _ = fixture(tmp_path)
    gate = OwnerChanges()
    snapshot = tmp_path / "export.jsonl"
    with database(path) as s:
        change = dict(op="model_add", model="local-a", port=18200, tokens=128, timeout=45)
        key = apply(gate, s, change, prepare(gate, s, change))["key"]
        export_file(s, snapshot)
    with database(tmp_path / "new.sqlite3") as s:
        restore_file(s, snapshot)
        assert not catalog(s, None)
        assert list(catalog(s, None, paused=True)) == [key]
        resume = dict(op="model_pause", model_key=key, paused=False)
        apply(gate, s, resume, prepare(gate, s, resume))
        assert list(catalog(s, None)) == [key]


@pytest.mark.parametrize("paused", [0, 1])
def test_pause_and_resume_during_temporary_run_cannot_publish_old_reply(tmp_path, paused):
    from test_model import answer, wait

    from nivri import profiles

    db, d = fixture(tmp_path)
    with database(db) as s:
        person = confirm(s, profile())
        keys = [
            confirm(s, dict(op="model_add", model=name, port=18204, tokens=128, timeout=60))["key"]
            for name in ("alpha", "beta")
        ]
        confirm(s, binding(s, person, "model", model_key=keys[0]))
        before = profiles.exam_stamp(s, person["role"])

    def interrupted(body, control):
        with database(db) as s:
            for value in (True, False):
                confirm(s, dict(op="model_pause", model_key=keys[paused], paused=value))
        return answer(body, control)

    rt = Runtime(None, infer=interrupted)
    request = dict(d, role=person["role"], once=keys[1])
    permit = rt.action(db, "personal", request)["permit"]
    rt.action(db, "personal", dict(request, op="model_run", permit=permit))
    result = wait(db)
    assert result["status"] == "stale" and "text" not in result
    with database(db) as s:
        assert profiles.same_exam(before, profiles.exam_stamp(s, person["role"])) == bool(paused)
