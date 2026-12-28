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
        if not (home / "local-test").exists():
            manual = connections.AppModel("claude", "claude-manual", "manual")
            bind(s, dict(op="model_import", model_key=manual.key), directory={manual.key: manual})

    def disabled(*args, **kwargs):
        raise AssertionError("No external client in the browser fixture")

    connections.native_apps.executable = disabled
    connections.available = lambda: {}
    if not (home / "local-test").exists():
        connections.available = lambda: {"claude": dict(label="Claude Code", installed=True)}

        def manual_directory(cmd):
            assert cmd == dict(op="model_discover", provider="claude")
            (home / "directory-read").write_text("checked", encoding="ascii")
            return {manual.key: manual}

        connections.discover = manual_directory
    connections.check_subscription = lambda models: dict(used=[24], models=[m.model for m in models])

    def check_account(cmd):
        if cmd["provider"] == "codex":
            assert cmd["model_key"] in {m.key for m in models}
        if cmd["provider"] == "claude":
            assert cmd["model_key"] == manual.key
            record = home / "plan-check"
            if record.exists() and not (home / "directory-read").exists():
                raise ValueError("已切换账号，方案未核实")
            record.write_text("checked", encoding="ascii")
            return dict(
                login="Claude Pro",
                count=None,
                mode="manual",
                quota="余量与超额设置未核实",
                note="手动选择模型，未读取模型目录。",
            )
        return dict(
            count=2, note="测试用量窗口", mode="scoped", login="ChatGPT 测试账号", quota="测试窗口"
        )

    subscriptions.inspect = check_account

    def infer(body, control):
        control.before_send()
        msg = body["messages"][0]["content"]
        step = msg[1:].split("】")[0] if msg.startswith("【") else "单次"
        if (home / "public-test").exists():
            import re

            assert all(
                w not in encode(body)
                for w in ("设备", "时延", "耗时", "7041", "917124", "留甲", "待处理")
            )
            with (home / "steps").open("a", encoding="utf-8") as out:
                out.write(step + "\n")
            if step == "独立设计测试":
                options = body["response_format"]["schema"]["properties"]["fault"]["enum"]
                value = dict(fault=options[int(control.config.model == "gpt-judge")], shape="奇数条")
            else:
                assert step == "对照程序复核" and control.config.model == "gpt-judge"
                msg = body["messages"][1]["content"]
                expected = re.search("参考值为 ([^。]+)", msg)[1]
                options = re.findall(r"([甲乙])　.+?　开发读数 (\S+)　自检读数 ([^\n]+)", msg)
                row = next(r for r in options if r[1] == expected)
                value = dict(choice=row[0], value=row[2], verdict="通过")
            return dict(text=encode(value), finish="stop", reported_model=control.config.model)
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
    kind = panel.get_by_label("订阅任务")
    kind.select_option("public")
    expect(panel.get_by_label("公开样例 CSV")).to_have_value("")
    expect(panel.get_by_label("最多调用")).to_have_value("4")
    expect(panel).to_contain_text("仅用于本次任务")
    expect(panel).not_to_contain_text("仅本次文稿")
    kind.select_option("text")
    expect(field).to_have_value("")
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


def public_flow(page, home, url, errors):
    import zipfile

    from playwright.sync_api import expect

    page.goto(url + "?space=personal")
    panel = page.get_by_role("region", name="自主协作", exact=True)
    kind = panel.get_by_label("订阅任务")
    field = panel.get_by_label("协作目标")
    field.fill("一份只用于文稿的草稿")
    kind.select_option("public")
    expect(field).to_have_value("")
    field.fill("找出计算规律，做成以后能用的工具。")
    csv = panel.get_by_label("公开样例 CSV")
    table = "设备,时延,耗时\n甲,1,4\n甲,2,\n甲,9,\n乙,2,4\n乙,6,\n丙,5,8\n丙,11,\n丙,8,\n留甲,7041,7043\n留甲,7045,\n留乙,100,250\n留乙,400,\n待处理,917123,"
    csv.fill(table)
    check = panel.get_by_role("button", name="检查 ChatGPT 额度")
    confirm = panel.get_by_role("button", name="确认外发 · 最多 4 次")
    check.click()
    expect(confirm).to_be_visible()
    expect(panel.get_by_label("最多调用")).to_have_value("4")
    expect(panel.get_by_label("最多调用")).to_be_disabled()
    preview = panel.get_by_role("region", name="允许外发的数字")
    expect(preview).to_contain_text("G1")
    expect(preview).to_contain_text("2 组留出")
    for word in ("设备", "7043", "917123", "时延", "待处理"):
        expect(preview).not_to_contain_text(word)
    kind.select_option("text")
    expect(preview).to_have_count(0)
    expect(field).to_have_value("一份只用于文稿的草稿")
    expect(confirm).to_have_count(0)
    kind.select_option("public")
    expect(csv).to_have_value("")
    expect(field).to_have_value("找出计算规律，做成以后能用的工具。")
    csv.fill(table)
    check.click()
    expect(confirm).to_be_visible()
    csv.fill(table.replace("917123", "917124"))
    expect(confirm).to_have_count(0)
    check.click()
    expect(confirm).to_be_visible()
    assert not (home / "steps").exists()
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=930))
        preview.scroll_into_view_if_needed()
        for el in (preview, panel, confirm):
            assert el.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if out := os.getenv("NIVRI_SCREENSHOTS"):
            page.screenshot(path=str(Path(out) / f"public-{width}.png"))
    confirm.click()
    download = panel.get_by_role("button", name="下载工具包", exact=True)
    expect(download).to_be_visible(timeout=20000)
    page.reload()
    expect(panel).to_contain_text("ChatGPT 团队 · 已调用 3 / 4 次")
    with page.expect_download() as event:
        download.click()
    with zipfile.ZipFile(event.value.path()) as z:
        data = "\n".join(z.read(name).decode("utf-8-sig") for name in z.namelist())
        assert "917124" in data and "ChatGPT" in data and "时延" in data
    assert (home / "steps").read_text(encoding="utf-8").splitlines() == [
        "独立设计测试",
        "独立设计测试",
        "对照程序复核",
    ]
    assert not errors
    print("Public task, privacy, scope, invalidation, team receipts, reload and ZIP OK 1440/390/320")


def check(temporary=False, public=False):
    from playwright.sync_api import expect, sync_playwright

    from scripts.browser_server import endpoint

    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        home = Path(tmp)
        if public:
            (home / "public-test").touch()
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
            if public:
                public_flow(page, home, url, errors)
                browser.close()
                return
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
            dialog.get_by_label("本次模型").select_option(label="Claude Code · 当前会话（手动交接）")
            expect(dialog).not_to_contain_text("测试用量窗口")
            expect(dialog).not_to_contain_text("用订阅发送一次")
            expect(dialog.get_by_role("button", name="保存本人回填")).to_be_disabled()
            account = dialog.get_by_role("button", name="核对 Claude 登录方案")
            assert not (home / "plan-check").exists()
            account.click()
            expect(dialog).to_contain_text("Claude Pro")
            expect(dialog).to_contain_text("仅手动交接")
            expect(dialog).to_contain_text("余量与超额设置未核实")
            expect(dialog).not_to_contain_text("null 个模型")
            for w in (1440, 390, 320):
                page.set_viewport_size(dict(width=w, height=920))
                dialog.locator(".subscriptionFacts").scroll_into_view_if_needed()
                for el in (dialog, dialog.locator(".subscriptionFacts")):
                    assert el.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                if out := os.getenv("NIVRI_SCREENSHOTS"):
                    page.screenshot(path=str(Path(out) / f"account-{w}.png"))
            account.click()
            expect(dialog).to_contain_text("已切换账号，方案未核实")
            expect(dialog).not_to_contain_text("Claude Pro")
            expect(dialog).not_to_contain_text("测试用量窗口")
            page.set_viewport_size(dict(width=1440, height=930))
            dialog.get_by_label("本次模型").select_option(index=2)
            expect(dialog).to_contain_text("回填结果")
            dialog.get_by_label("本次模型").select_option(index=0)
            dialog.get_by_label("改为手动复制", exact=False).check()
            expect(dialog).to_contain_text("回填结果")
            dialog.get_by_label("改为手动复制", exact=False).uncheck()
            dialog.get_by_role("button", name="用订阅发送一次", exact=False).click()
            expect(page.get_by_text("测试单次答复", exact=True).first).to_be_visible(timeout=13000)
            page.get_by_role("button", name="添加成员", exact=True).click()
            sources = page.locator(".modal .sources")
            assert not (home / "directory-read").exists()
            sources.get_by_role("button", name="Claude Code", exact=False).click()
            select = sources.get_by_label("项目使用的模型")
            expect(select).to_contain_text("Claude Code · 当前会话（手动交接）")
            select.select_option(label="Claude Code · 当前会话（手动交接）")
            expect(sources).not_to_contain_text("Claude Pro")
            sources.get_by_role("button", name="核对 Claude 登录方案").click()
            expect(sources).to_contain_text("Claude Pro")
            for width in (1440, 390, 320):
                page.set_viewport_size(dict(width=width, height=920))
                sources.locator(".subscriptionFacts").scroll_into_view_if_needed()
                for element in (
                    sources,
                    sources.locator(".sourceGrid"),
                    sources.locator(".subscriptionFacts"),
                ):
                    assert element.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                if out := os.getenv("NIVRI_SCREENSHOTS"):
                    page.screenshot(path=str(Path(out) / f"directory-{width}.png"))
            select.select_option(value="")
            expect(sources).not_to_contain_text("Claude Pro")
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
        check(public=True)
