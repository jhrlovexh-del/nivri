import json

import pytest
from test_handoff import confirm
from test_model import answer, fixture, wait
from test_profiles import apply, binding, prepare, profile

from nivri import compatible, provider
from nivri.engine import Runtime
from nivri.owner import OwnerChanges
from nivri.store import database


def test_explicit_public_question_only(tmp_path, monkeypatch):
    db, question = fixture(tmp_path)
    gate = OwnerChanges()

    def commit(s, change):
        return apply(gate, s, change, prepare(gate, s, change))

    with database(db) as s:
        person = confirm(s, profile())
        key = commit(s, dict(op="model_add", model="local", port=19082, tokens=64, timeout=12))["key"]
        commit(s, binding(s, person, "model", model_key=key))
    target = compatible.Endpoint("model.example.org", "example", True, auth="none")
    monkeypatch.setenv("NIVRI_HTTPS_MODELS", json.dumps([target.info()]))
    sent = []

    def fake(body, control):
        assert control.config == target
        sent.append(body)
        return answer(body, control)

    rt = Runtime(None, fake)
    d = dict(question, role=person["role"], once=target.key)
    with pytest.raises(ValueError):
        rt.action(db, "personal", d)
    d["evidence"] = []
    with pytest.raises(ValueError):
        rt.action(db, "demo", d)
    preview = rt.action(db, "personal", d)
    request = dict(d, op="model_run", permit=preview["permit"])
    with pytest.raises(ValueError):
        rt.action(db, "personal", request)
    assert not sent
    request["external_ack"] = target.key
    rt.action(db, "personal", request)
    assert wait(db)["status"] == "succeeded"
    assert rt.action(db, "personal", request)["duplicate"]
    assert len(sent) == 1 and sent[0]["messages"][1]["content"] == d["message"]
    assert "private" not in json.dumps(sent)
    with database(db) as s:
        commit(s, binding(s, person, "model", model_key=target.key))
    default = {k: v for k, v in d.items() if k != "once"}
    selected = rt.action(db, "personal", default)
    assert selected["host"] == target.host
    with pytest.raises(ValueError):
        rt.action(db, "personal", dict(default, op="model_run", permit=selected["permit"]))
    assert rt.action(db, "personal", dict(default, once=key))["port"] == 19082
    monkeypatch.delenv("NIVRI_HTTPS_MODELS")
    with pytest.raises(ValueError):
        rt.action(db, "personal", d)


def test_endpoint_constraints_and_no_redirect(monkeypatch):
    for host in ("localhost", "user@my.example.org", "http://my.example.org", "192.168.1.1"):
        with pytest.raises(ValueError):
            compatible.Endpoint(host, "m", True)
    with pytest.raises(ValueError):
        compatible.Endpoint("my.example.org", "m", False)
    with pytest.raises(ValueError):
        compatible.Endpoint("my.example.org", "m", True, path="/?key=x")
    requests = []

    class Fake:
        status = 307

        def connect(self):
            pass

        def request(self, *args, **kwargs):
            requests.append(args)

        def getresponse(self):
            return self

        def close(self):
            pass

    monkeypatch.setattr(provider.http.client, "HTTPSConnection", lambda *a, **k: Fake())
    target = compatible.Endpoint(
        "model.example.org", "m", True, path="/custom/chat/completions", auth="none"
    )
    with pytest.raises(provider.ProviderError):
        provider.infer({}, provider.Control(target))
    assert requests == [("POST", target.path)]
