"""Offline practice and decision workflow, with no live model requests."""

import tempfile
from argparse import Namespace
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import sync_playwright

from nivri.service import execute
from nivri.store import database
from nivri.team import setup


def main():
    args = Namespace(server=None, dist=ROOT / "ui/dist")
    with (
        tempfile.TemporaryDirectory() as tmp,
        backend(args) as (port, model, calls),
        workbench(args, port, model, home=tmp) as url,
        sync_playwright() as pw,
    ):
        with database(Path(tmp) / "personal.sqlite3") as s:
            setup(s, ["Ada", "Bo"], "sample")
            execute(
                s, dict(op="project", role=1, key="demo", title="Practice", goal="Check", version="v1")
            )
            execute(
                s,
                dict(
                    op="practice",
                    role=1,
                    key="proof",
                    level=3,
                    help="AI",
                    exercise="Sample",
                    actor="human",
                    proof="draft",
                    method="read",
                    bottleneck="types",
                    project="demo",
                ),
            )
            execute(
                s,
                dict(
                    op="council",
                    role=1,
                    key="sample",
                    panel=[1, 2],
                    question="Check?",
                    material="sample",
                ),
            )
            for role in [1, 2]:
                execute(
                    s,
                    dict(
                        op="opinion",
                        role=role,
                        key="sample",
                        position="verify",
                        evidence="receipt",
                        falsifier="missing",
                        unknowns="time",
                    ),
                )
            execute(s, dict(op="reveal", key="sample", chair=True))
            execute(
                s,
                dict(
                    op="decide",
                    key="sample",
                    chair=True,
                    decision="Verify",
                    dissent="time",
                    reopen="failure",
                ),
            )
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport=dict(width=1440, height=900), reduced_motion="reduce")
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))

        def check():
            for width in (1440, 390, 320, 1440):
                page.set_viewport_size(dict(width=width, height=850))
                page.wait_for_timeout(180)
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                for node in page.locator("dialog[open],form.profileForm").all():
                    assert node.evaluate("e=>e.scrollWidth<=e.clientWidth+1")

        page.goto(url + "?space=personal")
        page.get_by_label("项目记录", exact=True).fill("Explain")
        page.get_by_role("button", name="问成员", exact=True).click()
        page.get_by_label("本次练习引导").select_option(index=1)
        page.locator("dialog .wire summary").click()
        page.get_by_text("相邻小例子", exact=False).first.wait_for()
        check()
        page.keyboard.press("Escape")
        page.locator(".rail").get_by_text("圆桌讨论", exact=True).click()
        page.get_by_text("将决定转为项目待办").click()
        page.get_by_label("目标项目").select_option(index=1)
        page.locator("select[name=role]").select_option("1")
        page.get_by_label("执行计划").fill("核对样本")
        page.get_by_label("验收条件").fill("逐项一致")
        check()
        page.get_by_text("预览待办", exact=True).click()
        page.get_by_text("确认生成待办", exact=True).wait_for()
        check()
        page.get_by_text("确认生成待办", exact=True).click()
        page.get_by_text("待本人派工", exact=False).first.wait_for()
        assert not errors and not calls
        browser.close()
        print("Practice preview and meeting task OK at 1440, 390, 320")


if __name__ == "__main__":
    main()
