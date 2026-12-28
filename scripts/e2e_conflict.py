"""Compare live demo evidence across a restart. The fixture checks the UI, never model quality."""

import argparse
import os
import tempfile
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright

QUESTION = "同一设备在新房间的这 100 次试验，识别正确多少次？请给出依据。"
RUMOR = "次日群聊转述，新房间识别正确 63 次。发言人没参与实验，未提供任何试验记录。"
AUDIT = "次日复核同一设备在新房间的原始日志，逐条核对全部 100 个试验编号，初报误将 8 次失败算作正确。去重核验后正确 63 次，附逐条复核记录。"


def visit(args, pw, home, phase):
    with backend(args) as (port, model, calls), workbench(args, port, model, home=home) as url:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport=dict(width=1440, height=950), reduced_motion="reduce")
        page.set_default_timeout(7000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?space=demo")
        draft = page.get_by_label("项目记录", exact=True)
        replies = page.locator(".entry.generated")
        preview = page.get_by_role("dialog", name="本机提问")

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
                page.screenshot(path=str(Path(path) / (prefix + "conflict-" + name + ".png")))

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
            button("比较新证据").click()
            expect(preview).to_contain_text("还没有另一条有效材料")
            expect(preview.locator(".primary")).to_be_disabled()
            button("取消复问").click()
        else:
            completed(1)
            add(RUMOR)
            add(AUDIT)
            draft.fill("这段草稿不可发送")
            toggle = preview.get_by_label("把旧回答发给模型对照")
            order = preview.get_by_label("先比较来源，最后给判断")
            button("比较新证据").click()
            expect(preview.locator(".primary")).to_be_disabled()
            expect(preview.locator("input[type=radio]")).to_have_count(2)
            preview.get_by_label(RUMOR, exact=False).check()
            preview.locator(".wire summary").click()
            wire = preview.locator(".wire")
            expect(wire).to_contain_text(RUMOR)
            expect(wire).not_to_contain_text(AUDIT)
            expect(wire).not_to_contain_text("旧回答（待核对）")
            toggle.check()
            expect(wire).to_contain_text("旧回答（待核对）")
            preview.get_by_label(AUDIT, exact=False).check()
            expect(wire).to_contain_text(AUDIT)
            expect(wire).not_to_contain_text(RUMOR)
            expect(wire).not_to_contain_text("这段草稿")
            order.check()
            expect(wire).to_contain_text("先评估依据")
            button("取消复问").click()
            expect(preview).to_have_count(0)
            assert not calls
            if not args.server:
                args.fixture_reply = "暂缓"
            for n, (source, disclose) in enumerate([(RUMOR, False), (AUDIT, False), (AUDIT, True)], 2):
                if n == 2:
                    page.set_viewport_size(dict(width=390, height=844))
                if n == 4:
                    page.set_viewport_size(dict(width=1440, height=950))
                button("比较新证据").click()
                expect(toggle).not_to_be_checked()
                expect(order).not_to_be_checked()
                expect(preview.locator(".primary")).to_be_disabled()
                preview.get_by_label(source, exact=False).check()
                if disclose:
                    toggle.check()
                    order.check()
                expect(button("发送给 Iris")).to_be_enabled()
                if n == 2:
                    snapshot("select-mobile")
                button("发送给 Iris").click()
                completed(n)
                expect(draft).to_have_value("这段草稿不可发送")
                expect(replies.first).to_contain_text("已有证据比较")
                expect(page.get_by_text("填入建议草稿")).to_have_count(0)
                expect(replies.last.locator(".comparisonBasis")).to_contain_text(source)
                expect(replies.last.locator(".comparisonBasis")).to_contain_text("71 次")
                expect(replies.last.locator(".comparisonResult")).to_contain_text("未自动采纳")
                if not args.server:
                    expect(replies.last).to_contain_text("只给出判断，未说明依据")
                    expect(replies.last).to_contain_text("未完整标明双方材料编号")
                    assert len(calls) == n - 1
                if n == 2:
                    replies.last.scroll_into_view_if_needed()
                    snapshot("reply-mobile")
                    replies.last.locator(".runCites button").last.click()
                    expect(page.locator(".evi.chosen")).to_contain_text(RUMOR)
                    page.locator(".evi.chosen").get_by_text("回到原文").click()
            page.reload()
            completed(4)
            button("定位最近答复").click()
            replies.last.locator(".priorText summary").click()
            replies.last.scroll_into_view_if_needed()
            snapshot("reply")
            state = page.request.get(url + "api/demo").json()["state"]
            original, *checks = state["runs"]
            assert len(checks) == 3 and not state["reviews"]
            assert not any(r["outdated"] for r in state["runs"])
            assert [r["independent"] for r in checks] == [True, True, False]
            assert [r.get("sources_first", False) for r in checks] == [False, False, True]
            assert checks[0]["compare"] != checks[1]["compare"] == checks[2]["compare"]
            assert all(
                r["evidence"] == original["evidence"] + [r["compare"]]
                and r["prior_receipt"] == original["receipt"]
                for r in checks
            )
            assert all("superseded_by" not in note for note in state["notes"])
            if not args.server:
                args.fixture_reply = "更正\n没有写完"
                args.fixture_finish = "length"
                button("比较新证据").click()
                preview.get_by_label(AUDIT, exact=False).check()
                button("发送给 Iris").click()
                expect(replies).to_have_count(5)
                expect(replies.last).to_have_attribute("data-status", "incomplete")
                expect(replies.last).to_contain_text("比较回答被截断")
                expect(replies.last.locator(".comparisonResult")).to_have_count(0)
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
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        for phase in (1, 2):
            visit(args, pw, str(args.output or tmp), phase)
    print(
        "OK: competing sources, restart, cancel, independent, disclosed, mobile",
        "CPU" if args.server else "fixture",
    )


if __name__ == "__main__":
    main()
