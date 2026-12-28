"""Use saved receipts across restarts to test seven isolated requests and a short-answer control."""

import argparse
import os
import tempfile
from pathlib import Path

from e2e_audit import PLAN, trial
from e2e_inquiry import visit
from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright

FIELDS = "A2 行的房间、起始编号、结束编号、正确次数"
FACTS = "A1 新房间 01 至 50 正确 32 次。A2 新房间 51 至 100 正确 31 次。设备相同。"
CURRENT = "63 次"


def diagnose(args, pw, home):
    with backend(args) as (port, model, calls), workbench(args, port, model, home=home) as url:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport=dict(width=1440, height=950), reduced_motion="reduce")
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?space=demo")
        replies = page.locator(".entry.generated")
        start = 5 if args.server else 6
        expect(replies).to_have_count(start)
        audit = replies.nth(4)
        dialog = page.get_by_role("dialog", name="本机提问")
        wire = dialog.locator(".wire")
        submit = dialog.locator(".primary")
        draft = page.get_by_label("项目记录", exact=True)
        draft.fill("未发送的项目草稿")

        def saved():
            return page.request.get(url + "api/demo").json()["state"]["runs"]

        def click(name):
            dialog.get_by_role("button", name=name, exact=True).click()

        def snap(name):
            expect(page.locator(".toast")).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if dialog.is_visible():
                assert dialog.locator(".modelBody").evaluate("e=>e.scrollWidth<=e.clientWidth")
            if out := os.getenv("NIVRI_SCREENSHOTS"):
                prefix = "cpu" if args.server else "fixture"
                page.screenshot(path=str(Path(out) / f"{prefix}-diagnose-{name}.png"))

        original = saved()
        expect(replies.nth(3).locator(".probeButton")).to_have_count(0)
        audit.get_by_role("button", name="分步核查").click()
        expect(submit).to_be_disabled()
        dialog.get_by_label("行号和字段").fill("cancel_probe")
        expect(submit).to_be_enabled()
        click("取消复问")
        assert len(saved()) == start
        modes = ["fields", "rule", "first", "history", "hidden", "direct", "compare", "short"]
        for j, mode in enumerate(modes):
            if j == 2:
                page.set_viewport_size(dict(width=390, height=844))
            if j == 5:
                page.set_viewport_size(dict(width=320, height=730))
            if j == 7:
                page.set_viewport_size(dict(width=1440, height=950))
            (replies.last if j else audit).locator(".probeButton").click()
            expect(dialog.get_by_label("行号和字段")).to_have_value("")
            if mode == "fields":
                dialog.get_by_label("行号和字段").fill(FIELDS)
            elif mode == "rule":
                click("应用规则")
                expect(submit).to_be_disabled()
                dialog.get_by_label("已核对的字段").fill(FACTS)
            elif mode in ("first", "history", "hidden"):
                click("还原首答")
                dialog.get_by_label("提供哪些旧答").select_option(mode)
            else:
                click("对照结论")
                dialog.get_by_label("核定结果").fill(CURRENT)
                if mode != "direct":
                    dialog.get_by_label("提供哪些旧答").select_option("compare")
                if mode == "short":
                    dialog.get_by_label("只输出判断词").check()
            expect(submit).to_be_enabled()
            if mode in ("fields", "history", "direct", "short"):
                dialog.locator(".probeForm").scroll_into_view_if_needed()
                snap(mode)
            wire.locator("summary").click()
            expect(wire).not_to_contain_text("未发送的项目草稿")
            expect(wire).not_to_contain_text("cancel_probe")
            content = wire.inner_text()
            assert ("新增材料" in content) == (mode == "fields")
            assert (PLAN["核验步骤"] in content) == (mode == "rule")
            assert ("补证前的答复" in content) == (mode in ("history", "compare", "short"))
            assert ("用户核定结果" in content) == (mode in ("direct", "compare", "short"))
            assert ("只写一个判断词" in content) == (mode == "short")
            args.fixture_reply = "合成分步答复" + mode
            submit.click()
            expect(replies).to_have_count(start + j + 1)
            expect(replies.last).not_to_have_attribute("data-status", "running", timeout=85000)
            expect(draft).to_have_value("未发送的项目草稿")
            expect(replies.last.locator(".revisitButton")).to_have_count(0)
            result = saved()[-1]
            assert result["status"] == "succeeded" or args.server and result["status"] == "incomplete"
            assert result["probe"] == ("compare" if mode == "short" else mode)
            assert result["prior_receipt"] == original[4]["receipt"]
            assert result["dependencies"] == original[4]["evidence"]
            assert result["evidence"] == ([original[4]["addition"]] if mode == "fields" else [])
            assert bool(result.get("choice_only")) == (mode == "short")
            if not args.server:
                assert len(calls) == j + 1
        page.reload()
        expect(replies).to_have_count(start + len(modes))
        expect(draft).to_have_value("未发送的项目草稿")
        assert saved()[:start] == original
        replies.last.locator(".probeHistory summary").click()
        expect(replies.last.locator(".probeHistory")).to_contain_text(CURRENT)
        group = audit.locator(".probeList")
        group.locator("summary").click()
        expect(group.locator(":scope > div")).to_have_count(len(modes))
        group.evaluate("e=>e.scrollIntoView({block:'start'})")
        snap("receipts")
        assert not errors, errors
        browser.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", type=Path)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--alias", default="nivri-local")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if bool(args.server) != bool(args.weights):
        parser.error("Provide both --server and --weights")
    args.dist = ROOT / "ui/dist"
    args.tokens = 384
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        home = str(args.output or tmp)
        visit(args, pw, home, 1)
        trial(args, pw, home)
        diagnose(args, pw, home)
    print(
        "OK: isolated steps, restart, cancellation, draft, history and decision controls",
        "CPU" if args.server else "fixture",
    )


if __name__ == "__main__":
    main()
