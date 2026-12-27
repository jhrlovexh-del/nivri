"""Browser contract for scoped subscription access. All providers are offline fixtures."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def fixture(home):
    from nivri import connections, subscriptions
    from nivri.store import database, encode
    from scripts.browser_server import main
    from scripts.team_lab import bind, initialize

    db = home / "personal.sqlite3"
    assert not db.exists()
    models = [connections.AppModel("codex", x, "c" * 64) for x in ("gpt-author", "gpt-judge")]
    if (home / "local-test").exists():
        from nivri.provider import LocalModel

        initialize(db, [LocalModel("local-a", 18373).info(), LocalModel("local-b", 18374).info()])

        def catalog(cmd):
            assert cmd == dict(op="model_discover", provider="codex")
            return {m.key: m for m in models}

        connections.discover = catalog
    else:
        initialize(db, [m.info() for m in models], directory={m.key: m for m in models})
    alt = connections.AppModel("antigravity", "gemini-test", "current")
    with database(db) as s:
        bind(s, dict(op="model_import", model_key=alt.key), directory={alt.key: alt})

    def disabled(*args, **kwargs):
        raise AssertionError("No external client in the browser fixture")

    connections.native_apps.executable = disabled
    connections.available = lambda: {}
    connections.check_subscription = lambda models: dict(used=[24], models=[m.model for m in models])
    subscriptions.inspect = lambda cmd: dict(count=2, note="测试用量窗口")

    def infer(body, control):
        control.before_send()
        msg = body["messages"][0]["content"]
        step = msg[1:].split("】")[0] if msg.startswith("【") else "单次"
        assert (control.config.model == "gpt-judge") == (step == "复核")
        with (home / "steps").open("a", encoding="utf8") as f:
            f.write(step + "\n")
        text = {
            "单次": "测试单次答复",
            "拆解": encode(
                dict(tasks=[dict(task="给出开场问候", after=0), dict(task="给出一个问题", after=1)])
            ),
            "执行": "这本书让你想起了什么？",
            "整合": "开场：欢迎大家参加活动。\n讨论：书中哪一段让你印象深刻？",
            "复核": encode(dict(line=2, reason="印象深刻的具体段落有助于读者发言", verdict="通过")),
        }[step]
        return dict(text=text, finish="stop", reported_model=control.config.model)

    connections.infer = infer
    main(home, ROOT / "ui/dist", home / "port")


def temporary_flow(page, home, url, errors):
    from playwright.sync_api import expect

    from nivri.store import database

    path = home / "personal.sqlite3"
    with database(path) as s:
        bindings = list(s.get("binding"))
        apps = list(s.get("app_target"))
    pending = []
    seen = []

    def hold_first(route):
        req = route.request
        if req.method == "POST":
            body = req.post_data_json
            seen.append(body)
            if body["op"] == "mission_catalog" and not pending:
                pending.append((route, route.fetch()))
                return
        route.continue_()

    page.route("**/api/personal", hold_first)
    page.goto(url + "?space=personal")
    panel = page.get_by_role("region", name="自主协作", exact=True)
    field = panel.get_by_label("协作目标")
    mode = panel.get_by_label("本次来源")
    expect(mode).to_have_value("local")
    field.fill("本机草稿甲，请写一份活动简报")
    mode.select_option("temporary")
    read = panel.get_by_role("button", name="读取 ChatGPT 模型目录")
    expect(read).to_be_enabled()
    expect(field).to_have_count(0)
    assert not any(r["op"] in ("mission_catalog", "mission_preview", "mission_start") for r in seen)
    read.click()
    for _ in range(150):
        if pending:
            break
        page.wait_for_timeout(30)
    assert pending
    mode.select_option("local")
    pending[0][0].fulfill(response=pending[0][1])
    expect(field).to_have_value("本机草稿甲，请写一份活动简报")
    expect(panel.get_by_label("复核模型")).to_have_count(0)
    mode.select_option("temporary")
    read.click()
    expect(field).to_have_value("")
    writer = panel.get_by_label("执行模型")
    review = panel.get_by_label("复核模型")
    expect(writer.locator("option:checked")).to_have_text("gpt-author")
    expect(review.locator("option:checked")).to_have_text("gpt-judge")
    field.fill("请为公开故事会写开场和讨论提纲")
    check = panel.get_by_role("button", name="检查 ChatGPT 额度")
    confirm = panel.get_by_role("button", name="确认外发 · 最多 8 次")
    check.click()
    expect(confirm).to_be_visible()
    review.select_option(label="gpt-author")
    expect(confirm).to_have_count(0)
    expect(writer.locator("option:checked")).to_have_text("gpt-judge")
    review.select_option(label="gpt-judge")
    check.click()
    expect(confirm).to_be_visible()
    panel.get_by_role("button", name="重新读取目录").click()
    expect(confirm).to_have_count(0)
    check.click()
    expect(confirm).to_be_visible()
    assert not (home / "steps").exists()
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=930))
        mode.evaluate("e=>e.scrollIntoView({block:'start'})")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        if out := os.getenv("NIVRI_SCREENSHOTS"):
            page.screenshot(path=str(Path(out) / f"pair-{width}.png"))
    confirm.click()
    expect(panel.get_by_text("已交付文稿", exact=True)).to_be_visible(timeout=15000)
    panel.get_by_role("button", name="写下新目标", exact=True).click()
    expect(mode).to_have_value("local")
    expect(field).to_have_value("")
    page.reload()
    expect(panel.get_by_text("已交付文稿", exact=True)).to_be_visible()
    assert [r["op"] for r in seen].count("mission_start") == 1
    assert [r["op"] for r in seen].count("mission_catalog") == 3
    assert all(
        "本机草稿甲" not in str(r)
        for r in seen
        if r["op"] in ("mission_catalog", "mission_preview", "mission_start")
    )
    assert (home / "steps").read_text(encoding="utf8").splitlines() == [
        "拆解",
        "执行",
        "执行",
        "整合",
        "复核",
    ]
    with database(path) as s:
        assert list(s.get("binding")) == bindings and list(s.get("app_target")) == apps
    assert not errors
    print(
        "One-goal GPT catalog, stale response, isolated drafts, swap, limits and reload OK 1440/390/320"
    )


def check(temporary=False):
    from playwright.sync_api import expect, sync_playwright

    from scripts.browser_server import endpoint

    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        home = Path(tmp)
        if temporary:
            (home / "local-test").touch()
        py = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
        proc = subprocess.Popen(
            [str(py), "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), str(home)],
            cwd=ROOT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            url = endpoint(proc, home / "port")
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport=dict(width=1440, height=930), reduced_motion="reduce")
            page.set_default_timeout(10000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            if temporary:
                temporary_flow(page, home, url, errors)
                browser.close()
                return
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)
            field = panel.get_by_label("协作目标")
            field.fill("给读书会写提纲。必须包含：开场、讨论")
            mode = panel.get_by_label("本次来源")
            expect(mode).to_have_value("codex")
            mode.select_option("local")
            expect(field).to_have_count(0)
            mode.select_option("codex")
            expect(field).to_have_value("给读书会写提纲。必须包含：开场、讨论")
            check = panel.get_by_role("button", name="检查 ChatGPT 额度")
            field.fill("只用本机模型，写一份演讲稿")
            check.click()
            expect(panel.get_by_role("alert")).to_contain_text("仅在本机处理")
            expect(panel.get_by_role("button", name="确认外发", exact=False)).to_have_count(0)
            assert not (home / "steps").exists()
            field.fill("给读书会写提纲。必须包含：开场、讨论")
            check.click()
            confirm = panel.get_by_role("button", name="确认外发", exact=False)
            expect(confirm).to_be_visible()
            mode.select_option("local")
            expect(field).to_have_count(0)
            mode.select_option("codex")
            expect(field).to_have_value("给读书会写提纲。必须包含：开场、讨论")
            expect(confirm).to_have_count(0)
            check.click()
            expect(confirm).to_be_visible()
            field.fill("给新生读书会写提纲。必须包含：开场、讨论")
            expect(confirm).to_have_count(0)
            check.click()
            expect(panel).to_contain_text("24%")
            assert not (home / "steps").exists()
            for w in (1440, 390, 320):
                page.set_viewport_size(dict(width=w, height=920))
                panel.scroll_into_view_if_needed()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                if out := os.getenv("NIVRI_SCREENSHOTS"):
                    page.screenshot(path=str(Path(out) / f"subscription-check-{w}.png"))
            confirm.click()
            expect(panel.get_by_text("已交付文稿", exact=True)).to_be_visible(timeout=15000)
            page.reload()
            expect(panel.get_by_text("已交付文稿", exact=True)).to_be_visible()
            assert (home / "steps").read_text(encoding="utf8").splitlines() == [
                "拆解",
                "执行",
                "执行",
                "整合",
                "复核",
            ]
            page.set_viewport_size(dict(width=1440, height=930))
            page.get_by_label("项目记录", exact=True).fill("公开的测试问题")
            page.get_by_role("button", name="问成员", exact=True).first.click()
            dialog = page.get_by_role("dialog", name="外部提问")
            dialog.get_by_role("button", name="查看订阅用量").click()
            expect(dialog).to_contain_text("测试用量窗口")
            dialog.get_by_label("本次模型").select_option(index=2)
            expect(dialog).to_contain_text("回填结果")
            dialog.get_by_label("本次模型").select_option(index=0)
            dialog.get_by_label("改为手动复制", exact=False).check()
            expect(dialog).to_contain_text("回填结果")
            dialog.get_by_label("改为手动复制", exact=False).uncheck()
            dialog.get_by_role("button", name="用订阅发送一次", exact=False).click()
            expect(page.get_by_text("测试单次答复", exact=True).first).to_be_visible(timeout=13000)
            assert len((home / "steps").read_text(encoding="utf8").splitlines()) == 6 and not errors
            browser.close()
            print(
                "Subscription preview, changed goal, one approval, no replay, manual and single-turn OK 1440/390/320"
            )
        finally:
            proc.terminate()
            proc.wait(10)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        fixture(Path(sys.argv[1]))
    else:
        check()
        check(temporary=True)
