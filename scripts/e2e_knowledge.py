"""Synthetic project claims across two isolated workbench and browser sessions."""

import os
import tempfile
from argparse import Namespace
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright

from nivri.owner import OwnerChanges
from nivri.service import execute
from nivri.store import database


def use_claim(home, *, assign=False):
    with database(Path(home) / "demo.sqlite3") as s:
        [fact] = [row for row in s.get("remember") if row.get("key") == "迁移试验"]
        project = fact["project"]
        execute(
            s,
            dict(
                op="reuse",
                role=fact["role"],
                key=fact["key"],
                project=project,
                entry=fact["id"],
                version=fact["version"],
                target="未公开用途",
                proof="另存的依据",
            ),
        )
        if assign:
            change = dict(
                op="handoff_draft",
                key=project,
                expected=s.last("project", project)["id"],
                role=fact["role"],
                memory_ids=[fact["id"]],
                message="单独保存的任务正文",
            )
            gate = OwnerChanges()
            permit = gate.action(s, "demo", dict(op="owner_preview", change=change))["permit"]
            gate.action(s, "demo", dict(op="owner_confirm", change=change, permit=permit))


def retire_rival(home):
    with database(Path(home) / "demo.sqlite3") as s:
        current = s.last("remember", "迁移试验")
        fields = (
            "key",
            "project",
            "project_version",
            "evidence_ids",
            "scope",
            "role",
            "layer",
            "confidence",
            "version",
            "limitation",
            "recheck",
        )
        archived = execute(
            s,
            dict(
                op="remember",
                intent="confirmed",
                fact="历史结论原文",
                days=1,
                source="旧说明",
                **{k: current[k] for k in fields if k != "key"},
                key="旧说明",
            ),
        )
        execute(
            s,
            dict(
                op="reuse",
                role=current["role"],
                key="旧说明",
                project=current["project"],
                entry=archived["id"],
                version=current["version"],
                target="历史用途原文",
                proof="原始使用凭据",
            ),
        )
        execute(
            s,
            dict(
                op="retire", key="旧说明", role=current["role"], replaces=archived["id"], why="已更新"
            ),
        )
        rival = execute(
            s,
            dict(
                op="remember",
                intent="confirmed",
                fact="另一结论",
                days=1,
                source="异议",
                **{k: current[k] for k in fields},
            ),
        )
        execute(
            s,
            dict(
                op="retire",
                key=current["key"],
                role=current["role"],
                replaces=rival["id"],
                why="停止使用",
            ),
        )


def session(pw, home, create):
    args = Namespace(server=None, dist=ROOT / "ui" / "dist")
    with backend(args) as (port, model, calls), workbench(args, port, model, home=home) as url:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(
            viewport=dict(width=1440 if create else 390, height=930), reduced_motion="reduce"
        )
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(url + "?space=demo")
        page.wait_for_selector(".thread")
        draft = page.get_by_label("项目记录", exact=True)
        draft.fill("保留这份草稿")
        original = page.locator(".entry.evidence").filter(has_text="71 次").first
        card = page.locator(".evi.chosen")
        dialog = page.get_by_role("dialog")

        def click(name):
            page.get_by_role("button", name=name, exact=True).first.click()

        def snapshot(name):
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if os.getenv("NIVRI_SCREENSHOTS"):
                page.screenshot(
                    path=str(Path(os.environ["NIVRI_SCREENSHOTS"]) / ("knowledge-" + name + ".png"))
                )

        def write_claim(new):
            if new:
                dialog.get_by_label("修订原因").fill("已排除重复")
            else:
                dialog.get_by_label("记录名称").fill("迁移试验")
            for title, value in (
                ("内容", "正确 63 次" if new else "正确 71 次"),
                ("来源", "人工复点"),
                ("来源版本", "v2" if new else "v1"),
                ("结论边界", "只限本次样本"),
                ("复查条件", "更换设备"),
                ("几天后复查", "12"),
            ):
                dialog.get_by_label(title, exact=True).fill(value)
            dialog.get_by_label("可信程度").select_option("medium")
            click("确认替换" if new else "确认记录")
            expect(dialog).to_have_count(0)

        original.locator(".ticket").click()
        if create:
            click("记录结论")
            write_claim(False)
            expect(card.locator(".claimLink")).to_contain_text("有效")
            card.locator(".claimLink").click()
            expect(dialog).to_contain_text("正确 71 次")
            snapshot("desktop")
            dialog.get_by_role("button", name="关闭", exact=True).click()
            use_claim(home, assign=True)
            click("撤回证据")
            dialog.get_by_label("撤回原因").fill("检查变动")
            click("预览变更")
            expect(dialog.get_by_role("region", name="关联使用")).to_contain_text("待领取")
            snapshot("scope-1440")
            click("取消")
            expect(card.locator(".claimLink")).to_contain_text("有效")
        else:
            expect(card.locator(".claimLink")).to_contain_text("有效")
            for attempt in ("cancel", "changed", "confirm"):
                click("撤回证据")
                dialog.get_by_label("撤回原因").fill("有重复行")
                click("预览变更")
                expect(dialog).to_contain_text("M")
                expect(dialog.get_by_role("button", name="确认撤回")).to_be_disabled()
                uses = dialog.get_by_role("region", name="关联使用")
                expect(uses).to_contain_text("复用 #")
                expect(uses).to_contain_text("派工 #")
                expect(uses).to_contain_text("待领取")
                expect(uses).not_to_contain_text("未公开用途")
                expect(uses).not_to_contain_text("单独保存的任务正文")
                if attempt == "cancel":
                    snapshot("phone")
                    for width in (320, 390):
                        page.set_viewport_size(dict(width=width, height=840))
                        expect(uses).to_be_visible()
                        assert dialog.evaluate("e => e.scrollWidth <= e.clientWidth + 1")
                        snapshot(f"scope-{width}")
                    click("取消")
                    expect(card.locator(".claimLink")).to_contain_text("有效")
                elif attempt == "changed":
                    use_claim(home)
                    use_claim(home)
                    dialog.get_by_role("checkbox").check()
                    click("确认撤回")
                    expect(dialog.get_by_role("alert")).to_contain_text("重新核对")
                    expect(dialog.get_by_role("button", name="确认撤回")).to_be_disabled()
                    click("取消")
                    expect(card.locator(".claimLink")).to_contain_text("有效")
                else:
                    expect(uses).to_contain_text("关联使用 · 4 条")
                    uses.locator("summary").click()
                    expect(uses.locator("li:visible")).to_have_count(4)
                    dialog.get_by_role("checkbox").check()
                    click("确认撤回")
            expect(card.locator(".claimLink")).to_contain_text("待复查")
            expect(card).to_contain_text("已撤回")
            expect(card.get_by_text("更正证据")).to_have_count(0)
            snapshot("withdrawn")
            card.get_by_text("回到原文").click()
            expect(draft).to_have_value("保留这份草稿")
            click("问成员")
            expect(dialog.locator(".modelSources label")).to_have_count(0)
            click("返回编辑")
            # A fresh source does not restore the old conclusion automatically.
            draft.fill("重新计数得到 63 次。")
            page.get_by_label("类型", exact=True).select_option("evidence")
            click("保存到项目")
            expect(draft).to_have_value("")
            original.locator(".ticket").click()
            expect(card.locator(".claimLink")).to_contain_text("待复查")
            card.locator(".claimLink").click()
            expect(dialog).to_contain_text("已失效")
            button = dialog.locator("button").filter(has_text="复核").first
            assert button.evaluate("b=>b.offsetHeight<45 && b.scrollWidth<=b.clientWidth+1")
            button.click()
            write_claim(True)
            expect(card.locator(".claimLink")).to_contain_text("已停用")
            current = page.locator(".evi.evidence").filter(has_text="重新计数得到")
            expect(current.locator(".claimLink")).to_contain_text("有效")
            current.locator(".claimLink").click()
            expect(dialog).to_contain_text("正确 63 次")
            page.set_viewport_size(dict(width=320, height=750))
            snapshot("compact")
            retire_rival(home)
            page.reload()
            page.locator(".entry.evidence").filter(has_text="重新计数得到").first.locator(
                ".ticket"
            ).click()
            links = current.locator(".claimLink")
            expect(links).to_have_count(3)
            expect(links.filter(has_text="已停用")).to_have_count(2)
            click("撤回证据")
            dialog.get_by_label("撤回原因").fill("复查旧说明")
            click("预览变更")
            uses = dialog.get_by_role("region", name="关联使用")
            expect(uses).to_contain_text("（已归档）")
            for hidden in ("历史结论原文", "历史用途原文", "原始使用凭据"):
                expect(dialog).not_to_contain_text(hidden)
            for width in (320, 390, 1440):
                page.set_viewport_size(dict(width=width, height=840))
                assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
            click("取消")
            page.set_viewport_size(dict(width=320, height=840))
            page.reload()
            page.locator(".entry.evidence").filter(has_text="重新计数得到").first.locator(
                ".ticket"
            ).click()
            links.filter(has_text="待复查").click()
            expect(dialog).to_contain_text("旧派工不会恢复")
            for width in (320, 1440):
                page.set_viewport_size(dict(width=width, height=840))
                expect(dialog).to_contain_text("需重新核实")
                assert dialog.evaluate("e => e.scrollWidth <= e.clientWidth + 1")
                snapshot(f"conflict-{width}")
            # A matching version label does not make the old material current again.
            with database(Path(home) / "demo.sqlite3") as s:
                for version in ("v2", "v1"):
                    execute(
                        s,
                        dict(
                            op="advance",
                            key="field",
                            role=4,
                            expected=s.last("project", "field")["id"],
                            stage=0,
                            version=version,
                            reason="new sample",
                            proof="recount",
                        ),
                    )
            for width in (1440, 390, 320):
                page.set_viewport_size(dict(width=width, height=840))
                page.reload()
                source = page.locator(".entry.evidence").filter(has_text="重新计数得到").first
                expect(source).to_contain_text("仅供追溯")
                source.locator(".ticket").click()
                expect(current).to_contain_text("旧版证据")
                expect(current.locator(".reviseButton, .claimActions")).to_have_count(0)
                snapshot(f"old-source-{width}")
                links.filter(has_text="待复查").click()
                expect(dialog).to_contain_text("请先补录有效证据")
                click("关闭")
                current.get_by_text("回到原文").click()
                draft.fill("请核对本次样本。")
                click("问成员")
                expect(dialog).to_be_visible()
                expect(dialog.locator(".modelSources label")).to_have_count(0)
                click("返回编辑")
        assert not errors and not calls, errors
        browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home, sync_playwright() as pw:
        session(pw, home, True)
        session(pw, home, False)
    print("Claim review, withdrawal and replacement passed. No inference.")
