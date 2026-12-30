"""Continue the preregistration scenario using only the owner's controls."""

from time import monotonic

from e2e_outcomes import snapshots
from playwright.sync_api import expect

from nivri.outcome_review import report
from nivri.portable import snapshot


def shelf(page, number):
    page.set_viewport_size(dict(width=1440, height=940))
    page.get_by_role("button", name="交付记录", exact=True).click()
    page.get_by_role("button", name="配对核对", exact=True).click()
    panel = page.get_by_role("region", name="配对核对")
    panel.get_by_role("combobox", name="选择批次").select_option(str(number))
    expect(panel.get_by_role("article", name="整批核对结果")).to_be_visible()
    return panel


def save(dialog):
    dialog.get_by_role("button", name="保存记录", exact=True).click()
    expect(dialog).to_be_hidden()


def finish(page, path, key, seat):
    dialog = page.get_by_role("dialog")
    proof = dialog.get_by_label("可核对的依据或本地记录位置")
    for stage in ("学习", "最小验证", "实现", "独立复核"):
        page.get_by_title("查看项目阶段", exact=True).click()
        dialog.get_by_role("button", name="进入" + stage).click()
        proof.fill(stage + "凭证" + key)
        if stage == "独立复核":
            for label in ("产物版本与位置", "关键假设", "尚未核实", "自检过程与结果", "失败情形"):
                dialog.get_by_label(label, exact=True).fill("合成" + label + key)
        save(dialog)
    page.locator(".rail").get_by_text("收件箱").first.click()
    page.locator(".mailViews button").first.click()
    notice = page.locator(".todo").filter(has_text="待独立复核")
    identity = f"乙 · 成员 #2 · 任职记录 #{seat}"
    expect(notice).to_have_count(1)
    expect(notice).to_contain_text(identity)
    notice.click()
    expect(dialog.get_by_role("button", name="进入交付")).to_have_count(0)
    dialog.get_by_role("button", name="独立复核", exact=True).click()
    expect(dialog).to_contain_text(identity)
    expect(dialog).to_contain_text("质量下限 90 分")
    expect(dialog.get_by_role("combobox")).to_have_count(1)
    dialog.get_by_label("复核的主张").fill("每一行与原表一致")
    dialog.get_by_label("反例", exact=True).fill("换序后逐行重算")
    proof.fill("独立复核原件" + key)
    verdict = dialog.get_by_label("复核结果", exact=True)
    if key == "A1":
        verdict.select_option("unknown")
        expect(dialog).to_contain_text("本轮记为未评分")
        expect(dialog.get_by_label("原件评分")).to_have_count(0)
    verdict.select_option("pass")
    dialog.get_by_label("原件评分").select_option("scored")
    score = dialog.get_by_label("质量分", exact=True)
    dialog.get_by_label("严重错误数").fill("0")
    if key == "A1":
        score.fill("101")
        dialog.get_by_role("button", name="保存记录").click()
        expect(dialog.get_by_role("alert")).to_contain_text("0 至 100")
        with snapshot(path) as s:
            assert not list(s.get("review"))
    score.fill("95")
    if key == "A1":
        expect(dialog.get_by_role("alert")).to_have_count(0)
        snapshots(page, dialog, "score")
        for control in (score, dialog.get_by_label("严重错误数")):
            expect(control).to_be_in_viewport(ratio=1)
            control.click(trial=True)
    save(dialog)
    page.locator(".todo").filter(has_text="复核通过").click()
    grade = "质量 95 分 · 严重错误 0 项"
    expect(dialog).to_contain_text(grade)
    dialog.get_by_role("button", name="进入交付").click()
    expect(dialog).to_contain_text("签收将关联复核 #")
    proof.fill("签收凭证" + key)
    save(dialog)
    if key == "A1":
        page.locator(".mailViews button").last.click()
        page.locator(".todo").filter(has_text="已登记复核").click()
        expect(dialog).to_contain_text(grade)
        expect(dialog).to_contain_text(identity)
        snapshots(page, dialog, "review-history")
        dialog.get_by_role("button", name="关闭").click()
    with snapshot(path) as s:
        (review,) = s.get("review", key)
        assert review["assessment"] == dict(quality=95, severe=0) and review["role"] == 2
        delivered = s.last("project", key)
        assert delivered["stage"] == 6 and delivered["review_id"] == review["id"]


def reconcile(page, path, plan, ops):
    panel = shelf(page, plan["id"])
    result = panel.get_by_role("article", name="整批核对结果")
    expect(result).to_contain_text("缺 4 份")
    rows = result.locator("details.ocPair")
    # The final signed item has a real one-second observation window.
    deadline = monotonic() + 10
    while rows.locator(".ocEntry button").count() != 4:
        assert monotonic() < deadline, result.inner_text()
        page.wait_for_timeout(300)
        panel.get_by_role("button", name="刷新批次").click()
        expect(result).to_be_visible()
    for i, key in enumerate(("A1", "B1", "A2", "B2")):
        row = rows.nth(i // 2)
        row.locator("summary").click()
        name, cost = ("通常", 100) if key.startswith("A") else ("候选", 80)
        row.get_by_role("button", name="登记" + name + "清单").click()
        editor = page.get_by_role("region", name="核对登记内容")
        values = dict(
            timeRef="工时" + key,
            bill="结算" + key,
            lines=f"0 1 {cost} 明细{key}",
            work="整理报告",
            impactRef="后果" + key,
            loss=0,
            cents=cost,
        )
        values.update(dict.fromkeys(("member", "human", "wait", "rework", "maintenance"), "无"))
        for field, value in values.items():
            editor.locator(f'[name="{field}"]').fill(str(value))
        editor.get_by_label("实际后果").select_option("unaffected")
        editor.get_by_role("button", name="预览并核对").click()
        modal = page.get_by_role("dialog", name="核对投入清单")
        modal.get_by_role("checkbox").check()
        modal.get_by_role("button", name="确认记账").click()
        expect(panel).to_contain_text("已追加清单 #")
        expect(result).to_be_visible()
        if i < 3:
            expect(result).to_contain_text("整批净收益 未知")
    expect(result).to_contain_text("整批净收益 +40 分")
    expect(result).to_contain_text("真实效果未知")
    snapshots(page, result, "four-projects")
    assert ops.count("review") == 4 and ops.count("owner_confirm") == 9
    with snapshot(path) as s:
        assert [p["key"] for p in s.get("project") if p["stage"] == 0] == ["A1", "B1", "B2", "A2"]
        assert len(list(s.get("outcome_receipt"))) == 4
        assert not any(
            next(s.get(k), None) for k in ("mission", "run", "handoff", "work_order", "app_open")
        )
        outcome = report(s, dict(op="outcome_review", key=plan["key"], expected=plan["id"]))
        assert outcome["order_verified"] and not outcome["field_evidence"] and not outcome["adopted"]
        assert [p["net_cents"] for p in outcome["net_savings"]["pairs"]] == [20, 20]
        assert outcome["net_savings"]["exact_cents"] == [40, 1]

    # Changing the display name must not change who supplied a signed review.
    page.set_viewport_size(dict(width=1440, height=940))
    page.locator(".member").filter(has_text="乙").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("button", name="修订身份").click()
    dialog.get_by_label("成员名称").fill("新任成员")
    dialog.get_by_label("修订原因").fill("合成换任")
    dialog.get_by_label("本人确认依据").fill("本机样例")
    save(dialog)
    expect(page.locator(".member").filter(has_text="新任成员")).to_have_count(1)
    page.locator(".rail").get_by_text("收件箱").first.click()
    page.locator(".mailViews button").last.click()
    record = page.locator(".todo").filter(has_text="第一项复算 · 复核申请")
    expect(record).to_contain_text("乙 · 成员 #2")
    record.click()
    expect(dialog).to_contain_text("乙 · 成员 #2")
    expect(dialog).not_to_contain_text("新任成员")
    dialog.get_by_role("button", name="查看项目现状").click()
    expect(dialog).to_contain_text("质量 95 分 · 严重错误 0 项")
    expect(dialog).to_contain_text("乙 · 成员 #2")
    expect(dialog).not_to_contain_text("新任成员")
    snapshots(page, dialog, "review-renamed")
