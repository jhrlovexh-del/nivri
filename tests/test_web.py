import asyncio

import httpx

from nivri.web import app_for

URL = "http://127.0.0.1:7316"


def test_web(tmp_path):
    asyncio.run(check_web(tmp_path))


async def check_web(tmp_path):
    transport = httpx.ASGITransport(app=app_for(tmp_path))
    async with httpx.AsyncClient(transport=transport, base_url=URL) as c:
        assert (await c.get("/api/demo", headers={"Host": "bad.invalid"})).status_code == 403
        assert (await c.get("/api/health")).json()["app"] == "nivri"
        doc = (await c.get("/api/demo")).json()
        assert (
            len(doc["state"]["members"]) == 6
            and not (await c.get("/api/personal")).json()["state"]["members"]
        )
        d = dict(op="member", name="B", lens=6)
        assert (await c.post("/api/demo", json=d)).status_code == 403
        c.headers.update({"x-nivri": doc["token"], "origin": URL})
        assert (
            await c.post("/api/demo", headers={"origin": "https://example.com"}, json=d)
        ).status_code == 403
        assert (await c.post("/api/other", json=d)).status_code == 404
        assert (await c.post("/api/demo", json=d)).json()["result"]["role"] == 7
        assert (await c.post("/api/demo", json=d)).status_code == 422
        assert not (await c.get("/api/personal")).json()["state"]["members"]
        assert (await c.post("/api/demo", content="x" * 70000)).status_code == 413


def test_model_confirmation_is_scoped_to_local_session(tmp_path):
    from nivri.engine import Runtime
    from nivri.provider import LocalModel

    async def exercise():
        calls = []
        engine = Runtime(LocalModel("unit", 8189), infer=lambda *args: calls.append(1))
        api = httpx.ASGITransport(app=app_for(tmp_path, runtime=engine))
        async with httpx.AsyncClient(transport=api, base_url=URL) as client:
            doc = (await client.get("/api/demo")).json()
            project = doc["state"]["projects"][0]
            preview = dict(
                op="model_preview", key=project["key"], expected=project["id"], role=1, message="test"
            )
            assert (await client.post("/api/demo", json=preview)).status_code == 403
            client.headers.update({"x-nivri": doc["token"], "origin": URL})
            permitted = (await client.post("/api/demo", json=preview)).json()["result"]
            run = dict(preview, op="model_run", permit=permitted["permit"])
            assert (
                await client.post("/api/demo", json=run, headers={"origin": "https://example.org"})
            ).status_code == 403
            assert (await client.post("/api/personal", json=run)).status_code == 422
            assert (await client.post("/api/demo", json=dict(run, role=2))).status_code == 422
            assert not calls

    asyncio.run(exercise())
