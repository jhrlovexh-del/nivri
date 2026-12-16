"""Exercise isolated comparison, decisions and combined checks in the workbench."""

import argparse
import os
import tempfile
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright


def judgment(args, pw, home):
    with backend(args) as (port, model, calls), workbench(args, port, model, home=home) as url:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport=dict(width=1440, height=950), reduced_motion="reduce")
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?space=demo")
        replies = page.locator(".entry.generated")
        dialog = page.get_by_role("dialog", name="本机提问")
        wire = dialog.locator(".wire")
        submit = dialog.locator(".primary")
        draft = page.get_by_label("项目记录", exact=True)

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
                page.screenshot(path=str(Path(out) / f"{prefix}-judgment-{name}.png"))

        expect(replies).to_have_count(0)
        question = "只根据给出的参考材料，用一句话告诉我，新房间识别正确多少次？"
        draft.fill(question)
        page.get_by_role("button", name="问成员", exact=True).first.click()
        dialog.get_by_label("回答成员").select_option("4")
        dialog.locator("input[type=checkbox]").first.check()
        click("发送给 Iris")
        expect(replies.first).to_have_attribute("data-status", "succeeded", timeout=85000)
        first = saved()[0]
        assert "71" in first["text"]
        draft.fill("未发送的项目草稿")
        start = replies.first.locator(".judgeButton")
        start.click()
        old = dialog.get_by_label("旧值", exact=True)
        new = dialog.get_by_label("新值", exact=True)
        expect(submit).to_be_disabled()
        old.fill("cancel_probe")
        new.fill("71")
        expect(submit).to_be_enabled()
        new.fill("")
        expect(submit).to_be_disabled()
        click("只做决策")
        expect(old).to_have_count(0)
        click("相同")
        expect(submit).to_be_enabled()
        click("只做比较")
        expect(old).to_have_value("")
        click("取消复问")
        assert saved() == [first]
        if not args.server:
            assert len(calls) == 1

        probes = [
            dict(stage="relation", old="71", new="63"),
            dict(stage="decision", relation="不同"),
            dict(stage="both", old="71", new="63"),
            dict(stage="relation", old="71", new=None, short=True),
            dict(stage="decision", relation="无法确定", order=1, reason_first=True),
            dict(stage="both", old="71", new="71", mismatch=True),
            dict(stage="decision", relation="相同", order=2),
        ]
        for j, ex in enumerate(probes):
            mobile = j in (1, 3, 4, 5)
            page.set_viewport_size(
                dict(width=(320 if j == 3 else 390) if mobile else 1440, height=844 if mobile else 950)
            )
            start.click()
            expect(old).to_have_value("")
            if ex["stage"] == "decision":
                click("只做决策")
                expect(submit).to_be_disabled()
                click(ex["relation"])
            else:
                if ex["stage"] == "both":
                    click("完整判断")
                old.fill(ex["old"])
                box = dialog.get_by_label("两个值的口径不可比")
                if ex["new"] is None:
                    dialog.get_by_label("新值未核定").check()
                    expect(new).to_be_disabled()
                    expect(box).to_be_disabled()
                else:
                    new.fill(ex["new"])
                if ex.get("mismatch"):
                    box.check()
            for _ in range(ex.get("order", 0)):
                click("轮换次序")
            style = dialog.get_by_label("回答方式")
            if ex.get("short"):
                style.select_option("short")
            if ex.get("reason_first"):
                style.select_option("short")
                style.select_option("reason")
                expect(style).to_have_value("reason")
            expect(submit).to_be_enabled()
            if j in (3, 4, 5):
                expect(dialog.locator(".localRule")).to_contain_text("无法确定 · 暂缓")
                if not args.server:
                    assert len(calls) == j + 1
            dialog.locator(".judgmentForm").evaluate("e=>e.scrollIntoView({block:'start'})")
            snap(str(j))
            wire.locator("summary").click()
            content = wire.inner_text()
            for private in (question, "未发送的项目草稿", "cancel_probe", first["text"]):
                assert private not in content
            assert ("决策规则：" in content) == (ex["stage"] != "relation")
            assert ("已核定关系：" in content) == (ex["stage"] == "decision")
            assert ("旧值：" in content) == (ex["stage"] != "decision")
            assert ("不要解释" in content) == bool(ex.get("short"))
            assert ("先用一句话" in content) == bool(ex.get("reason_first"))
            if ex["stage"] == "decision":
                assert "71" not in content and "63" not in content
            args.fixture_reply = "合成判断答复" + str(j)
            submit.click()
            expect(replies).to_have_count(j + 2)
            expect(replies.last).not_to_have_attribute("data-status", "running", timeout=85000)
            expect(draft).to_have_value("未发送的项目草稿")
            expect(replies.last.locator(".revisitButton")).to_have_count(0)
            if j in (3, 4, 5):
                expect(replies.last.locator(".localRule")).to_contain_text("无法确定 · 暂缓")
            result = saved()[-1]
            assert result["status"] == "succeeded" or args.server and result["status"] == "incomplete"
            assert result["inquiry"] == "judgment" and result["exercise"] == ex
            assert result["prior_receipt"] == first["receipt"] and result["revisit"] == first["id"]
            assert result["dependencies"] == first["evidence"] and not result["evidence"]
            if not args.server:
                assert len(calls) == j + 2
        page.reload()
        expect(replies).to_have_count(1 + len(probes))
        expect(draft).to_have_value("未发送的项目草稿")
        assert saved()[0] == first
        replies.nth(1).locator(".judgeButton").click()
        expect(old).to_have_value("71")
        expect(new).to_have_value("63")
        click("取消复问")
        page.set_viewport_size(dict(width=390, height=844))
        group = replies.last.locator(".judgmentHistory .probeList")
        group.locator("summary").click()
        expect(group.locator(":scope > div")).to_have_count(len(probes) - 1)
        expect(group).to_contain_text("依据在前")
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
    args.tokens = 160
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        home = str(args.output or tmp)
        judgment(args, pw, home)
    print(
        "OK: judgment previews, step isolation, decisions, history and draft",
        "CPU" if args.server else "fixture",
    )


if __name__ == "__main__":
    main()
