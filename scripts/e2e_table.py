"""Offline browser acceptance for a local analytical project. Both endpoints are fixtures."""

import os
import tempfile
import zipfile
from argparse import Namespace
from pathlib import Path

from e2e_missions import ROOT, initialize, local, workbench
from playwright.sync_api import expect, sync_playwright


def main():
    log = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        local("author-local", log) as writer,
        local("review-local", log) as reviewer,
    ):
        initialize(Path(tmp) / "personal.sqlite3", [writer, reviewer])
        with (
            workbench(
                Namespace(dist=ROOT / "ui/dist", server=None), writer["port"], writer["model"], home=tmp
            ) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce")
            issues = []
            page.on("pageerror", lambda e: issues.append(str(e)))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)

            def snap(label):
                for w in (1440, 390, 320):
                    page.set_viewport_size(dict(width=w, height=900 if w == 1440 else 800))
                    panel.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    if out := os.getenv("NIVRI_SCREENSHOTS"):
                        page.screenshot(path=str(Path(out) / f"table-{label}-{w}.png"))

            kind = panel.get_by_label("交付类型")
            kind.select_option("bpsk")
            target = panel.get_by_label("协作目标")
            run = panel.get_by_role("button", name="运行本机实验")
            target.fill("先别跑 BPSK 误码率仿真，只帮我列出要准备的东西。")
            run.click()
            expect(panel).to_contain_text("没有启动")
            target.fill("给我做 BPSK 误码率仿真，信道用拉普拉斯噪声。")
            run.click()
            expect(panel).to_contain_text("条件无法确认")
            assert not log
            kind.select_option("table")
            target.fill("找出丢包数/发包数最高的站点，求时延的平均值和中位数")
            send = panel.get_by_role("button", name="分析本机数据")
            expect(send).to_be_disabled()
            table = panel.get_by_label("原始 CSV 表格")
            table.fill("站点,发包数,丢包数,时延\n北,0,5,20\n东,40,4,32\n南,30,3,17")
            send.click()
            expect(panel).to_contain_text("分母为零")
            assert not log
            table.fill("站点,发包数,丢包数,时延\n北,100,5,20\n东,40,4,32\n南,30,3,17")
            opt = panel.get_by_role("checkbox", name="允许本次借用")
            expect(opt).not_to_be_checked()
            opt.check()
            expect(panel).not_to_contain_text("分母为零")
            snap("goal")
            send.click()
            expect(panel.get_by_text("已交付数据分析", exact=True)).to_be_visible(timeout=30000)
            expect(panel).to_contain_text("东、南 并列")
            expect(panel.locator(".tableResults dd")).to_have_count(3)
            expect(panel).to_contain_text("取列 时延")
            assert len(log) == 6, log
            snap("done")
            with page.expect_download() as download:
                panel.get_by_role("button", name="下载复算包").click()
            with zipfile.ZipFile(download.value.path()) as z:
                assert set(z.namelist()) == {"report.md", "input.csv", "evidence.json", "reproduce.py"}
                assert "东、南 并列" in z.read("report.md").decode()
            stop = panel.get_by_role("button", name="停止分享方法")
            stop.click()
            expect(stop).to_have_count(0)
            page.reload()
            expect(panel).to_contain_text("东、南 并列", timeout=15000)
            expect(stop).to_have_count(0)
            assert len(log) == 6 and not issues
            browser.close()
    print(
        "Table: consent, intent, conditions, tied rank, review, download, revoke and reload at 1440/390/320 OK"
    )


if __name__ == "__main__":
    main()
