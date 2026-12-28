"""Two independently created workspaces. No deployed or simulated model required."""

import os
import tempfile
from argparse import Namespace
from dataclasses import replace
from pathlib import Path

from e2e_model import ROOT, workbench
from playwright.sync_api import expect, sync_playwright

from nivri import delivery_sources
from nivri.store import database
from scripts.selection_local import calculate, initialize


def create(folder, cost):
    folder.mkdir()
    path = folder / "personal.sqlite3"
    ref = initialize(path)
    report = calculate(
        path,
        ref,
        "请选出费用不超过500元且时延最短的方案。",
        f"方案,来源,费用(元),时延(毫秒)\n白杨,合同,{cost},41\n榆树,记录,470,45",
    )
    return path, ref, report


def run(home):
    _, _, mine = create(home / "current", 520)
    original, ref, prior = create(home / "old", 480)
    assert mine["id"] == prior["id"]
    chosen = delivery_sources.reference(original, ref["key"], prior["id"], "布展预算复核")
    missing = replace(chosen, original="0" * 64, title="离线资料", database=str(home / "absent.db"))
    index = home / "selected.json"
    delivery_sources.save(index, [chosen, missing])
    opts = Namespace(dist=ROOT / "ui/dist", deliveries=index)
    with workbench(opts, 18682, "unused", home=str(home / "current")) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(reduced_motion="reduce", viewport=dict(width=1440, height=880))
        page.set_default_timeout(18000)
        errors = []
        ops = []
        pending = []
        hold = True

        def inspect(route):
            request = route.request
            body = request.post_data_json if request.method == "POST" else {}
            ops.append(body.get("op"))
            if hold and body.get("op") == "delivery_open" and body["slot"] == 1:
                pending.append(route)
            else:
                route.continue_()

        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/api/personal", inspect)
        page.goto(url + "?space=personal")
        page.get_by_role("button", name="交付记录", exact=True).click()
        panel = page.get_by_role("region", name="本机交付记录")
        rows = panel.locator("li")
        expect(rows).to_have_count(3)
        old = rows.filter(has_text="布展预算复核")
        current = rows.filter(has_text="当前工作区")
        absent = rows.filter(has_text="离线资料")
        expect(absent).to_contain_text("核验失败")
        expect(absent.get_by_role("button")).to_have_count(0)

        def snap(name):
            for w in (1440, 390, 320):
                page.set_viewport_size(dict(width=w, height=880))
                panel.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
                assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                if out := os.getenv("NIVRI_SCREENSHOTS"):
                    page.screenshot(path=str(Path(out) / f"library-{name}-{w}.png"))

        snap("sources")
        with page.expect_request(
            lambda r: r.method == "POST" and r.post_data_json.get("op") == "delivery_open"
        ):
            old.get_by_role("button", name="查看成果").click()
        current.get_by_role("button", name="查看成果").click()
        expect(current.locator("pre")).to_contain_text("建议选择 榆树")
        assert len(pending) == 1
        hold = False
        with page.expect_response(
            lambda r: (
                r.request.method == "POST" and r.request.post_data_json.get("op") == "delivery_open"
            )
        ):
            pending.pop().continue_()
        expect(current.locator("pre")).to_contain_text("建议选择 榆树")
        expect(old.locator("pre")).to_have_count(0)
        panel.get_by_role("button", name="待核对").click()
        expect(rows).to_have_count(1)
        panel.get_by_role("button", name="可下载").click()
        expect(rows).to_have_count(2)
        panel.get_by_label("查找交付").fill("布展")
        expect(rows).to_have_count(1)
        old.get_by_role("button", name="查看成果").click()
        expect(old.locator("pre")).to_contain_text("建议选择 白杨")
        snap("opened")
        with page.expect_download() as download:
            old.get_by_role("button", name="下载 MD").click()
        assert download.value.path().read_bytes() == prior["artifact"]["text"].encode("utf8")
        assert download.value.suggested_filename == f"nivri-1-{prior['id']}.md"
        with database(original) as s:
            s.put("mission_end", str(prior["id"]), status="blocked", reason="test")
        old.get_by_role("button", name="下载 MD").click()
        expect(panel.get_by_role("alert")).to_contain_text("原件已变化")
        expect(panel.locator("pre")).to_have_count(0)
        panel.get_by_role("button", name="全部").click()
        panel.get_by_label("查找交付").fill("")
        panel.get_by_role("button", name="重新核对").click()
        expect(rows).to_have_count(3)
        expect(old.get_by_role("button")).to_have_count(0)
        expect(current.get_by_role("button", name="查看成果")).to_be_enabled()
        assert not errors and not {"mission_start", "mission_resume", "mission_correct"}.intersection(
            ops
        )
        browser.close()
    print(
        "Read-only deliveries: same number, delayed read, replaced source, search and download at 1440/390/320 OK"
    )


def book_table():
    example = (ROOT / "docs" / "library-transfer.md").read_text(encoding="utf8")
    return example.split("```csv\n", 1)[1].split("\n```", 1)[0]


def original_tool(home):
    """Produce an original group tool through the ordinary zero-call product route."""
    from nivri.engine import Runtime
    from nivri.missions import Missions

    path = home / "archive" / "personal.sqlite3"
    p = initialize(path)
    board = Missions(Runtime(None))
    try:
        request = dict(
            **p,
            limit=12,
            source_ref=None,
            stamp=board.command(path, dict(op="mission_status", **p))["stamp"],
            goal="请根据样例，生成按站点计算总数的工具。\n"
            "站点,趟次,总数\n一,17,21\n一,4,\n二,19,27\n二,8,\n"
            "三,25,53\n三,27,\n三,1,\n四,9,21\n四,12,\n五,8,11\n五,3,\n六,86,",
        )
        plan = board.command(path, dict(op="mission_route", **request))
        assert plan["ready"] and plan["limit"] == 0
        made = board.command(
            path, dict(op="mission_start", **request, delivery="auto", proof=plan["proof"])
        )
        return delivery_sources.reference(path, p["key"], made["run"], "已核对的分组工具")
    finally:
        board.close()


def transfer(home, source):
    import io
    import zipfile
    from hashlib import sha256

    from nivri.service import execute
    from nivri.team import setup

    original = Path(source.database)
    pin = sha256(original.read_bytes()).hexdigest()
    root = home / "projects"
    target = root / "personal.sqlite3"
    assert not target.exists()
    with database(target) as s:
        setup(s, ["记录"])
        for key, title in (("books", "图书入库"), ("other", "复核备用"), ("practice", "本人练习")):
            mode = {"mode": "core"} if key == "practice" else {}
            execute(
                s,
                dict(
                    op="project", key=key, role=1, title=title, version="v1", goal="核对新批次", **mode
                ),
            )
    index = home / "source.json"
    delivery_sources.save(index, [source])
    opts = Namespace(dist=ROOT / "ui/dist", deliveries=index)
    with workbench(opts, 18682, "unused", home=str(root)) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(reduced_motion="reduce", viewport=dict(width=1440, height=930))
        page.set_default_timeout(20000)
        errors, ops = [], []
        page.on("pageerror", lambda exc: errors.append(str(exc)))

        def record(req):
            if req.method == "POST" and req.url.endswith("/api/personal"):
                ops.append(req.post_data_json["op"])

        page.on("request", record)

        def open_list():
            page.goto(url + "?space=personal")
            if page.viewport_size["width"] < 881:
                page.get_by_role("button", name="展开侧栏").click()
            page.get_by_role("button", name="交付记录", exact=True).click()
            return page.get_by_role("region", name="本机交付记录")

        panel = open_list()
        row = panel.locator("li").filter(has_text=source.title)
        row.get_by_role("button", name="查看成果").click()
        form = row.get_by_role("region", name="用新数据复验")
        form.get_by_role("button", name="用新数据复验").click()
        selector = form.get_by_label("接收项目")
        expect(selector.locator("option")).to_have_count(3)
        expect(selector).not_to_contain_text("本人练习")
        selector.select_option("books")
        table = form.get_by_label("新项目 CSV")
        preview = form.get_by_role("button", name="预览复验")
        confirm = form.get_by_role("button", name="仅这一次，复验并交付")
        raw = book_table()
        table.fill(raw)
        preview.click()
        expect(confirm).to_be_visible()
        table.fill(raw.replace("丁,11,32", "丁,11,9"))
        expect(confirm).to_have_count(0)
        preview.click()
        expect(confirm).to_be_visible()
        selector.select_option("other")
        expect(confirm).to_have_count(0)
        selector.select_option("books")
        table.fill(raw)
        preview.click()
        expect(confirm).to_be_visible()
        expect(form).to_contain_text("留出 2 组")
        assert "mission_library_run" not in ops

        def snap(stage):
            for w in (1440, 390, 320):
                page.set_viewport_size(dict(width=w, height=960))
                form.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                assert form.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                if out := os.getenv("NIVRI_SCREENSHOTS"):
                    page.screenshot(path=str(Path(out) / f"library-check-{stage}-{w}.png"))

        snap("preview")
        confirm.click()
        expect(form).to_contain_text("已交付")
        expect(form).to_contain_text("己 102、庚 41")
        expect(confirm).to_have_count(0)
        snap("done")
        with page.expect_download() as downloaded:
            form.get_by_role("button", name="下载新交付").click()
        output = downloaded.value.path().read_bytes()
        with zipfile.ZipFile(io.BytesIO(output)) as z:
            assert z.read("results.csv").decode().endswith("己,102\n庚,41\n")
        panel = open_list()
        expect(panel.locator("li")).to_have_count(2)
        local = panel.locator("li").filter(has_text="当前工作区")
        local.get_by_role("button", name="查看成果").click()
        expect(local.locator("pre")).to_contain_text("合计册数")
        expect(local.get_by_role("button", name="用新数据复验")).to_have_count(0)
        with page.expect_download() as again:
            local.get_by_role("button", name="下载 ZIP").click()
        assert again.value.path().read_bytes() == output
        assert ops.count("mission_library_run") == 1 and not errors
        assert not {
            "mission_start",
            "mission_resume",
            "mission_catalog",
            "mission_preview",
            "subscription_status",
        }.intersection(ops)
        browser.close()
    assert sha256(original.read_bytes()).hexdigest() == pin
    print(
        "Independent cross-workspace check, changed table/project, single confirmation, verified ZIP and reload at 1440/390/320 OK"
    )
    return output


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
        transfer(Path(folder), original_tool(Path(folder)))
