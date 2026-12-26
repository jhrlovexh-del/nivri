"""Synthetic local participant and browser. Never invokes an external agent."""

import os
import tempfile
from argparse import Namespace
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright

from nivri.connect import agent
from nivri.store import database, encode


def seed_rule(db, project, author, reviewer, spec):
    """Five local round trips, including two forecasts before a signed decision."""
    from nivri.owner import OwnerChanges

    owner = OwnerChanges()
    with database(db) as s:

        def submit(change, role, text, result):
            permit = owner.action(s, "demo", dict(op="owner_preview", change=change))["permit"]
            job = owner.action(s, "demo", dict(op="owner_confirm", change=change, permit=permit))["id"]
            packet = agent(s, role, dict(op="handoff_claim", job=job))
            assert "自查假设" not in packet["message"]
            cmd = dict(op="handoff_reply", job=job, claim=packet["claim"], text=text, result=result)
            if result != "done":
                cmd["counterexample"] = "重查原始记录"
            agent(s, role, cmd)
            return job

        for area, (a, b, total) in zip(
            "甲乙丙丁戊", [(2, 3, 5), (4, 7, 11), (6, 9, 14), (12, 7, 19), (7, 8, 16)], strict=True
        ):
            change = dict(
                op="handoff_draft",
                key=project["key"],
                expected=project["id"],
                role=author,
                message=area + "区数据",
                memory_ids=[],
                json_object=True,
                json_fields=spec,
            )
            key = submit(change, author, encode(dict(sent=a, queued=b, all=total)), "done")
            result = "pass" if a + b == total else "fail"
            check = submit(
                dict(op="handoff_review", job=key, reviewer=reviewer), reviewer, "逐项重算", result
            )
            if result == "pass":
                owner.action(s, "demo", dict(op="handoff_accept", job=check))


def reply(db, role, review=False, with_budget=False, *, example=False, answer=None):
    with database(db) as s:
        [job] = agent(s, role, {"op": "handoff_list"})
        assert job["review"] == review
        packet = agent(s, role, dict(op="handoff_claim", job=job["job"]))
        assert ("43 分钟" in packet["message"]) == ((not review and not example) or with_budget)
        cmd = dict(
            op="handoff_reply",
            job=job["job"],
            claim=packet["claim"],
            text="已核对原题" if review else answer or "计划用 17 分钟，先检查实验条件",
            result="pass" if review else "done",
        )
        if review:
            cmd.update(counterexample="缺少场地对照时暂缓")
            if with_budget:
                cmd.update(planned_minutes=17)
        once = agent(s, role, cmd)
        assert agent(s, role, cmd) == {"id": once["id"], "duplicate": True}


def exercise(page, url, db):
    page.goto(url + "?space=demo")
    draft = page.get_by_label("项目记录", exact=True)
    draft.wait_for()

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def size(width):
        page.set_viewport_size(dict(width=width, height=900 if width > 600 else 760))

    def snap(name):
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for el in page.locator(".jobDialog[open],.handoff,.jobText").all():
            assert el.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        if out := os.getenv("NIVRI_SCREENSHOTS"):
            page.screenshot(path=str(Path(out) / ("handoff-" + name + ".png")))

    click("切换详情")
    click("设置每日可用时间")
    dialog = page.get_by_role("dialog", name="每日可用时间")
    minutes = dialog.get_by_label("每天可用的分钟数")
    minutes.fill("43")
    for width in (1440, 390, 320):
        size(width)
        click("先算一算当天安排")
        line = dialog.get_by_label("同一天的起止时刻")
        expect(line).to_have_value("")
        line.fill("08:10—08:50\n08:50—09:00\n11:00—11:05")
        click("核算时段")
        expect(dialog).to_contain_text("合计 55 分钟")
        expect(dialog).to_contain_text("最长连续 50 分钟")
        expect(minutes).to_have_value("43")
        assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        calculate = dialog.get_by_role("button", name="核算时段")
        calculate.hover()
        assert calculate.evaluate("e=>getComputedStyle(e).color!==getComputedStyle(e).backgroundColor")
        snap(f"clock-{width}")
        line.fill("08:10—08:50\n08:40—09:00")
        expect(dialog).not_to_contain_text("合计 55 分钟")
        click("核算时段")
        expect(dialog.get_by_role("alert")).to_contain_text("重叠")
        click("收起时段核算")
        expect(line).to_have_count(0)
    size(1440)
    dialog.get_by_role("button", name="关闭", exact=True).click()
    for value in (17, 43):
        click("设置每日可用时间")
        dialog = page.get_by_role("dialog", name="每日可用时间")
        dialog.get_by_label("本人原句").fill("本次只适用于合成项目。")
        dialog.get_by_label("每天可用的分钟数").fill(str(value))
        click("预览变更")
        page.get_by_role("dialog", name="核对个人记忆").get_by_role("checkbox").check()
        click("确认保存")
        expect(page.get_by_role("dialog")).to_have_count(0)
    click("切换详情")
    page.get_by_label("类型", exact=True).select_option("request")
    owner = int(page.get_by_label("关联成员", exact=True).input_value())
    draft.fill("按本项目最新时间安排一轮验证。")
    click("保存到项目")
    dialog = page.get_by_role("dialog", name="核对派工")
    click("准备派工")
    click("预览派工")
    expect(dialog.locator(".jobText")).not_to_contain_text("43 分钟")
    click("关闭派工")
    with database(db) as s:
        assert not agent(s, owner, {"op": "handoff_list"})
    click("准备派工")
    click("选择本次参考记忆")
    dialog.locator(".memoryOption").filter(has_text="43 分钟").get_by_role("checkbox").check()
    click("预览派工")
    expect(dialog.locator(".jobText")).to_contain_text("43 分钟")
    expect(dialog.locator(".jobText")).not_to_contain_text("17 分钟")
    snap("preview")
    size(390)
    snap("mobile")
    click("确认开放领取")
    box = page.locator(".handoff")
    expect(box).to_contain_text("待领取")
    click("撤回派工")
    expect(box).to_contain_text("已撤回")
    click("重新派工")
    click("选择本次参考记忆")
    dialog.locator(".memoryOption").filter(has_text="43 分钟").get_by_role("checkbox").check()
    click("预览派工")
    click("确认开放领取")
    expect(box).to_contain_text("待领取")
    reply(db, owner)
    click("刷新进度")
    click("选择复核人")
    reviewer = dialog.get_by_label("复核人", exact=True)
    assert str(owner) not in reviewer.locator("option").evaluate_all("a=>a.map(x=>x.value)")
    click("根据已有回执建议复核人和疑点")
    suggestion = dialog.get_by_role("button", name="选用 ")
    expect(suggestion).to_have_count(1)
    expect(reviewer).to_have_value("0")
    size(1280)
    snap("review-advice")
    size(320)
    snap("review-advice-narrow")
    suggestion.click()
    n = int(reviewer.input_value())
    assert n and n != owner
    click("预览派工")
    expect(dialog.locator(".jobText")).not_to_contain_text("43 分钟")
    expect(dialog.locator(".jobText")).to_contain_text("先检查实验条件")
    size(320)
    snap("review")
    click("确认开放领取")
    expect(box).to_contain_text("待领取")
    reply(db, n, True)
    click("刷新进度")
    expect(box).to_contain_text("预算待核实")
    expect(page.get_by_role("button", name="本人验收并完成待办")).to_have_count(0)
    click("补充复核")
    reviewer.select_option(str(n))
    dialog.get_by_role("checkbox", name="本次另选项目时间上限").check()
    click("预览派工")
    expect(dialog.locator(".jobText")).to_contain_text("43 分钟")
    snap("independent")
    click("确认开放领取")
    expect(box).to_contain_text("待领取")
    reply(db, n, True, True)
    click("刷新进度")
    expect(box).to_contain_text("复核人标注的数值符合预算")
    # A later unclaimed task must not displace the decision already waiting on the owner.
    with database(db) as s:
        from nivri.owner import OwnerChanges

        owner_gate = OwnerChanges()
        project = s.last("project", s.last("handoff", None)["project"])
        change = dict(
            op="handoff_draft",
            key=project["key"],
            expected=project["id"],
            role=owner,
            message="后来的例行测量",
            memory_ids=[],
        )
        preview = owner_gate.action(s, "demo", dict(op="owner_preview", change=change))
        later = owner_gate.action(
            s, "demo", dict(op="owner_confirm", change=change, permit=preview["permit"])
        )
    page.reload()
    resume = page.locator(".resumeTask")
    expect(resume).to_contain_text("按本项目最新时间安排一轮验证")
    expect(resume).to_contain_text("等你验收")
    resume.click()
    expect(page.get_by_role("button", name="本人验收并完成待办")).to_be_in_viewport()
    click("展开侧栏")
    page.locator(".rail").get_by_text("收件箱", exact=False).first.click()
    page.locator(".todo").filter(has_text="等你验收").first.click()
    click("前往原派工 · 等你验收")
    expect(page.get_by_role("button", name="本人验收并完成待办")).to_be_in_viewport()
    with database(db) as s:
        owner_gate.action(s, "demo", dict(op="handoff_stop", job=later["id"]))
    page.reload()
    box = page.locator(".handoff").first
    click("本人验收并完成待办")
    expect(box).to_contain_text("本人已验收")
    page.reload()
    expect(box).to_contain_text("缺少场地对照")
    draft.fill("需要保留的内容")
    click("带入新草稿")
    expect(box.get_by_role("alert")).to_contain_text("先保存")
    expect(draft).to_have_value("需要保留的内容")
    draft.fill("")
    click("带入新草稿")
    expect(draft).to_have_value("计划用 17 分钟，先检查实验条件")
    size(1440)
    box.scroll_into_view_if_needed()
    snap("accepted")
    with database(db) as s:
        # This manual reply has no linked Orca request. An orphaned proof must
        # invalidate even a later review, while retaining the original history.
        source = next(
            j for j in s.get("handoff") if not j["parent"] and s.last("handoff_reply", str(j["id"]))
        )
        s.put("handoff_transport", str(source["id"]), request="orphaned")
    page.reload()
    expect(box).to_contain_text("来源待核对")
    expect(box).to_contain_text("请勿重发")
    for name in ("带入新草稿", "重新派工", "本人验收并完成待办"):
        expect(box.get_by_role("button", name=name)).to_have_count(0)
    for width in (1440, 390, 320):
        size(width)
        box.scroll_into_view_if_needed()
        snap(f"disputed-{width}")

    # A second request includes an example, not a selected memory. A literal reply
    # stays visible with its location, and still needs an independent reviewer.
    size(1440)
    page.get_by_label("类型", exact=True).select_option("request")
    page.get_by_label("关联成员", exact=True).select_option(str(owner))
    draft.fill("给出实际计划。\n示例为「计划用 17 分钟，先检查实验条件」。")
    click("保存到项目")
    click("准备派工")
    click("预览派工")
    click("确认开放领取")
    fresh = page.locator(".handoff").filter(has_text="待领取")
    expect(fresh).to_have_count(1)
    reply(db, owner, example=True)
    click("刷新进度")
    notice = page.get_by_text("整条答复已出现在原任务第 2 行", exact=False)
    expect(notice).to_have_count(1)
    for width in (1440, 390, 320):
        size(width)
        notice.scroll_into_view_if_needed()
        expect(notice).to_be_visible()
        snap(f"literal-{width}")

    size(1440)
    page.get_by_label("类型", exact=True).select_option("request")
    page.get_by_label("关联成员", exact=True).select_option(str(owner))
    draft.fill("安排实地验证。必须包含：计划、地点")
    click("保存到项目")
    click("准备派工")
    click("预览派工")
    click("确认开放领取")
    expect(fresh).to_have_count(1)
    reply(db, owner, example=True, answer="计划先检查实验条件。")
    click("刷新进度")
    gap = page.locator(".handoff").filter(has_text="未找到「地点」的完整答复")
    expect(gap).to_contain_text("地点")
    gap.get_by_role("button", name="选择复核人").click()
    reviewer.select_option(str(n))
    click("预览派工")
    expect(dialog.locator(".jobText")).to_contain_text("条目名「答复中的连续原文」")
    click("确认开放领取")
    expect(fresh).to_have_count(1)
    reply(db, n, review=True, example=True)
    click("刷新进度")
    expect(gap).to_contain_text("暂不能验收或复用")
    expect(gap.get_by_role("button", name="本人验收并完成待办")).to_have_count(0)
    for width in (1440, 390, 320):
        size(width)
        gap.scroll_into_view_if_needed()
        expect(gap.get_by_role("button", name="补充复核")).to_be_visible()
        snap(f"unresolved-{width}")

    size(1440)
    spec = "sent:int,queued:int,all:int"
    seed_rule(db, project, owner, n, spec)
    page.reload()
    page.get_by_label("类型", exact=True).select_option("request")
    page.get_by_label("关联成员", exact=True).select_option(str(owner))
    draft.fill("新增区域汇总")
    click("保存到项目")
    click("准备派工")
    dialog.get_by_role("checkbox", name="要求单行 JSON 对象").check()
    dialog.get_by_label("约定字段和类型").fill(spec)
    click("预览派工")
    rule = dialog.get_by_role("region", name="团队自查")
    wording = "all = queued + sent"
    expect(rule).to_contain_text(wording)
    expect(dialog.locator(".jobText")).not_to_contain_text(wording)
    rule.get_by_text("查看来源与适用条件").click()
    for width in (1440, 390, 320):
        size(width)
        rule.scroll_into_view_if_needed()
        snap(f"method-{width}")
    click("加入自查并重新预览")
    expect(dialog.locator(".jobText")).to_contain_text(wording)
    click("移除自查并重新预览")
    expect(dialog.locator(".jobText")).not_to_contain_text(wording)
    click("加入自查并重新预览")
    expect(dialog.locator(".jobText")).to_contain_text(wording)
    snap("method-opted")
    click("确认开放领取")
    active = page.locator(".handoff").filter(has_text="已随任务附加")
    active.get_by_text("团队自查 · 已随任务附加").click()
    for width in (1440, 390, 320):
        size(width)
        active.scroll_into_view_if_needed()
        snap(f"method-active-{width}")
    active.get_by_role("button", name="暂停这条自查").click()
    with database(db) as s:
        ready = s.last("handoff", None)
    paused = (
        page.locator(".handoff").filter(has_text="团队自查 · 已暂停").filter(has_text="重新派工").first
    )
    expect(paused).to_be_visible()
    with database(db) as s:
        assert ready["id"] not in {j["job"] for j in agent(s, owner, dict(op="handoff_list"))}


def main():
    args = Namespace(server=None, dist=ROOT / "ui/dist")
    with (
        tempfile.TemporaryDirectory() as tmp,
        backend(args) as (port, model, calls),
        workbench(args, port, model, home=tmp) as url,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport=dict(width=1440, height=900), reduced_motion="reduce")
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            exercise(page, url, Path(tmp) / "demo.sqlite3")
            assert not errors and not calls
            print("Local handoff, withdrawal, independent review and reuse OK at 1440 / 390 / 320")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
