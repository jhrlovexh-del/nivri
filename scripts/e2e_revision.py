"""Restart Chrome, the workbench and the local backend. Only synthetic demo data is used."""

import argparse
import os
import tempfile
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright

QUESTION = "根据材料，新房间的识别正确次数是多少？请引用原文和证据编号。如有上一次的回答，说明原来答了多少次、这次是否要更正。"
CORRECTION = "原始日志去重后，新房间的 100 次试验中识别正确 63 次。"


def session(pw, args, home, phase):
    correction = CORRECTION
    if not args.server and phase == 2:
        correction += "\n日志条目[256]"
        args.fixture_reply = "合成答复 63 次\n> 日志条目[256]"
    with backend(args) as (port, model, calls), workbench(args, port, model, home=home) as url:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport=dict(width=1440, height=950), reduced_motion="reduce")
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?space=demo")
        page.wait_for_selector(".thread")
        draft = page.get_by_label("项目记录", exact=True)
        replies = page.locator(".entry.generated")
        preview = page.get_by_role("dialog", name="本机提问")

        def click(label):
            page.get_by_role("button", name=label, exact=True).first.click()

        def completed(n):
            expect(replies).to_have_count(n)
            expect(replies.last).to_have_attribute("data-status", "succeeded", timeout=70000)

        def snapshot(name):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            expect(page.locator(".toast")).to_have_count(0)
            if os.getenv("NIVRI_SCREENSHOTS"):
                folder = Path(os.environ["NIVRI_SCREENSHOTS"])
                page.screenshot(
                    path=str(folder / (("cpu-" if args.server else "stub-") + name + ".png"))
                )

        if phase == 1:
            draft.fill(QUESTION)
            click("问成员")
            preview.get_by_label("回答成员").select_option("4")
            preview.locator("input[type=checkbox]").first.check()
            click("发送给 Iris")
            completed(1)
        else:
            completed(1)
            expect(draft).to_have_value("")
            draft.fill("保留这段未发送的草稿")
            click("定位最近答复")
            replies.first.locator(".runCites button").first.click()
            click("更正证据")
            dialog = page.get_by_role("dialog", name="更正证据")
            expect(dialog).to_contain_text("71 次")
            dialog.get_by_label("新证据全文").fill(correction)
            dialog.get_by_label("来源", exact=True).fill("复核记录 B")
            dialog.get_by_label("修订原因").fill("初报误计了重复样本")
            click("确认更正")
            expect(replies.first).to_contain_text("依据已失效")
            expect(replies.first.get_by_text("填入建议草稿")).to_have_count(0)
            click("问成员")
            expect(preview.locator(".modelSources label")).to_have_count(1)
            expect(preview.locator(".modelSources")).to_contain_text(CORRECTION)
            click("返回编辑")
            click("用最新证据复问")
            expect(preview).to_contain_text(QUESTION)
            preview.locator(".wire summary").click()
            wire = preview.locator(".wire")
            expect(wire).to_contain_text("复核记录 B")
            expect(wire).not_to_contain_text("旧回答（待核对）")
            expect(wire).not_to_contain_text("71 次")
            toggle = preview.get_by_label("把旧回答发给模型对照")
            toggle.check()
            expect(wire).to_contain_text("旧回答（待核对）")
            expect(wire).not_to_contain_text("这段未发送")
            click("取消复问")
            expect(preview).to_have_count(0)
            assert not calls
            page.set_viewport_size(dict(width=390, height=844))
            click("用最新证据复问")
            expect(preview.get_by_role("button", name="发送给 Iris")).to_be_enabled()
            expect(toggle).not_to_be_checked()
            snapshot("revisit-mobile")
            click("发送给 Iris")
            completed(2)
            expect(draft).to_have_value("保留这段未发送的草稿")
            expect(replies.last).to_contain_text("本次未向模型提供旧回答")
            expect(replies.last.locator(".basisText")).to_contain_text(CORRECTION)
            replies.last.locator(".priorText summary").click()
            replies.last.scroll_into_view_if_needed()
            if not args.server:
                help_text = replies.last.locator(".referenceHelp")
                expect(help_text).to_contain_text("原文摘录中的 [256]")
                expect(help_text).not_to_contain_text("有编号不在本次材料中")
            snapshot("comparison-mobile")
            replies.last.locator(".runCites button").first.click()
            expect(page.locator(".evi.chosen")).to_contain_text("复核记录 B")
            page.locator(".evi.chosen").get_by_text("回到原文").click()
            page.set_viewport_size(dict(width=1440, height=950))
            click("用最新证据复问")
            toggle.check()
            click("发送给 Iris")
            completed(3)
            expect(replies.last).to_contain_text("本次向模型提供了旧回答")
            expect(draft).to_have_value("保留这段未发送的草稿")
            page.reload()
            completed(3)
            click("定位最近答复")
            replies.last.locator(".priorText summary").click()
            replies.last.scroll_into_view_if_needed()
            snapshot("comparison")
            if not args.server:
                expect(replies.last).to_contain_text("原文摘录中的 [256]")
                assert len(calls) == 2
                assert "合成答复" not in calls[0]["messages"][1]["content"]
                assert "合成答复" in calls[1]["messages"][1]["content"]
                expect(replies.last).to_contain_text("回答未标明可核对的材料编号")
        state = page.request.get(url + "api/demo").json()["state"]
        if phase == 2:
            old, fresh, compare = state["runs"]
            assert old["outdated"] and fresh["independent"] and not compare["independent"]
            for row in [fresh, compare]:
                assert row["prior_receipt"] == old["receipt"] and row["revisit"] == old["id"]
                assert row["evidence"] == old["current_evidence"] != old["evidence"]
                assert row["message"] == old["message"] == QUESTION
            assert not state["reviews"]
        assert not errors, errors
        browser.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--server", type=Path)
    ap.add_argument("--weights", type=Path)
    ap.add_argument("--alias", default="nivri-local")
    ap.add_argument("--output", type=Path, help="Keep synthetic run receipts in a new local directory")
    args = ap.parse_args()
    if bool(args.server) != bool(args.weights):
        ap.error("Provide both --server and --weights for CPU inference")
    args.dist = ROOT / "ui/dist"
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        for phase in (1, 2):
            session(pw, args, str(args.output or tmp), phase)
    print(
        "OK: two browser and server sessions, evidence, draft, independent and comparison modes",
        "CPU" if args.server else "fixture",
    )


if __name__ == "__main__":
    main()
