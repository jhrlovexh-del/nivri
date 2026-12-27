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


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
