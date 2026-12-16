from fastapi.testclient import TestClient

from nivri.web import app_for

URL = "http://127.0.0.1:7316"


def test_web(tmp_path):
    c = TestClient(app_for(tmp_path), base_url=URL)
    assert c.get("/api/demo", headers={"Host": "bad.invalid"}).status_code == 403
    doc = c.get("/api/demo").json()
    assert len(doc["state"]["members"]) == 6 and not c.get("/api/personal").json()["state"]["members"]
    d = dict(op="member", name="B", lens=6)
    assert c.post("/api/demo", json=d).status_code == 403
    c.headers.update({"x-nivri": doc["token"], "origin": URL})
    assert c.post("/api/demo", headers={"origin": "https://example.com"}, json=d).status_code == 403
    assert c.post("/api/other", json=d).status_code == 404
    assert c.post("/api/demo", json=d).json()["result"]["role"] == 7
    assert c.post("/api/demo", json=d).status_code == 422
    assert not c.get("/api/personal").json()["state"]["members"]
    assert c.post("/api/demo", content="x" * 70000).status_code == 413
