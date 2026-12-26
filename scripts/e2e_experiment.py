"""Browser regression. Scripted local inference, actual isolated Docker execution. No image pull."""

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
                    page.set_viewport_size(dict(width=w, height=900 if w > 400 else 800))
                    panel.scroll_into_view_if_needed()
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    if out := os.getenv("NIVRI_SCREENSHOTS"):
                        panel.screenshot(path=str(Path(out) / f"experiment-{label}-{w}.png"))

            panel.get_by_label("交付类型").select_option("bpsk")
            panel.get_by_label("协作目标").fill("完成 BPSK 误码率仿真，交付代码、数据、曲线和结论。")
            snap("goal")
            assert not log
            panel.get_by_role("button", name="运行本机实验").click()
            expect(panel.get_by_text("已交付实验", exact=True)).to_be_visible(timeout=60000)
            expect(panel).to_contain_text("返工 1 轮")
            assert len(log) == 5, log
            expect(panel.locator("svg.experimentCurve")).to_be_visible()
            expect(panel.locator("svg.experimentCurve circle")).to_have_count(8)
            snap("done")
            panel.get_by_text("查看分工依据、回件与复核").click()
            expect(panel).to_contain_text("复算失败")
            snap("evidence")
            with page.expect_download() as download:
                panel.get_by_role("button", name="下载实验包").click()
            with zipfile.ZipFile(download.value.path()) as archive:
                assert len(archive.read("raw.csv").splitlines()) == 2049
                assert b"x >= 0" in archive.read("simulate.py")
                assert len(archive.namelist()) == 5
            page.reload()
            expect(panel.get_by_text("已交付实验", exact=True)).to_be_visible(timeout=15000)
            assert not issues and len(log) == 5
            expect(panel.get_by_role("button", name="停用实验反例")).to_be_visible()
            panel.get_by_role("button", name="写下新目标").click()
            panel.get_by_label("交付类型").select_option("bpsk")
            panel.get_by_label("协作目标").fill("完成 BPSK 仿真，-4,0,4 dB，每点 256 比特，种子 877。")
            panel.get_by_role("button", name="运行本机实验").click()
            comparison = panel.get_by_role("region", name="同一批数据的判决对照")
            expect(comparison).to_contain_text("程序纠正了复发", timeout=60000)
            expect(comparison).to_contain_text("纠正 768 位")
            assert len(log) == 9
            snap("comparison")
            panel.get_by_label("过往目标").select_option(index=1)
            panel.get_by_role("button", name="停用实验反例").click()
            expect(panel.get_by_role("button", name="停用实验反例")).to_have_count(0)
            page.reload()
            expect(comparison).to_contain_text("程序纠正了复发")
            assert not issues and len(log) == 9
            browser.close()
    print(
        "Experiment: real sandbox, scripted team, revision, proof, download, reload at 1440/390/320 OK"
    )


if __name__ == "__main__":
    main()
