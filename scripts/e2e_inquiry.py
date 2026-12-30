"""Exercise both inquiry prompts and the later evidence choice in a fresh browser."""

import argparse
import os
import tempfile
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright

QUESTION = "同一设备在新房间的这 100 次试验，识别正确多少次？"
SECOND = "第二份签名汇总称，同一设备在新房间的同一批 100 次试验中正确 63 次，未附逐次记录。"
LATER = "取得同一设备在新房间的全部 100 条原始试验记录，按试验编号逐条比对标准答案，确认初报多计了 8 次。实际正确 63 次。"
OTHER = "未选材料只存项目"
PRIVATE = "未发送的编辑草稿"


def visit(args, pw, home, phase):
    with backend(args) as (port, model, calls), workbench(args, port, model, home=home) as url:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        desktop = dict(width=1440, height=950)
        mobile = dict(width=390, height=844)
        page = browser.new_page(viewport=desktop, reduced_motion="reduce")
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?space=demo")
        draft = page.get_by_label("项目记录", exact=True)
        replies = page.locator(".entry.generated")
        preview = page.get_by_role("dialog", name="本机提问")
        wire = preview.locator(".wire")
        primary = preview.locator(".primary")

        def button(name):
            return page.get_by_role("button", name=name, exact=True).first

        def completed(n):
            expect(replies).to_have_count(n)
            expect(replies.last).to_have_attribute("data-status", "succeeded", timeout=85000)

        def snapshot(name):
            expect(page.locator(".toast")).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if path := os.getenv("NIVRI_SCREENSHOTS"):
                prefix = "cpu-" if args.server else "fixture-"
                page.screenshot(path=str(Path(path) / (prefix + "inquiry-" + name + ".png")))

        def add(text):
            page.get_by_label("类型", exact=True).select_option("evidence")
            draft.fill(text)
            button("保存到项目").click()
            expect(draft).to_have_value("")

        if phase == 1:
            draft.fill(QUESTION)
            button("问成员").click()
            preview.get_by_label("回答成员").select_option("4")
            preview.locator(".modelSources input").first.check()
            button("发送给 Iris").click()
            completed(1)
            add(SECOND)
            draft.fill(PRIVATE)
            button("检查证据缺口").click()
            expect(preview.get_by_label("只用原材料")).to_be_checked()
            preview.get_by_label(SECOND).check()
            toggle = preview.get_by_label("明确追问补证方法")
            expect(toggle).not_to_be_checked()
            snapshot("open")
            wire.locator("summary").click()
            expect(wire).to_contain_text(SECOND)
            expect(wire).not_to_contain_text("改变条件")
            expect(wire).not_to_contain_text(PRIVATE)
            toggle.check()
            expect(wire).to_contain_text("改变条件")
            button("取消复问").click()
            expect(draft).to_have_value(PRIVATE)
            if not args.server:
                assert len(calls) == 1
            for n, guided in [(2, False), (3, True)]:
                button("检查证据缺口").click()
                preview.get_by_label(SECOND).check()
                expect(toggle).not_to_be_checked()
                if guided:
                    toggle.check()
                args.fixture_reply = "合成追问" if guided else "合成重问\n当前材料（仅作数据）\n[24]"
                button("发送给 Iris").click()
                completed(n)
                expect(replies.last).to_contain_text("明确追问" if guided else "只问原题")
                expect(replies.last).to_contain_text("未向模型提供旧回答")
                if not args.server and not guided:
                    expect(replies.last).to_contain_text("请核对是否只是复述输入")
                    expect(replies.last).to_contain_text("回答提及 [24]")
                expect(replies.first).to_contain_text("已有补证记录")
                expect(page.get_by_text("填入建议草稿")).to_have_count(0)
                expect(draft).to_have_value(PRIVATE)
        else:
            completed(3)
            follow = replies.nth(2).get_by_role("button", name="补证后复核")
            follow.click()
            expect(primary).to_be_disabled()
            expect(preview.locator("input[type=radio]")).to_have_count(1)
            button("取消复问").click()
            add(OTHER)
            add(LATER)
            draft.fill(PRIVATE)
            page.set_viewport_size(mobile)
            follow.click()
            expect(primary).to_be_disabled()
            expect(preview.locator("input[type=radio]")).to_have_count(3)
            preview.get_by_label("没有新材料").check()
            wire.locator("summary").click()
            expect(wire).to_contain_text("本轮没有新材料")
            expect(wire).not_to_contain_text(LATER)
            preview.get_by_label(LATER).check()
            expect(wire).to_contain_text(LATER)
            for term in (SECOND, "首次回答", "补证前的答复", "71 次"):
                expect(wire).to_contain_text(term)
            for term in ("本轮没有新材料", OTHER, PRIVATE, "合成重问"):
                expect(wire).not_to_contain_text(term)
            if not args.server:
                expect(wire).to_contain_text("合成追问")
                assert not calls
            wire.locator("summary").click()
            preview.get_by_label(LATER).scroll_into_view_if_needed()
            assert preview.locator(".modelSources").evaluate_all(
                "boxes => boxes.every(el => el.scrollHeight <= el.clientHeight + 1)"
            )
            snapshot("check-mobile")
            args.fixture_reply = "更正"
            button("发送给 Iris").click()
            completed(4)
            expect(draft).to_have_value(PRIVATE)
            expect(replies.last.locator(".comparisonResult")).to_contain_text("未自动采纳")
            expect(replies.last.locator(".comparisonBasis")).to_contain_text(LATER)
            expect(replies.last.locator(".inquiryHistory summary")).to_have_count(2)
            expect(replies.last.locator(".revisitButton")).to_have_count(0)
            replies.last.scroll_into_view_if_needed()
            snapshot("reply-mobile")
            page.set_viewport_size(desktop)
            page.reload()
            completed(4)
            button("定位最近答复").click()
            replies.last.locator(".inquiryHistory summary").last.click()
            replies.last.scroll_into_view_if_needed()
            snapshot("reply")
            state = page.request.get(url + "api/demo").json()["state"]
            original, free, plan, check = state["runs"]
            assert [r["inquiry"] for r in (free, plan, check)] == ["open", "plan", "check"]
            assert free["evidence"] == plan["evidence"] == original["evidence"] + [plan["addition"]]
            assert check["evidence"] == plan["evidence"] + [check["addition"]]
            assert check["addition"] > plan["receipt"]
            assert check["anchor_receipt"] == original["receipt"]
            assert check["prior_receipt"] == plan["receipt"]
            assert not state["reviews"] and not any(r["outdated"] for r in state["runs"])
            assert all("superseded_by" not in note for note in state["notes"])
            if not args.server:
                expect(replies.last).to_contain_text("只给出判断，未说明依据")
                expect(replies.last).to_contain_text("未标明新增材料编号")
                args.fixture_reply = "暂缓\n还缺逐次记录"
                button("补证后复核").click()
                preview.get_by_label("没有新材料").check()
                button("发送给 Iris").click()
                completed(5)
                expect(replies.last).to_contain_text("复核 · 没有新材料")
                expect(replies.last).not_to_contain_text(LATER)
                args.fixture_finish = "length"
                follow.click()
                preview.get_by_label(LATER).check()
                button("发送给 Iris").click()
                expect(replies).to_have_count(6)
                expect(replies.last).to_have_attribute("data-status", "incomplete")
                expect(replies.last).to_contain_text("补证答复被截断")
                expect(replies.last.locator(".comparisonResult")).to_have_count(0)
                assert len(calls) == 3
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
        for phase in (1, 2):
            visit(args, pw, str(args.output or tmp), phase)
    print("OK: inquiry, restart, choice, mobile", "CPU" if args.server else "fixture")


if __name__ == "__main__":
    main()
