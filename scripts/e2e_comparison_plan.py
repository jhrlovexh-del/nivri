"""Preregister from an empty personal shelf. Never start a project or a model."""

import tempfile
from argparse import Namespace
from pathlib import Path

from e2e_model import ROOT, workbench
from e2e_outcomes import snapshots
from playwright.sync_api import expect, sync_playwright

from nivri.portable import snapshot
from nivri.store import database
from nivri.team import setup


def run(home):
    path = home / "personal.sqlite3"
    with database(path) as s:
        setup(s, ["甲", "乙", "丙"])
        seats = [s.last("member", str(i))["id"] for i in (1, 3)]
    opts = Namespace(dist=ROOT / "ui/dist")
    with workbench(opts, 18686, "unused", home=str(home)) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(reduced_motion="reduce", viewport=dict(width=1440, height=940))
        page.set_default_timeout(18000)
        ops, errors = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: ops.append(r.post_data_json["op"]) if r.method == "POST" else None)
        page.goto(url + "?space=personal")
        page.get_by_role("button", name="交付记录", exact=True).click()
        page.get_by_role("button", name="配对核对", exact=True).click()
        panel = page.get_by_role("region", name="配对核对")
        expect(panel).to_contain_text("暂无比较批次")
        panel.get_by_role("button", name="事前登记批次").click()
        editor = page.get_by_role("region", name="核对登记内容")
        preview = editor.get_by_role("button", name="预览并核对")
        dialog = page.get_by_role("dialog", name="核对事前登记")
        save = dialog.get_by_role("button", name="确认登记批次")

        def control(name):
            return editor.locator(f'[name="{name}"]')

        def case(i, name, a, b):
            row = editor.locator(".ocPlanPair").nth(i)
            for key, value in zip(
                ("material", "baseline_key", "candidate_key"), (name, a, b), strict=True
            ):
                row.locator(f'[name="{key}"]').fill(value)

        snapshots(page, editor, "register")
        for key, value in dict(
            key="训练比较",
            family="计算",
            difficulty="常规",
            baseline="手算",
            candidate="团队",
            test="独立复算",
            stop="超时",
            minutes=60,
            cap_cents=200,
            currency="CNY",
            floor=90,
            observe_seconds=20,
            cheap_method="手算",
            cheap_quality=91,
            cheap_cents=100,
            cheap_minutes=30,
        ).items():
            control(key).fill(str(value))
        control("owner").select_option("1")
        control("reviewer").select_option("1")
        control("valuation").select_option("unpriced")
        control("cheap_feasible").check()
        case(0, "第一份", "A1", "B1")
        case(1, "应移除", "无效甲", "无效乙")
        editor.get_by_role("button", name="添加一对").click()
        expect(editor).to_contain_text("奇数对")
        case(2, "第二份", "A2", "B2")
        editor.get_by_role("button", name="删除第 2 对").click()
        expect(control("material").nth(1)).to_have_value("第二份")
        preview.click()
        expect(editor.get_by_role("alert")).to_contain_text("必须不同")
        control("reviewer").select_option("3")
        control("floor").fill("92")
        preview.click()
        expect(editor.get_by_role("alert")).to_contain_text("替代方法的预计质量")
        control("floor").fill("90")
        preview.click()
        expect(dialog).to_contain_text("不能事后补价")
        dialog.get_by_role("button", name="返回修改").click()
        with snapshot(path) as s:
            assert not list(s.get("outcome_plan"))
        control("valuation").select_option("priced")
        control("hourly_cents").fill("3600")
        control("source").fill("工时口径甲")
        control("candidate_key").nth(1).fill("Ａ１")
        preview.click()
        expect(editor.get_by_role("alert")).to_contain_text("第 2 对")
        control("candidate_key").nth(1).fill("B2")
        preview.click()
        expect(dialog).to_contain_text("通常 A1 → 候选 B1")
        expect(dialog).to_contain_text("候选 B2 → 通常 A2")
        expect(dialog).to_contain_text("工时口径甲")
        expect(dialog).not_to_contain_text("应移除")
        expect(save).to_be_disabled()
        snapshots(page, dialog, "preregister")
        dialog.get_by_role("checkbox").check()
        save.click()
        expect(panel).to_contain_text("已登记批次 #")
        report = panel.get_by_role("article", name="整批核对结果")
        expect(report).to_contain_text("整批净收益 未知")
        expect(report).to_contain_text("按每小时 3600 分")
        expect(report).to_contain_text("缺 4 份")
        snapshots(page, panel, "registered")
        with snapshot(path) as s:
            (plan,) = s.get("outcome_plan")
            assert plan["seats"] == seats
            assert plan["controls"]["cases"] == [
                dict(material="第一份", baseline="A1", candidate="B1"),
                dict(material="第二份", baseline="A2", candidate="B2"),
            ]
            assert plan["controls"]["valuation"] == {"hourly_cents": 3600, "source": "工时口径甲"}
            assert not any(
                next(s.get(k), None)
                for k in ("project", "opportunity_plan", "mission", "outcome_receipt")
            )
        expect(panel.get_by_role("combobox", name="选择批次")).to_have_value(str(plan["id"]))
        assert ops.count("owner_confirm") == ops.count("owner_cancel") == 1
        assert not set(ops) - {
            "delivery_list",
            "delivery_comparisons",
            "delivery_comparison",
            "owner_preview",
            "owner_cancel",
            "owner_confirm",
        }, ops
        assert not errors, errors
        browser.close()
    print("Preregistration: edit, stable pairs, order, cost basis, seats, no projects or dispatch OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
