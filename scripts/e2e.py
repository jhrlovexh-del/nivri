"""Optional UI smoke test. Use an installed Chrome and playwright, with throwaway data."""

import os
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
out = os.getenv("NIVRI_SCREENSHOTS")
with socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
url = f"http://127.0.0.1:{port}/"
with tempfile.TemporaryDirectory() as tmp:
    exe = root / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
    app = subprocess.Popen(
        [str(exe), "-I", "nivri.py", "start", "--port", str(port)],
        cwd=root,
        env={**os.environ, "NIVRI_HOME": tmp},
    )
    try:
        for i in range(100):
            try:
                with urllib.request.urlopen(url, timeout=1) as r:
                    assert r.status == 200
                break
            except OSError:
                time.sleep(0.2)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            p = browser.new_page(viewport={"width": 1440, "height": 950}, reduced_motion="reduce")
            errors = []
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.set_default_timeout(3500)
            p.goto(url)
            p.wait_for_selector(".thread")

            def btn(s):
                p.get_by_role("button", name=s, exact=True).first.click()

            def save():
                btn("保存记录")
                p.locator(".modal").wait_for(state="hidden")

            def snap(tag):
                if out:
                    p.screenshot(path=str(Path(out) / (tag + ".png")), full_page=True)

            def check_brand(dark):
                p.wait_for_function(
                    """dark => {
                    const a = document.querySelector('.brand .symbol');
                    const b = document.querySelector('.brand .letters');
                    if(!a || !b || !a.naturalWidth || !b.naturalWidth) return false;
                    return a.src.endsWith(dark?'/compact.svg#night':'/compact.svg') && b.alt==='Nivri'
                }""",
                    arg=dark,
                )
                assert p.locator('link[rel="icon"]').get_attribute("href") == "/seed.svg"
                for file in ("nivri.svg", "seed.svg", "app-icon.svg", "nivri-touch.png"):
                    assert p.request.get(url + file).ok

            check_brand(False)
            assert not p.locator(".inspector").count()
            assert p.locator(".projectHead h1").inner_text() == "无线感知 · 跨场景验证"
            snap("workspace")
            p.locator("[title=收起侧栏]").click()
            p.locator("aside").wait_for(state="hidden")
            snap("focus")
            btn("展开侧栏")
            p.locator("aside").wait_for()
            p.locator("[title=切换明暗主题]").click()
            check_brand(True)
            snap("ink")
            p.locator("[title=切换明暗主题]").click()
            p.set_viewport_size(dict(width=390, height=844))
            p.locator(".inspector").wait_for(state="hidden")
            for w in [320, 768, 1024, 390]:
                p.set_viewport_size(dict(width=w, height=844))
                assert p.evaluate("""() => ['.thread','.paper','.composer','.controls'].every(
                  k=> { const el=document.querySelector(k); return el.scrollWidth<=el.clientWidth+1 }
                )""")
                assert p.locator(".record").bounding_box()["x"] < w - 30
            snap("mobile")
            btn("切换详情")
            p.locator(".inspector").wait_for()
            p.locator("[title=收起]").click()
            assert p.evaluate("document.documentElement.scrollWidth") == 390
            btn("展开侧栏")
            p.locator(".member").first.click()
            btn("关闭")
            p.set_viewport_size(dict(width=1440, height=950))
            p.locator(".inspector").wait_for(state="hidden")
            btn("切换详情")
            p.locator(".inspector").wait_for()
            p.locator(".ticket").first.click()
            p.locator(".evi.chosen").wait_for()
            snap("trace")
            p.locator(".evi.chosen").get_by_role("button", name="回到原文", exact=True).click()
            p.locator(".switch button").first.click()
            btn("查看验收依据")
            p.locator(".modal").get_by_role("button", name="独立复核", exact=True).click()
            btn("关闭")
            p.locator("textarea").fill("first draft")

            # Simulate reusing this origin for a different installation.
            def different_home(route):
                original = route.fetch()
                other = original.json()
                other["state"]["instance"] = "other"
                route.fulfill(response=original, json=other)

            p.route("**/api/demo", different_home)
            p.reload()
            assert p.locator("textarea").input_value() == ""
            p.locator("textarea").fill("isolated")
            p.unroute("**/api/demo", different_home)
            p.reload()
            assert p.locator("textarea").input_value() == "first draft"
            p.locator(".tab").nth(1).locator("button").first.click()
            assert not p.locator("textarea").input_value()
            p.locator(".tab").first.locator("button").first.click()
            assert p.locator("textarea").input_value() == "first draft"
            p.keyboard.press("Control+Enter")
            p.get_by_text("first draft").first.wait_for()
            btn("关闭 无线感知 · 跨场景验证")
            p.locator("[title=恢复最近关闭的标签]").click()
            p.get_by_text("first draft").first.wait_for()
            for x in ["圆桌讨论", "记忆", "技能", "个人成长", "实验室", "收件箱", "能力考试"]:
                p.locator(".rail").get_by_text(x, exact=x != "收件箱").first.click()
                p.locator("article h1").wait_for()
            p.locator(".rail").get_by_text("个人成长", exact=True).click()
            btn("核对成果用途")
            for i, value in enumerate(["used", "possible", "used", "unsuitable"]):
                p.locator(".modal select").nth(i + 1).select_option(value)
            for i, value in enumerate(
                ["作业甲", "缺少对照", "运行日志", "条件不符", "选读", "下学期再核对"]
            ):
                p.locator(".modal input,.modal textarea").nth(i).fill(value)
            save()
            p.get_by_text("科研 · 可能复用 · 缺少对照").first.wait_for()
            for width in (1440, 390, 320):
                p.set_viewport_size(dict(width=width, height=930))
                assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
                snap("growth-" + str(width))
            p.set_viewport_size(dict(width=1440, height=950))
            p.locator(".rail").get_by_text("圆桌讨论", exact=True).click()
            p.locator("article h1").wait_for()
            for person in ("3", "4"):
                btn("提交独立意见")
                p.locator(".modal select").select_option(person)
                for i, value in enumerate(
                    [
                        "演示样本 A 与 B",
                        "同源材料 A\nhttps://example.invalid/sample",
                        "缺少样本",
                        "未核成本",
                    ]
                ):
                    p.locator(".modal input,.modal textarea").nth(i).fill(value)
                save()
                assert p.locator(".pressure").count() == 0
            btn("揭示意见")
            p.locator(".modal").get_by_role("button", name="揭示意见").click()
            p.locator(".pressure").filter(has_text="同源").wait_for()
            p.locator(".pressure").filter(has_text="整句也见于问题第 1 行").wait_for()
            p.locator(".pressure").filter(has_text="材料第 1 行也有这句话").wait_for()
            p.locator(".pressure").filter(
                has_text="成员 2 第 2 行、成员 3 第 2 行、成员 4 第 2 行列出相同网址"
            ).wait_for()
            assert "example.invalid" not in p.locator(".pressure").inner_text()
            for width in (1440, 390, 320):
                p.set_viewport_size(dict(width=width, height=900))
                assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
                snap("council-" + str(width))
            p.set_viewport_size(dict(width=1440, height=950))
            p.locator(".rail").get_by_text("能力考试", exact=True).click()
            btn("生成考题")
            p.locator(".modal select").select_option("4")
            p.locator(".modal input").fill("A1")
            btn("保存记录")
            p.get_by_role("dialog", name="独立考题").wait_for()
            btn("关闭")
            btn("登记答案")
            btn("关闭")
            btn("封存新题")
            p.locator(".modal select").select_option("4")
            p.locator(".modal input").fill("B2")
            save()
            btn("开题")
            btn("确认开题")
            p.get_by_role("dialog", name="独立考题").wait_for()
            btn("关闭")
            btn("登记执行失败")
            for i, value in enumerate(["synthetic failure", "12", "0"]):
                p.locator(".modal input").nth(i).fill(value)
            save()
            p.locator(".examCounts summary").click()
            p.locator(".examCounts").get_by_text(
                "普通题和封存题共用本库出题历史", exact=False
            ).wait_for()
            p.locator(".examCounts p").filter(has_text="B2").filter(has_text="执行失败 1").wait_for()
            for width in (1440, 390, 320):
                p.set_viewport_size(dict(width=width, height=900))
                assert p.evaluate("document.documentElement.scrollWidth<=innerWidth")
                snap("custody-" + str(width))
            p.set_viewport_size(dict(width=1440, height=950))
            p.locator(".switcher").click()
            p.locator(".blank").wait_for()
            snap("empty")
            btn("添加第一个智能体")
            p.locator(".profileForm details > summary").click()
            p.get_by_label("起始模板").select_option("6")
            p.locator(".modal input").fill("New")
            btn("预览档案")
            p.locator(".profileSummary").get_by_text("本机副本 · 未绑定").wait_for()
            btn("确认创建")
            p.locator(".modal").wait_for(state="hidden")
            p.locator(".rail").get_by_text("新建项目").click()
            for i, v in enumerate(["New project", "p1", "v1", "test"]):
                p.locator(".modal input,.modal textarea").nth(i).fill(v)
            p.locator(".modal select").first.select_option("1")
            save()
            p.reload()
            p.wait_for_selector(".thread")
            assert (
                p.locator(".member").count() == 1 and "New project" in p.locator(".desk").inner_text()
            )
            p.locator(".switcher").click()
            p.locator(".member").nth(5).wait_for()
            assert "New project" not in p.locator(".desk").inner_text()
            p.goto(url + "?space=personal")
            p.wait_for_selector(".thread")
            assert p.locator(".member").count() == 1
            p.locator(".switcher").click()
            p.locator(".member").nth(5).wait_for()
            assert "?space=" not in p.url
            p.locator(".rail").get_by_text("收件箱", exact=False).first.click()
            p.locator(".todo").filter(has_text="待独立复核").click()
            assert not p.get_by_role("button", name="进入交付").count()
            p.locator(".modal").get_by_role("button", name="独立复核", exact=True).click()
            p.locator(".modal select").first.select_option("2")
            p.locator(".modal input").nth(0).fill("已核对两组分母")
            p.locator(".modal input").nth(1).fill("漏采与场景同时变化，不能确定因果")
            p.locator(".modal textarea").fill("合成样本复核记录")
            p.locator(".modal select").last.select_option("pass")
            save()
            p.locator(".todo").filter(has_text="复核通过").click()
            btn("进入交付")
            p.locator(".modal textarea").fill("合成项目本轮交付")
            save()
            assert p.locator(".todo").count() == 2
            p.locator(".mailViews button").last.click()
            assert p.locator(".todo").count() == 2
            snap("archive")
            p.locator(".todo").filter(has_text="已登记复核").click()
            p.locator(".modal").get_by_text("合成样本复核记录").wait_for()
            btn("关闭")
            p.set_viewport_size(dict(width=390, height=844))
            assert p.evaluate("document.documentElement.scrollWidth") == 390
            snap("archive-mobile")
            p.reload()
            btn("展开侧栏")
            p.locator(".rail").get_by_text("收件箱", exact=False).first.click()
            p.locator(".mailViews button").last.click()
            assert p.locator(".todo").count() == 2
            assert not errors, errors
            print(
                "OK: browser, themes, mobile, navigation, draft isolation, tabs, assessment, persistence, review archive"
            )
            browser.close()
    finally:
        app.terminate()
        app.wait()


# Exercise scripts/open.py too. Redirect only the interactive browser handoff.
with tempfile.TemporaryDirectory() as tmp:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    redirect = """
import os, runpy, webbrowser
from pathlib import Path
link = Path(os.environ["NIVRI_HOME"]) / "launch.txt"
def capture(url):
    with link.open("a", encoding="utf8") as file:
        print(url, file=file)
webbrowser.open = capture
runpy.run_path("scripts/open.py", run_name="__main__")
"""
    marker = Path(tmp) / "launch.txt"
    cmd = [str(exe), "-I", "-B", "-c", redirect, "--port", str(port)]
    env = {k: v for k, v in os.environ.items() if not k.startswith("NIVRI_")}
    env["NIVRI_HOME"] = tmp
    app = subprocess.Popen([*cmd, "--personal"], cwd=root, env=env)
    try:
        for _ in range(150):
            if marker.is_file() and marker.stat().st_size:
                break
            assert app.poll() is None, "launcher exited before opening the personal workspace"
            time.sleep(0.1)
        url = f"http://127.0.0.1:{port}/"
        assert marker.read_text("utf8").splitlines() == [url + "?space=personal"]
        subprocess.run(cmd, cwd=root, env=env, check=True, timeout=12)
        assert marker.read_text("utf8").splitlines() == [url + "?space=personal", url]
        assert app.poll() is None
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            for width, link in zip((390, 1440), marker.read_text("utf8").splitlines(), strict=True):
                page = browser.new_page(viewport=dict(width=width, height=840))
                page.goto(link)
                if width == 390:
                    page.get_by_text("从哪件事开始？").wait_for(timeout=6000)
                else:
                    page.locator(".thread").wait_for(timeout=6000)
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.close()
            browser.close()
        print("OK: cold launch, personal space, reopen existing workspace")
    finally:
        if app.poll() is None:
            app.terminate()
        app.wait(timeout=10)
