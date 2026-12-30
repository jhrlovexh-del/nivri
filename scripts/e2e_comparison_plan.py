"""Register two synthetic pairs, review four projects and reconcile via the personal UI."""

import tempfile
from argparse import Namespace
from pathlib import Path

from comparison_rounds import finish, reconcile, shelf
from e2e_model import ROOT, workbench
from e2e_outcomes import snapshots
from playwright.sync_api import expect, sync_playwright

from nivri.portable import snapshot
from nivri.store import database
from nivri.team import setup


def start_project(page, panel, path, ops, key="A1"):
    first = key == "A1"
    baseline = key.startswith("A")
    title = "第一项复算" if first else "复算 " + key
    panel.get_by_role("button", name="按顺序立项").click()
    form = page.get_by_role("region", name="核对登记内容")
    expect(form).to_contain_text("项目代号 · " + key)
    expect(form).to_contain_text("第一份" if key.endswith("1") else "第二份")
    expect(form).to_contain_text("独立复核人")
    if first:
        expect(form).to_contain_text("另选可行备选")
        snapshots(page, form, "start")
    values = dict(
        title=title,
        proof="评估原件" + key,
        value="复算数据",
        displaced="整理报告",
        why_now="合成交付",
        salvage="留下用例",
        cost="核查一次",
    )
    if baseline:
        values.update(
            choice_method="另购",
            choice_minutes=40,
            choice_quality=92,
            choice_cents=90 if first else 120,
        )
        form.locator('[name="choice_feasible"]').check()
    else:
        expect(form.locator('[name="choice_method"]')).to_have_count(0)
    for k, v in values.items():
        form.locator(f'[name="{k}"]').fill(str(v))
    preview = form.get_by_role("button", name="预览并核对")
    if first:
        preview.click()
        expect(form.get_by_role("alert")).to_contain_text("更便宜")
        form.locator('[name="choice_cents"]').fill("120")
    preview.click()
    modal = page.get_by_role("dialog", name="核对项目立项")
    expect(modal).to_contain_text("最低可行替代")
    expect(modal).to_contain_text("当前方法 · " + ("手算" if baseline else "团队"))
    if baseline:
        expect(modal).to_contain_text("另购")
    expect(modal).to_contain_text("整理报告")
    save = modal.get_by_role("button", name="确认立项")
    expect(save).to_be_disabled()
    if not first:
        modal.get_by_role("checkbox").check()
        save.click()
        page.get_by_role("button", name="打开已立项项目").click()
        expect(page.locator(".tab.sel")).to_contain_text(title)
        return
    snapshots(page, modal, "start-confirm")
    with snapshot(path) as s:
        assert not list(s.get("project"))

    # The commit can succeed even when the first subsequent workspace read fails.
    # Retrying the read must not create another project or open an unrelated tab.
    failed = []

    def fail_refresh(route):
        if route.request.method == "GET" and not failed:
            failed.append(True)
            route.fulfill(status=503, json={"error": "模拟刷新中断"})
        else:
            route.continue_()

    page.route("**/api/personal", fail_refresh)
    modal.get_by_role("checkbox").check()
    save.click()
    result = page.get_by_role("region", name="立项结果")
    expect(result).to_contain_text("已创建并评估项目")
    expect(page.get_by_text("模拟刷新中断", exact=True).first).to_be_visible()
    open_project = result.get_by_role("button", name="打开已立项项目")
    expect(open_project).to_have_count(0)
    result.get_by_role("button", name="刷新工作区").click()
    expect(open_project).to_be_enabled()
    assert failed == [True]
    page.unroute("**/api/personal", fail_refresh)
    snapshots(page, result, "created")
    page.set_viewport_size(dict(width=1440, height=940))
    open_project.click()
    expect(page.locator(".tab.sel")).to_contain_text("第一项复算")
    assert ops.count("owner_confirm") == 2 and ops.count("owner_next_comparison") == 1
    assert not set(ops) - {
        "delivery_list",
        "delivery_comparisons",
        "delivery_comparison",
        "owner_preview",
        "owner_confirm",
        "owner_cancel",
        "owner_next_comparison",
        "mission_status",
    }, ops
    with snapshot(path) as s:
        origin, assessed = s.get("project")
        (opportunity,) = s.get("opportunity_plan")
        assert origin["key"] == "A1" and origin["goal"] == "第一份" and assessed["stage"] == 1
        assert opportunity["proposal"] == assessed["id"] and opportunity["method"] == "手算"
        assert assessed["alternative"] == "另购" and opportunity["choices"][0]["cents"] == 120
        assert not any(next(s.get(k), None) for k in ("mission", "review", "outcome_receipt"))


def run(home):
    path = home / "personal.sqlite3"
    with database(path) as s:
        setup(s, ["甲", "乙", "丙"])
        seats = [s.last("member", str(i))["id"] for i in (1, 2)]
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
            observe_seconds=1,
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
        control("reviewer").select_option("2")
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
        for key in ("A1", "B1", "B2", "A2"):
            if key != "A1":
                panel = shelf(page, plan["id"])
            start_project(page, panel, path, ops, key)
            finish(page, path, key, seats[1])
        reconcile(page, path, plan, ops)
        assert not errors, errors
        browser.close()
        print("Registration, recovery, four reviews and deliveries, net +40 cents, no dispatch OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        run(Path(folder))
