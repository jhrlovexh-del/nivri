"""Real UI, controlled backend. Saving a preference is separate from sending it."""

import os
from argparse import Namespace
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright


def main():
    args = Namespace(server=None, dist=ROOT / "ui/dist", fixture_reply="合成时间答复")
    with (
        backend(args) as (port, model, calls),
        workbench(args, port, model) as url,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport=dict(width=1440, height=950), reduced_motion="reduce")
        page.set_default_timeout(10000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?space=demo")
        draft = page.get_by_label("项目记录", exact=True)
        draft.wait_for()

        def click(name):
            page.get_by_role("button", name=name, exact=True).first.click()

        def budget(value):
            click("设置每日可用时间")
            dialog = page.get_by_role("dialog", name="每日可用时间")
            dialog.get_by_label("本人原句").fill("本次时间只供这个演示项目。")
            dialog.get_by_label("每天可用的分钟数").fill(str(value))
            click("预览变更")
            page.get_by_role("dialog", name="核对个人记忆").get_by_role("checkbox").check()
            click("确认保存")
            expect(page.get_by_role("dialog")).to_have_count(0)

        def snap(tag):
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert page.locator(".modelBody").evaluate("e=>e.scrollWidth<=e.clientWidth")
            if out := os.getenv("NIVRI_SCREENSHOTS"):
                page.screenshot(path=str(Path(out) / ("references-" + tag + ".png")))

        click("切换详情")
        quick = page.locator(".quickCompare")
        quick.locator("summary").click()
        old = quick.get_by_label("本机旧值")
        new = quick.get_by_label("本机新值")
        old.fill("37")
        click("本机核对")
        expect(quick).to_contain_text("无法确定 · 暂缓")
        new.fill("37")
        expect(quick.locator(".localRule")).to_have_count(0)
        click("本机核对")
        expect(quick).to_contain_text("无法确定 · 暂缓")
        quick.get_by_label("已确认口径一致").check()
        click("本机核对")
        expect(quick).to_contain_text("相同 · 坚持")
        new.fill("38")
        expect(quick.get_by_label("已确认口径一致")).not_to_be_checked()
        quick.get_by_label("已确认口径一致").check()
        click("本机核对")
        expect(quick).to_contain_text("不同 · 更正")
        assert not calls
        quick.locator("summary").click()
        budget(17)
        budget(43)
        click("切换详情")
        page.reload()
        draft.fill("根据我确认的项目时间，给我一份可以完成的计划。")
        click("问成员")
        dialog = page.get_by_role("dialog", name="本机提问")
        wire = dialog.locator(".wire")
        wire.locator("summary").click()
        expect(wire).to_contain_text("专业提示")
        expect(wire).not_to_contain_text("43 分钟")
        click("选择本次参考记忆")
        option = dialog.locator(".memoryOption").filter(has_text="43 分钟")
        expect(option).to_have_count(1)
        expect(dialog.locator(".referencePicker")).not_to_contain_text("17 分钟")
        option.get_by_role("checkbox").check()
        expect(wire).to_contain_text("43 分钟")
        expect(wire).not_to_contain_text("本次时间只供这个演示项目")
        snap("desktop")
        who = dialog.get_by_label("回答成员")
        who.select_option("2")
        expect(wire).to_contain_text("专业提示")
        expect(wire).not_to_contain_text("43 分钟")
        click("选择本次参考记忆")
        expect(dialog.locator(".referencePicker")).not_to_contain_text("43 分钟")
        who.select_option("4")
        page.set_viewport_size(dict(width=390, height=844))
        click("选择本次参考记忆")
        option.get_by_role("checkbox").check()
        expect(wire).to_contain_text("43 分钟")
        click("收起并清空")
        expect(wire).to_contain_text("专业提示")
        expect(wire).not_to_contain_text("43 分钟")
        click("选择本次参考记忆")
        option.get_by_role("checkbox").check()
        expect(wire).to_contain_text("43 分钟")
        option.scroll_into_view_if_needed()
        snap("mobile")
        assert not calls
        click("发送给 Iris")
        reply = page.locator(".entry.generated[data-status=succeeded]")
        expect(reply).to_contain_text("本次授权的记忆")
        expect(reply).to_contain_text("每日上限 43 分钟")
        assert len(calls) == 1 and "43 分钟" in str(calls[0]) and "17 分钟" not in str(calls[0])
        assert not reply.locator(".revisitButton,.judgeButton").count()
        page.set_viewport_size(dict(width=1440, height=950))
        click("切换详情")
        budget(25)
        page.reload()
        expect(reply).to_contain_text("引用的记忆已失效")
        expect(reply).not_to_contain_text("每日上限 43 分钟")
        assert len(calls) == 1 and not errors
        browser.close()
    print("OK: explicit memory choice, role switch, revocation, stale history, desktop and mobile")


if __name__ == "__main__":
    main()
