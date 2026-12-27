"""Use only the offline subscription fixture. Never start a mission or use an account."""

import os
import subprocess
import tempfile
from collections import Counter
from pathlib import Path
from time import monotonic

from browser_server import endpoint
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
GOAL = "请写一份图书漂流活动的开场白"


def change(page, number, model=None):
    page.locator(".member").nth(number - 1).click()
    page.get_by_role("button", name="选择执行方式", exact=True).click()
    dialog = page.get_by_role("dialog")
    if model:
        dialog.get_by_role("button", name="模型中心", exact=True).click()
        dialog.get_by_label("适用项目").select_option(index=1)
        choices = dialog.get_by_label("项目使用的模型")
        key = choices.locator("option", has_text=model).get_attribute("value")
        assert key
        choices.select_option(key)
    else:
        dialog.get_by_role("button", name="解除绑定").click()
    action = "绑定" if model else "解绑"
    dialog.get_by_role("button", name="预览" + action).click()
    dialog.get_by_role("button", name="确认" + action).click()
    expect(dialog).to_have_count(0)


def exercise(page, url, local):
    requests = Counter()
    pending = []
    delay = None
    errors = []
    page.on("pageerror", lambda e: errors.append(e))

    def watch(route):
        request = route.request
        if request.method == "POST":
            op = request.post_data_json["op"]
            requests[op] += 1
            if op in ("mission_start", "mission_resume"):
                route.abort()
                return
            if op == delay:
                pending.append((route, route.fetch()))
                return
        route.continue_()

    def held():
        # A request event can fire before the local fixture has replied to route.fetch().
        deadline = monotonic() + 10
        while not pending and monotonic() < deadline:
            page.wait_for_timeout(20)
        assert len(pending) == 1
        route, response = pending.pop()
        assert response.ok
        return lambda: route.fulfill(response=response)

    page.route("**/api/personal", watch)
    page.goto(url + "?space=personal")
    panel = page.get_by_role("region", name="自主协作", exact=True)
    draft = panel.get_by_label("协作目标")
    launch = panel.locator(".missionLaunch")
    draft.fill(GOAL)
    expect(launch).to_be_enabled()
    if local:
        expect(panel).to_contain_text("审校 · local-b")
        # A stale ready plan must disappear even before the new status arrives.
        delay = "mission_status"
        change(page, 3)
        expect(launch).to_have_count(0)
        release = held()
        delay = None
        release()
        expect(panel).to_contain_text("请绑定两位")
        change(page, 3, "local-b")
        expect(draft).to_have_value(GOAL)
        expect(launch).to_be_enabled()
        # A different already-registered model does not change the catalog.
        delay = "mission_route"
        change(page, 2, "local-b")
        release = held()
        expect(panel).to_contain_text("策划 · local-b")
        expect(launch).to_be_disabled()
        delay = None
        release()
        expect(launch).to_be_enabled()
        assert requests["mission_route"] == 3
        # Keep both the private local draft and the separate temporary draft editable.
        source = panel.get_by_label("本次来源")
        source.select_option("temporary")
        panel.get_by_role("button", name="读取 ChatGPT 模型目录").click()
        draft.fill("请写一份公开讲座提纲")
        launch.click()
        expect(launch).to_contain_text("确认外发")
        change(page, 2, "local-a")
        expect(launch).to_contain_text("检查 ChatGPT 额度")
        expect(draft).to_have_value("请写一份公开讲座提纲")
        expect(panel.get_by_label("复核模型").locator("option:checked")).to_have_text("gpt-judge")
        assert requests["mission_catalog"] == requests["mission_preview"] == 1
        source.select_option("local")
        expect(launch).to_be_enabled()
    else:
        expect(launch).to_contain_text("检查 ChatGPT 额度")
        launch.click()
        expect(launch).to_contain_text("确认外发")
        change(page, 2, "gpt-judge")
        expect(panel).to_contain_text("策划 · gpt-judge")
        expect(launch).to_contain_text("检查 ChatGPT 额度")
        # A delayed reply to a previous team's check cannot re-authorize it.
        delay = "mission_preview"
        launch.click()
        release = held()
        expect(launch).to_be_disabled()
        change(page, 2, "gpt-author")
        expect(panel).to_contain_text("策划 · gpt-author")
        delay = None
        release()
        expect(launch).to_be_enabled()
        expect(launch).to_contain_text("检查 ChatGPT 额度")
        assert requests["mission_preview"] == 2
    expect(draft).to_have_value(GOAL)
    before = requests.copy()
    page.get_by_title("刷新", exact=True).click()
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=850))
        expect(draft).to_have_value(GOAL)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert panel.evaluate("el=>el.scrollWidth<=el.clientWidth+1")
    page.wait_for_timeout(400)
    assert requests["mission_status"] == before["mission_status"]
    assert requests["mission_route"] == before["mission_route"]
    assert not requests["mission_start"] and not requests["mission_resume"]
    assert not errors and not pending


def main():
    python = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        for local in (True, False):
            with tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                if local:
                    (home / "local-test").touch()
                server = subprocess.Popen(
                    [str(python), "-I", "-B", "-X", "utf8", "scripts/e2e_subscriptions.py", tmp],
                    cwd=ROOT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                try:
                    with browser.new_page(
                        viewport=dict(width=1440, height=900), reduced_motion="reduce"
                    ) as page:
                        page.set_default_timeout(10000)
                        exercise(page, endpoint(server, home / "port"), local)
                        assert not (home / "steps").exists()
                finally:
                    server.terminate()
                    server.wait(10)
        browser.close()
    print("Seat changes refresh the team without dispatch at 1440 / 390 / 320")


if __name__ == "__main__":
    main()
