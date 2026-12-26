"""Owner actions in Chrome with an empty temporary installation and a local model stub."""

import os
import tempfile
from argparse import Namespace
from datetime import timedelta
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright

from nivri.connect import sync
from nivri.service import execute
from nivri.store import database
from nivri.team import tick


def main():
    args = Namespace(server=None, dist=ROOT / "ui/dist")
    out = os.getenv("NIVRI_SCREENSHOTS")
    with (
        backend(args) as (port, model, calls),
        tempfile.TemporaryDirectory() as home,
        workbench(args, port, model, home=home) as url,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport=dict(width=1440, height=950), reduced_motion="reduce")
        page.set_default_timeout(5000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.wait_for_selector(".thread")
        dialog = page.get_by_role("dialog")
        review = page.get_by_role("dialog", name="核对个人记忆")

        def button(label):
            scope = dialog if dialog.is_visible() else page
            scope.get_by_role("button", name=label, exact=True).first.click()
            if label == "取消":
                expect(dialog).to_have_count(0)
            elif label == "返回修改":
                expect(review).to_have_count(0)

        def open_time():
            page.locator(".inspector").wait_for()
            button("设置每日可用时间")
            page.get_by_role("dialog", name="每日可用时间").wait_for()

        def capture(tag):
            assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            expect(page.locator(".toast")).to_have_count(0)
            if out:
                page.screenshot(path=str(Path(out) / ("owner-" + tag + ".png")))

        def proposal(source, minutes):
            dialog.get_by_label("本人原句").fill(source)
            dialog.get_by_label("每天可用的分钟数").fill(str(minutes))
            button("预览变更")
            expect(review).to_be_visible()
            expect(review).to_contain_text(source)
            expect(review).to_contain_text("复查时间")
            expect(review.get_by_role("button", name="确认保存")).to_be_disabled()

        def save(stop=False):
            review.get_by_role("checkbox").check()
            button("确认停用" if stop else "确认保存")
            expect(dialog).to_have_count(0)

        draft = page.get_by_label("项目记录")
        draft.fill("只是举例，每天投入 60 分钟，不要保存为个人设置。")
        expect(page.locator(".inspector")).to_have_count(0)
        button("切换详情")
        open_time()
        expect(dialog).to_contain_text("尚未设置")
        assert not dialog.get_by_label("本人原句").input_value()
        for width in (1440, 390, 320):
            page.set_viewport_size(dict(width=width, height=890))
            sentence = dialog.get_by_label("本人原句")
            sentence.fill("我每天可以投入 1 小时 15 分钟。")
            button("从原句提取时长")
            expect(dialog.get_by_role("button", name="填入每天 75 分钟")).to_be_visible()
            capture(f"suggestion-{width}")
            button("填入每天 75 分钟")
            expect(dialog.get_by_label("每天可用的分钟数")).to_have_value("75")
            sentence.fill("如果每天能投入 20 分钟呢？")
            expect(dialog.get_by_role("button", name="填入每天 75 分钟")).to_have_count(0)
            expect(dialog.get_by_label("每天可用的分钟数")).to_have_value("")
            dialog.get_by_label("每天可用的分钟数").fill("20")
            button("从原句提取时长")
            expect(dialog).to_contain_text("请换成自己的明确决定")
            button("预览变更")
            expect(review.get_by_role("checkbox")).to_be_disabled()
            expect(review.get_by_role("alert")).to_contain_text("请换成自己的明确决定")
            capture(f"discussion-{width}")
            button("取消")
            if width == 390:
                button("切换详情")
            open_time()
            expect(dialog).to_contain_text("尚未设置")
        page.set_viewport_size(dict(width=1440, height=950))
        proposal("只是讨论", 60)
        page.keyboard.press("Escape")
        expect(dialog).to_have_count(0)
        open_time()
        expect(dialog).to_contain_text("尚未设置")
        proposal("每天可以投入半小时。", 15)
        expect(review.get_by_role("alert")).to_contain_text("手填为 15 分钟")
        button("返回修改")
        expect(dialog.get_by_label("本人原句")).to_have_value("每天可以投入半小时。")
        proposal("每天可以投入半小时。", 30)
        capture("preview")
        save()
        assert draft.input_value().startswith("只是举例")
        page.reload()
        open_time()
        expect(dialog).to_contain_text("每天 30 分钟")
        button("取消")
        page.locator(".tab").nth(1).locator("button").first.click()
        open_time()
        expect(dialog).to_contain_text("尚未设置")
        button("取消")
        page.locator(".tab").first.locator("button").first.click()
        with database(Path(home) / "demo.sqlite3") as s:
            old = s.last("remember", "daily-minutes")
            key = old["project"]
            project = s.last("project", key)
            execute(
                s,
                dict(
                    op="advance",
                    key=key,
                    role=old["role"],
                    expected=project["id"],
                    stage=0,
                    version="v2",
                    reason="new release",
                    proof="new schedule",
                ),
            )
        page.reload()
        open_time()
        expect(dialog).to_contain_text("原记录适用于 v1，当前项目为 v2")
        expect(dialog).not_to_contain_text("约需")
        expect(dialog.get_by_label("每天可用的分钟数")).to_have_value("")
        capture("new-version")
        button("取消")
        with database(Path(home) / "demo.sqlite3") as s:
            execute(
                s,
                dict(
                    op="advance",
                    key=key,
                    role=old["role"],
                    expected=s.last("project", key)["id"],
                    stage=0,
                    version=old["version"],
                    reason="check old label",
                    proof="new schedule",
                ),
            )
        page.reload()
        open_time()
        expect(dialog).to_contain_text("现已回到 v1")
        expect(dialog).not_to_contain_text("约需")
        expect(dialog.get_by_label("每天可用的分钟数")).to_have_value("")
        button("取消")
        page.locator("[title=切换明暗主题]").click()
        page.set_viewport_size(dict(width=390, height=844))
        page.locator(".inspector").wait_for(state="hidden")
        button("切换详情")
        open_time()
        expect(dialog).to_contain_text("已暂停使用")
        capture("new-version-mobile")
        proposal("开学后，每天留 20 分钟做这项验证。", 20)
        expect(review).to_contain_text("每天 30 分钟")
        expect(review).to_contain_text("每天 20 分钟")
        capture("correction-mobile")
        button("取消")
        open_time()
        expect(dialog).to_contain_text("每天 30 分钟")
        proposal("开学后，每天留 20 分钟做这项验证。", 20)
        save()
        open_time()
        dialog.locator("summary").click()
        expect(dialog.locator("details")).to_contain_text("每天 30 分钟")
        capture("history-mobile")
        button("停用")
        dialog.get_by_label("修订原因").fill("进入假期")
        button("预览变更")
        expect(review).to_contain_text("进入假期")
        save(stop=True)
        open_time()
        expect(dialog).to_contain_text("尚未设置")
        expect(dialog).to_contain_text("查看历史（2）")
        button("取消")
        page.set_viewport_size(dict(width=1440, height=950))
        page.locator(".rail").get_by_text("记忆", exact=True).click()
        button("添加记忆")
        for label, value in [
            ("成员", "1"),
            ("记忆层", "user"),
            ("本人意图", "discuss"),
            ("可信程度", "high"),
            ("可见范围", "true"),
        ]:
            dialog.get_by_label(label, exact=True).select_option(value)
        for label, value in [
            ("记录名称", "节奏"),
            ("内容", "周五讨论"),
            ("来源", "本人说明"),
            ("适用范围", "本学期"),
            ("复查条件", "期末"),
            ("本人确认依据", "课表"),
        ]:
            dialog.get_by_label(label, exact=True).fill(value)
        button("预览变更")
        expect(dialog.get_by_role("alert")).to_contain_text("本人意图")
        dialog.get_by_label("本人意图", exact=True).select_option("confirmed")
        button("预览变更")
        expect(review).to_contain_text("团队所有成员")
        save()

        def personal():
            button("管理个人记忆")
            dialog.get_by_label("成员", exact=True).select_option("1")
            button("查看记录")
            page.get_by_role("dialog", name="Atlas · 个人记忆").wait_for()

        personal()
        button("更正")
        dialog.get_by_label("内容", exact=True).fill("周六讨论")
        dialog.get_by_label("来源", exact=True).fill("本人更正")
        dialog.get_by_label("修订原因").fill("调课")
        dialog.get_by_label("本人确认依据").fill("新课表")
        dialog.get_by_label("可见范围").select_option("false")
        button("预览变更")
        expect(review).to_contain_text("仅 Atlas")
        expect(review).to_contain_text("团队所有成员")
        save()
        expect(page.get_by_text("周五讨论")).to_have_count(0)
        expect(page.get_by_text("周六讨论")).to_have_count(0)
        page.set_viewport_size(dict(width=390, height=844))
        personal()
        expect(dialog).to_contain_text("周六讨论")
        capture("private-mobile")
        dialog.get_by_role("button", name="停用", exact=True).click()
        dialog.get_by_label("修订原因").fill("结课")
        button("预览变更")
        save(stop=True)
        personal()
        expect(dialog.get_by_role("button", name="停用", exact=True)).to_have_count(0)
        expect(dialog).to_contain_text("结课")
        finished = 153614295494
        sample = 1278455344230334865
        with database(Path(home) / "demo.sqlite3") as s:
            execute(
                s,
                dict(
                    op="explore",
                    role=1,
                    key="external.32",
                    version="32",
                    source="local",
                    observation="独立观察",
                    impact="同名本地待办",
                    check="本地核验",
                    lane="core",
                    urgent=True,
                ),
            )
            assert sync(s, [], [finished])["closed"] == 0
            sync(s, [dict(id=i, role=1) for i in (sample, sample + 1, 32, finished)])
        page.set_viewport_size(dict(width=1440, height=920))
        page.reload()
        page.locator(".rail").get_by_text("收件箱", exact=False).first.click()
        for width in (1440, 390, 320):
            page.set_viewport_size(dict(width=width, height=920))
            expect(page.locator(".todo").filter(has_text=str(finished))).to_have_count(0)
            for value in (sample, sample + 1):
                expect(page.locator(".todo").filter(has_text=str(value))).to_have_count(1)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.locator(".todo").filter(has_text=str(sample + 1)).click()
        expect(page.get_by_role("dialog", name="协作记录")).to_contain_text(str(sample + 1))
        with database(Path(home) / "demo.sqlite3") as s:
            assert sync(s, [], [sample, 32])["closed"] == 2
        page.set_viewport_size(dict(width=1440, height=920))
        page.reload()
        page.locator(".rail").get_by_text("收件箱", exact=False).first.click()
        expect(page.locator(".todo").filter(has_text=str(sample + 1))).to_have_count(1)
        expect(page.locator(".todo").filter(has_text=str(sample))).to_have_count(0)
        page.locator(".todo").filter(has_text="同名本地待办").click()
        expect(dialog.get_by_role("button", name="确认处理")).to_be_visible()
        button("取消")
        with database(Path(home) / "demo.sqlite3") as s:
            execute(
                s,
                dict(
                    op="explore",
                    role=1,
                    key="review.daily",
                    version="0",
                    source="local",
                    observation="观察",
                    impact="检查复核链路",
                    check="核实",
                    lane="core",
                    urgent=True,
                ),
            )
            s.now += timedelta(days=1)
            tick(s)
        page.reload()
        page.locator(".rail").get_by_text("收件箱", exact=False).first.click()
        for width in (1440, 390):
            page.set_viewport_size(dict(width=width, height=920))
            page.locator(".todo").filter(has_text="检查复核链路").click()
            expect(dialog.get_by_role("button", name="确认处理")).to_be_visible()
            button("取消")
            page.locator(".todo").filter(has_text="核对重要变化").first.click()
            expect(dialog).to_contain_text("到期复盘")
            button("取消")
        assert not calls and not errors, errors
        browser.close()
        print(
            "OK: explicit confirmation, draft, cancellation, scope, history, mobile, retirement, no model calls"
        )


if __name__ == "__main__":
    main()
