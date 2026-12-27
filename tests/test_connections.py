"""Regression checks for independent identities, application selection and handoff boundaries."""

import json

import pytest
from test_model import fixture
from test_profiles import apply, binding, prepare

from nivri import connections, native_apps, profiles, team
from nivri.engine import Runtime, resolve_member
from nivri.owner import OwnerChanges
from nivri.service import state
from nivri.store import database, encode


def commit(s, gate, change):
    return apply(gate, s, change, prepare(gate, s, change))


def test_no_preset_required_and_no_inherited_specialty(tmp_path):
    db, query = fixture(tmp_path)
    gate = OwnerChanges()
    with database(db) as s:
        for n in range(3, 10):
            member = commit(
                s,
                gate,
                dict(
                    op="profile_create", name=f"Maker {n}", mission="Edit documentaries\nCheck pacing"
                ),
            )
        assert member["role"] == 9
        assert [m["lens"] for m in state(s)["members"]] == [1, 2] + [0] * 7
        assert "Check pacing" in team.soul(s, 9)
        assert profiles.public_template(s, 9)["skills"] == []
        assert "pacing" not in encode(profiles.public_template(s, 9))
        assert team.plan(s, dict(role=9, kind="critical"))["candidates"]
        new = commit(
            s,
            gate,
            dict(
                op="agent_copy",
                template=json.dumps(dict(name="Reader", instructions="Summarize passages")),
            ),
        )
        assert team.member(s, new["role"])["lens"] == 0
        for lens in (True, None, 7, "0"):
            with pytest.raises(ValueError):
                prepare(gate, s, dict(op="profile_create", name="hidden", lens=lens))
        with pytest.raises(ValueError):
            prepare(
                gate,
                s,
                dict(
                    op="agent_copy",
                    template=json.dumps(dict(name="Reader", instructions="go", model="x")),
                ),
            )


def test_account_import_preview_change_pause_and_expiry(tmp_path, monkeypatch):
    db, d = fixture(tmp_path)
    rt = Runtime(None)
    gate = OwnerChanges()
    app = connections.AppModel("codex", "one", "a" * 64)
    local = connections.LocalModel("two", 18220)
    local_key = connections.digest(local.info())
    with database(db) as s:
        ch = dict(
            op="profile_create",
            name="Film",
            mission="Edit documentaries",
            use_model=dict(model_key=app.key, key="demo", project_id=d["expected"]),
        )
        with pytest.raises(ValueError):
            prepare(gate, s, ch)
        gate.directory.offer({app.key: app, local_key: local})
        with pytest.raises(ValueError):
            gate.action(s, "demo", dict(op="owner_preview", change=ch))
        pre = prepare(gate, s, ch)
        assert not connections.connected(s)
        person = apply(gate, s, ch, pre)
        assert connections.connected(s)[app.key] == app
        with pytest.raises(ValueError):
            resolve_member(s, team.member(s, person["role"]), s.last("project", "demo"), None, {})
    request = dict(d, role=person["role"], evidence=[])

    def preview(**kw):
        return rt.action(db, "personal", dict(request, **kw))

    out = preview()
    assert out["messages"][1]["content"] == request["message"]
    shared = preview(share_mission=True)
    assert "Edit documentaries" in encode(shared["messages"])
    assert "private title" not in encode(shared["messages"])
    for extra in [
        dict(memory_ids=[]),
        dict(evidence=d["evidence"]),
        dict(share_mission=False),
        dict(op="model_run", permit=out["permit"]),
        dict(op="model_run", permit=out["permit"], external_ack=app.key, share_mission=True),
    ]:
        with pytest.raises(ValueError):
            preview(**extra)
    with pytest.raises(ValueError, match="额度"):
        preview(op="model_run", permit=out["permit"], external_ack=app.key)
    preview(op="model_return", permit=out["permit"], external_ack=app.key, returned_text="manual")
    with database(db) as s:
        assert not list(s.get("run"))
        assert "本人回填" in s.last("note", "demo")["message"]
        commit(s, gate, dict(op="model_pause", model_key=app.key, paused=True))
        with pytest.raises(ValueError):
            prepare(gate, s, dict(op="model_import", model_key=app.key))
    with pytest.raises(ValueError):
        preview()
    with database(db) as s:
        commit(s, gate, dict(op="model_pause", model_key=app.key, paused=False))
        commit(s, gate, binding(s, person, "model", model_key=local_key))
        assert team.member(s, person["role"])["id"] == person["id"]
    with pytest.raises(ValueError):
        preview(op="model_run", permit=out["permit"], external_ack=app.key)
    assert "Edit documentaries" in encode(preview()["messages"])
    assert "工程" not in encode(preview()["messages"])


@pytest.mark.parametrize(("client", "slot"), [("freebuff", "Freebuff"), ("claude", "claude-manual")])
def test_new_chat_is_atomic_and_manual_text_never_becomes_a_receipt(tmp_path, client, slot):
    db = tmp_path / "private.sqlite3"
    gate = OwnerChanges()
    rt = Runtime(None)
    app = connections.AppModel(client, slot, "manual")
    gate.directory.offer({app.key: app})
    with database(db) as s:
        team.setup(s)
        change = dict(
            op="profile_create", name="Tutor", use_model=dict(model_key=app.key, new_chat=True)
        )
        view = prepare(gate, s, change)
        assert not team.members(s) and not list(s.get("project"))
        m = apply(gate, s, change, view)
        p = s.last("project", m["project"])
        assert p["owner"] == m["role"]
    d = dict(op="model_preview", role=m["role"], key=m["project"], expected=p["id"], message="review")
    preview = rt.action(db, "personal", d)
    cmd = dict(d, external_ack=app.key, permit=preview["permit"])
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(cmd, op="model_run"))
    reply = dict(cmd, op="model_return", returned_text="Manual answer")
    rt.action(db, "personal", reply)
    with pytest.raises(ValueError):
        rt.action(db, "personal", reply)
    with database(db) as s:
        assert not list(s.get("run"))
        assert "本人回填" in s.last("note", p["key"])["message"]
        profiles.on_restore(s)
        assert not connections.connected(s)


def test_cli_listings_are_not_account_or_inference_claims():
    assert native_apps.parse_catalog(
        "grok", "You are logged in with cursor.com.\n - default\n * example (default)\n - other\n"
    ) == ("cursor.com", ["example", "other"])
    assert native_apps.parse_catalog("antigravity", "sample\tSample\n") == ("current", ["sample"])
    with pytest.raises(connections.ProviderError):
        native_apps.parse_catalog("grok", " - example")
    for d in [
        dict(provider="untrusted"),
        dict(provider="grok", command="override"),
        dict(provider="local", port=80),
    ]:
        with pytest.raises(ValueError):
            connections.discover(dict(op="model_discover", **d))


def test_orca_minimal_copy(tmp_path):
    db, _ = fixture(tmp_path)
    gate = OwnerChanges()
    raw = json.dumps(
        dict(id="source", name="Reader", agent="other", members=["hidden"], skillProjects=["private"])
    )
    change = dict(op="agent_copy", template=raw, soul="Read evidence\nChallenge assumptions")
    with database(db) as s:
        view = prepare(gate, s, change)
        assert "hidden" not in encode(view) and "private" not in encode(view)
        with pytest.raises(ValueError):
            apply(gate, s, dict(change, soul="changed"), view)
        row = commit(s, gate, change)
        person = team.member(s, row["role"])
        assert person["source_format"] == "orca_home" and person["mission"] == change["soul"]
        assert profiles.route(s, person)["mode"] == "off"
        for bad in ["secret=abc", "a\n../x"]:
            with pytest.raises(ValueError):
                prepare(gate, s, dict(change, soul=bad))


def test_separate_issuers_and_block_unmetered():
    assert connections.APPS["cursor"].commands == ("cursor-agent",)
    assert connections.APPS["grok"].commands == ("grok",)
    with pytest.raises(ValueError):
        connections.LocalModel("vendor/Sky-Dive", 8080)
    with pytest.raises(ValueError, match="额度"):
        connections.AppModel("codex", "x", "a" * 64).control()


def test_restart_temporary_then_rebind_retains_history(tmp_path):
    from test_model import answer, wait

    from nivri.engine import runs

    db, d = fixture(tmp_path)
    gate = OwnerChanges()
    models = [connections.LocalModel(name, 18881) for name in ("north", "south")]
    a, b = [connections.digest(m.info()) for m in models]
    gate.directory.offer(dict(zip([a, b], models, strict=True)))
    with database(db) as s:
        person = commit(
            s,
            gate,
            dict(
                op="profile_create",
                name="Proof",
                mission="Check evidence",
                use_model=dict(model_key=a, key="demo", project_id=d["expected"]),
            ),
        )
        commit(s, gate, dict(op="model_import", model_key=b))
    d = dict(d, role=person["role"], evidence=[])
    rt = Runtime(None, infer=answer)
    preview = rt.action(db, "personal", d)
    rt.action(db, "personal", dict(d, op="model_run", permit=preview["permit"]))
    first = wait(db)
    assert first["model"] == "north"
    rt = Runtime(None, infer=answer)
    assert rt.action(db, "personal", dict(d, once=b))["model"] == "south"
    old = rt.action(db, "personal", d)
    assert old["model"] == "north"
    with database(db) as s:
        commit(s, OwnerChanges(), binding(s, person, "model", model_key=b))
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(d, op="model_run", permit=old["permit"]))
    assert Runtime(None).action(db, "personal", d)["model"] == "south"
    with database(db) as s:
        assert team.member(s, person["role"])["id"] == person["id"]
        assert runs(s)[0]["receipt"] == first["receipt"]


def test_disabled_destination_cannot_hide_behind_model_alias():
    from nivri.compatible import Endpoint

    with pytest.raises(ValueError):
        Endpoint("sky-dive.example.org", "default", True)
    with pytest.raises(ValueError):
        Endpoint("api.example.org", "default", True, path="/SkyDive/chat/completions")
