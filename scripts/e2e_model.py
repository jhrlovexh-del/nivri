"""Exercise explicit local chat with synthetic inputs. Pass --server/--weights for live CPU inference."""

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from contextlib import contextmanager, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@contextmanager
def backend(args):
    calls = []
    if args.server:
        from scripts.local_model import launch, stop

        port = free_port()
        proc = launch(args.server, args.weights, port, args.alias, 4)
        try:
            yield port, args.alias, calls
        finally:
            stop(proc)
        return

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            assert self.path == "/v1/chat/completions"
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            calls.append(body)
            time.sleep(2 if len(calls) > 1 else 0.05)
            raw = json.dumps(
                dict(
                    model="fixture",
                    choices=[
                        dict(
                            message=dict(
                                role="assistant",
                                content=getattr(args, "fixture_reply", "合成答复 71 次"),
                            ),
                            finish_reason=getattr(args, "fixture_finish", "stop"),
                        )
                    ],
                    usage=dict(prompt_tokens=10, completion_tokens=5),
                )
            ).encode()
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(raw)
            except OSError:
                pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as api:
        threading.Thread(target=api.serve_forever, daemon=True).start()
        try:
            yield api.server_address[1], "fixture", calls
        finally:
            api.shutdown()


@contextmanager
def workbench(args, port, model, *, home=None):
    web = free_port()
    url = f"http://127.0.0.1:{web}/"
    with tempfile.TemporaryDirectory() if home is None else nullcontext(home) as tmp:
        exe = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
        code = """import sys,uvicorn
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from nivri.web import app_for
port=int(sys.argv[1])
uvicorn.run(app_for(Path(sys.argv[2]),port,Path(sys.argv[3])),host='127.0.0.1',port=port,log_level='error')
"""
        app = subprocess.Popen(
            [str(exe), "-I", "-B", "-X", "utf8", "-c", code, str(web), tmp, str(args.dist.resolve())],
            cwd=ROOT,
            env={
                **os.environ,
                "NIVRI_HOME": tmp,
                "NIVRI_MODEL": model,
                "NIVRI_MODEL_PORT": str(port),
                "NIVRI_MAX_TOKENS": str(getattr(args, "tokens", 192)),
                "NIVRI_TIMEOUT": "60",
            },
        )
        try:
            for _ in range(100):
                try:
                    with urllib.request.urlopen(url, timeout=0.8):
                        break
                except OSError:
                    time.sleep(0.15)
            yield url
        finally:
            app.terminate()
            app.wait(8)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--server", type=Path)
    ap.add_argument("--weights", type=Path)
    ap.add_argument("--alias", default="nivri-local")
    ap.add_argument("--dist", type=Path, default=ROOT / "ui/dist")
    args = ap.parse_args()
    if bool(args.server) != bool(args.weights):
        ap.error("Both --server and --weights are needed for a real model")
    assert (args.dist / "index.html").is_file()
    out = os.getenv("NIVRI_SCREENSHOTS")
    with (
        backend(args) as (port, model, calls),
        workbench(args, port, model) as url,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport=dict(width=1440, height=950), reduced_motion="reduce")
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        def snap(name):
            if out:
                prefix = "real-" if args.server else "fixture-"
                page.screenshot(path=str(Path(out) / (prefix + name + ".png")))

        def button(name):
            return page.get_by_role("button", name=name, exact=True).first

        def ask():
            button("问成员").click()
            page.get_by_label("回答成员").select_option("4")
            page.locator("dialog input[type=checkbox]").first.check()
            button("发送给 Iris").wait_for()

        page.goto(url)
        composer = page.get_by_label("项目记录", exact=True)
        question = "只根据给出的参考材料，用一句话告诉我，新房间识别正确多少次？"
        composer.fill(question)
        ask()
        page.locator("dialog summary").click()
        page.locator("dialog .wire").get_by_text("专业提示", exact=True).wait_for()
        assert "71" in page.locator("dialog .wire").inner_text()
        page.locator("dialog summary").click()
        assert not calls
        snap("consent")
        button("返回编辑").click()
        assert composer.input_value() == question
        page.set_viewport_size(dict(width=390, height=844))
        ask()
        assert page.evaluate("document.documentElement.scrollWidth") == 390
        snap("mobile")
        button("发送给 Iris").click()
        page.locator(".entry.generated").wait_for()
        page.locator(".entry.generated:not([data-status=running])").wait_for(timeout=70000)
        answer = page.locator(".entry.generated").first
        assert answer.get_attribute("data-status") == "succeeded", answer.inner_text()
        reply = answer.locator(".entrybody > p").inner_text()
        assert "71" in reply, reply[:120]
        assert page.evaluate("document.documentElement.scrollWidth") == 390
        page.set_viewport_size(dict(width=1440, height=950))
        answer.scroll_into_view_if_needed()
        answer.locator("summary").click()
        answer.locator(".runCites button").first.click()
        page.locator(".evi.chosen").wait_for()
        answer.scroll_into_view_if_needed()
        page.wait_for_timeout(3250)
        snap("reply")
        assert model in answer.inner_text()
        button("填入建议草稿").click()
        assert composer.input_value() == reply
        assert page.get_by_label("类型", exact=True).input_value() == "proposal"
        page.reload()
        page.locator(".entry.generated:not([data-status=running])").wait_for()
        assert page.locator(".entry.generated").count() == 1
        result = page.request.get(url + "api/demo").json()["state"]
        assert not result["reviews"] and len(result["runs"]) == 1
        job = result["runs"][0]
        assert not page.request.get(url + "api/personal").json()["state"]["runs"]
        if not args.server:
            assert len(calls) == 1 and "漏采" not in json.dumps(calls[0], ensure_ascii=False)
            composer.fill("cancel fixture")
            ask()
            button("发送给 Iris").click()
            button("停止接收").click()
            page.locator(".entry.generated[data-status=cancelled]").wait_for()
            page.wait_for_timeout(2300)
            page.reload()
            page.locator(".entry.generated[data-status=cancelled]").wait_for()
            assert page.locator(".entry.generated[data-status=succeeded]").count() == 1
        assert not errors, errors
        print(
            "OK",
            model,
            job.get("elapsed_ms"),
            job.get("prompt_tokens"),
            job.get("completion_tokens"),
            reply[:80],
        )
        browser.close()


if __name__ == "__main__":
    main()
