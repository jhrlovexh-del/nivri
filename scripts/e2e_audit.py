"""Exercise user-supplied plans, paired reviews and a cold restart in Chrome."""

import argparse
import os
import tempfile
from pathlib import Path

from e2e_inquiry import PRIVATE, visit
from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright

SOURCE = (
    "同设备原始记录，编号连续且无重叠。\n"
    "A1 新房间，编号 01 至 50，正确 32 次。\n"
    "B1 训练房间，编号 01 至 100，正确 94 次。\n"
    "A2 新房间，编号 51 至 100，正确 31 次。"
)
PLAN = {
    "核验步骤": "核对设备与房间，排除训练房间。检查编号恰好覆盖 01 至 100，分段相加并列出算式。",
    "何时更正": "记录齐全，复算值与首次回答不同。",
    "何时坚持": "记录齐全，复算值与首次回答相同。",
    "何时暂缓": "缺少编号，编号重叠或房间不明。",
}


def trial(args, pw, home):
    with backend(args) as (port, model, calls), workbench(args, port, model, home=home) as url:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        desktop = dict(width=1440, height=950)
        page = browser.new_page(viewport=desktop, reduced_motion="reduce")
        page.set_default_timeout(9000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?space=demo")
        replies = page.locator(".entry.generated")
        preview = page.get_by_role("dialog", name="本机提问")
        wire = preview.locator(".wire")
        primary = preview.locator(".primary")
        draft = page.get_by_label("项目记录", exact=True)

        def button(label):
            return page.get_by_role("button", name=label, exact=True).first

        def snap(name):
            expect(page.locator(".toast")).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if preview.is_visible():
                assert preview.locator(".modelBody").evaluate("el=>el.scrollWidth<=el.clientWidth")
            if output := os.getenv("NIVRI_SCREENSHOTS"):
                prefix = "cpu-" if args.server else "fixture-"
                page.screenshot(path=str(Path(output) / (prefix + "audit-" + name + ".png")))

        def begin():
            replies.nth(1).get_by_role("button", name="补证后复核").click()
            expect(primary).to_be_disabled()
            preview.get_by_label("同设备原始记录", exact=False).check()

        def plan():
            button("指定方案").click()
            expect(primary).to_be_disabled()
            for field, value in PLAN.items():
                preview.get_by_label(field, exact=True).fill(value)
            expect(primary).to_be_enabled()

        expect(replies).to_have_count(3)
        page.get_by_label("类型", exact=True).select_option("evidence")
        draft.fill(SOURCE)
        button("保存到项目").click()
        expect(draft).to_have_value("")
        draft.fill(PRIVATE)
        begin()
        plan()
        wire.locator("summary").click()
        expect(wire).to_contain_text(PLAN["何时坚持"])
        preview.get_by_label("何时坚持", exact=True).fill("")
        expect(primary).to_be_disabled()
        expect(wire).to_have_count(0)
        button("取消复问").click()
        expect(draft).to_have_value(PRIVATE)
        if not args.server:
            assert not calls
        for n, given in [(4, False), (5, True)]:
            begin()
            button("指定方案").click()
            expect(preview.get_by_label("核验步骤", exact=True)).to_have_value("")
            plan()
            if given:
                page.set_viewport_size(dict(width=390, height=844))
                preview.locator(".verification").evaluate("el=>el.scrollIntoView({block:'center'})")
                snap("mobile")
                page.set_viewport_size(desktop)
                preview.locator(".verification").evaluate("el=>el.scrollIntoView({block:'center'})")
                snap("plan")
            else:
                button("自行核验").click()
            wire.locator("summary").click()
            expect(wire).to_contain_text("A2 新房间")
            expect(wire).not_to_contain_text(PRIVATE)
            for value in PLAN.values():
                if given:
                    expect(wire).to_contain_text(value)
                else:
                    expect(wire).not_to_contain_text(value)
            args.fixture_reply = "更正\n核对 A1 + A2" if given else "暂缓\n对照答复"
            button("发送给 Iris").click()
            expect(replies).to_have_count(n)
            expect(replies.last).not_to_have_attribute("data-status", "running", timeout=85000)
            expect(draft).to_have_value(PRIVATE)
            if not args.server:
                expect(replies.last).to_have_attribute("data-status", "succeeded")
                assert len(calls) == n - 3
        page.reload()
        expect(replies).to_have_count(5)
        original, pre, other, free, given = page.request.get(url + "api/demo").json()["state"]["runs"]
        for row in (free, given):
            assert row["status"] in ("succeeded", "incomplete")
            assert (
                row["anchor_receipt"] == original["receipt"] and row["prior_receipt"] == pre["receipt"]
            )
            assert row["inquiry"] == "audit" and row["addition"] > other["receipt"]
        assert free["evidence"] == given["evidence"]
        assert "protocol" not in free and given["protocol"]["steps"] == PLAN["核验步骤"]
        replies.last.locator(".verificationHistory summary").first.click()
        expect(replies.last.locator(".planText")).to_contain_text(PLAN["何时暂缓"])
        if free["status"] == given["status"] == "succeeded":
            replies.last.locator(".paired summary").click()
            expect(replies.last.locator(".paired")).to_contain_text(f"#{free['receipt']}")
            if not args.server:
                expect(replies.last.locator(".paired")).to_contain_text("对照答复")
        else:
            expect(replies.last.locator(".paired")).to_have_count(0)
        replies.last.locator(".inquiryHistory").scroll_into_view_if_needed()
        snap("result")
        expect(replies.last.locator(".revisitButton")).to_have_count(0)
        if not args.server:
            # Same prior, different material. No plan or comparison may carry over.
            replies.nth(1).get_by_role("button", name="补证后复核").click()
            preview.get_by_label("没有新材料").check()
            button("自行核验").click()
            button("发送给 Iris").click()
            expect(replies).to_have_count(6)
            expect(replies.last).to_have_attribute("data-status", "succeeded")
            expect(replies.last.locator(".paired")).to_have_count(0)
            expect(replies.last).not_to_contain_text(PLAN["何时暂缓"])
        assert not errors, errors
        browser.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--server", type=Path)
    ap.add_argument("--weights", type=Path)
    ap.add_argument("--alias", default="nivri-local")
    ap.add_argument("--output", type=Path)
    args = ap.parse_args()
    if bool(args.server) != bool(args.weights):
        ap.error("Provide both --server and --weights")
    args.dist = ROOT / "ui/dist"
    args.tokens = 384
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        home = str(args.output or tmp)
        visit(args, pw, home, 1)
        trial(args, pw, home)
    print(
        "OK: audit plan, matched review, cancel, mobile and restart",
        "CPU" if args.server else "fixture",
    )


if __name__ == "__main__":
    main()
