"""Chrome to local CLI and back, using only a disposable synthetic workspace."""

import json
import os
import subprocess
import tempfile
from argparse import Namespace
from datetime import timedelta
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright

from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.service import execute
from nivri.store import database, utc
from nivri.team import setup


def seed_due_retest(path):
    """Set only the synthetic event clock, leaving the workbench clock unchanged."""
    with database(path, now=utc() - timedelta(days=7, minutes=1)) as s:
        owner = OwnerChanges()

        def action(op, **data):
            return owner.action(s, "personal", dict(op=op, **data))

        def confirm(op, **data):
            change = dict(op=op, **data)
            permit = action("owner_preview", change=change)["permit"]
            return action("owner_confirm", change=change, permit=permit)["id"]

        def reply(role, job, **data):
            packet = agent(s, role, dict(op="handoff_claim", job=job))
            agent(s, role, dict(op="handoff_reply", job=job, claim=packet["claim"], **data))

        pid = s.last("project", "a")["id"]
        budget = confirm(
            "budget", key="a", expected=pid, previous=0, minutes=43, days=7, source="synthetic"
        )
        job = confirm(
            "handoff_draft", key="a", expected=pid, role=1, message="安排练习", memory_ids=[budget]
        )
        reply(1, job, result="done", text="今天练20分钟，再练半个钟头。")
        review = confirm("handoff_review", job=job, reviewer=2, budget_id=budget)
        reply(2, review, result="pass", planned_minutes=20, text="合成复核", counterexample="核对用时")
        first = action("lesson_drill", source=review)["id"]
        action(
            "lesson_answer",
            source=review,
            drill=first,
            assisted=False,
            minutes=s.by_id("lesson_drill", first)["expected"],
        )


def exercise(page, url, tmp):
    def cmd(role, op, **extra):
        exe = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
        p = subprocess.run(
            [str(exe), "-I", "-B", "-X", "utf8", "nivri.py", "agent", str(role)],
            input=json.dumps(dict(op=op, **extra)),
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=True,
            cwd=ROOT,
            env={**os.environ, "NIVRI_HOME": tmp},
            timeout=15,
        )
        return json.loads(p.stdout)

    def respond(role, review=False):
        [job] = cmd(role, "handoff_list")
        packet = cmd(role, "handoff_claim", job=job["job"])
        assert "核对样例" in packet["message"] and "不应发送" not in packet["message"]
        assert job["review"] == review
        result = cmd(
            role,
            "handoff_reply",
            job=job["job"],
            claim=packet["claim"],
            result="pass" if review else "done",
            text="样例一致" if review else "输入相符",
            **({"counterexample": "缺样本时暂缓"} if review else {}),
        )
        assert result["id"] > job["job"]

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def snap(width, tag):
        page.set_viewport_size(dict(width=width, height=900 if width > 600 else 760))
        page.wait_for_timeout(220)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for el in page.locator(".modal,.profileForm,.profileSummary,.jobDialog[open],.handoff").all():
            assert el.evaluate("e=>e.scrollWidth<=e.clientWidth+1"), tag
        if out := os.getenv("NIVRI_SCREENSHOTS"):
            page.screenshot(path=str(Path(out) / ("profile-" + tag + ".png")))

    with database(Path(tmp) / "personal.sqlite3") as s:
        setup(s, ["作者", "校对"], "不应发送")
        execute(s, dict(op="project", key="a", role=1, title="本地样例", goal="不应发送", version="v1"))
    page.goto(url + "?space=personal")
    draft = page.get_by_label("项目记录", exact=True)
    draft.wait_for()
    click("添加成员")
    click("导入模板")
    click("填入示例")
    click("预览档案")
    dialog = page.locator(".modal")
    expect(dialog).to_contain_text("未绑定")
    snap(1440, "import")
    snap(320, "import-small")
    click("返回修改")
    click("取消")
    expect(page.locator(".member")).to_have_count(2)
    page.set_viewport_size(dict(width=1440, height=900))
    click("添加成员")
    click("导入模板")
    click("填入示例")
    click("预览档案")
    click("确认创建")
    member = page.locator(".member").nth(2)
    member.click()
    expect(dialog).to_contain_text("未绑定")
    click("选择执行方式")
    click("预览通用模板")
    box = page.get_by_label("通用模板 JSON")
    raw = box.input_value()
    assert box.is_editable() is False
    assert "不应发送" not in raw and "本地样例" not in raw and "binding" not in raw
    link = page.get_by_role("link", name="保存通用模板")
    with page.expect_download() as download:
        link.click()
    assert json.loads(download.value.path().read_text(encoding="utf-8")) == json.loads(raw)
    for width, tag in [(1440, "portable"), (320, "portable-small")]:
        page.set_viewport_size(dict(width=width, height=760 if width == 320 else 900))
        link.scroll_into_view_if_needed()
        snap(width, tag)
    click("收起模板")
    page.set_viewport_size(dict(width=1440, height=900))
    page.get_by_label("适用项目").select_option(index=1)
    click("本机领取")
    click("预览绑定")
    expect(dialog).to_contain_text("本地样例")
    snap(390, "binding")
    click("确认绑定")
    expect(dialog).to_have_count(0)
    draft.fill("核对样例")
    click("安排任务")
    page.get_by_label("任务成员").select_option("3")
    click("预览派工")
    expect(page.locator(".jobText")).to_have_text("核对样例")
    snap(320, "dispatch")
    click("确认开放领取")
    box = page.locator(".handoff")
    expect(box).to_contain_text("待领取")
    page.set_viewport_size(dict(width=1440, height=900))
    member.click()
    click("选择执行方式")
    click("本机模型")
    page.get_by_label("适用项目").select_option(index=1)
    click("预览绑定")
    expect(dialog).to_contain_text("换绑后失效的任务")
    expect(dialog).to_contain_text("待领取")
    expect(dialog).not_to_contain_text("核对样例")
    snap(1440, "pending")
    snap(320, "pending-small")
    respond(3)
    click("确认绑定")
    expect(dialog.get_by_role("alert")).to_contain_text("重新核对")
    click("预览绑定")
    expect(dialog).to_contain_text("已提交")
    click("取消")
    click("刷新进度")
    click("选择复核人")
    page.get_by_label("复核人", exact=True).select_option("2")
    click("预览派工")
    click("确认开放领取")
    expect(box).to_contain_text("待领取")
    respond(2, True)
    click("刷新进度")
    click("本人验收并完成待办")
    expect(box).to_contain_text("本人已验收")
    snap(1440, "accepted")
    member.click()
    expect(dialog).to_contain_text("已收件")
    click("选择执行方式")
    click("解除绑定")
    click("预览解绑")
    click("确认解绑")
    expect(dialog).to_have_count(0)
    page.reload()
    expect(box).to_contain_text("曾由本人验收")
    expect(box.get_by_role("button", name="带入新草稿")).to_have_count(0)
    member.click()
    expect(dialog).to_contain_text("未绑定")
    click("选择执行方式")
    click("已有助手")
    page.get_by_label("适用项目").select_option(index=1)
    page.get_by_label("Orca 接收人编号").fill("synthetic")
    click("预览绑定")
    expect(dialog).to_contain_text("未核实")
    snap(390, "external")
    click("取消")
    assert cmd(3, "handoff_list") == []
    page.set_viewport_size(dict(width=1440, height=900))
    click("添加成员")
    click("导入模板")
    click("填入示例")
    click("预览档案")
    expect(dialog).to_contain_text("重名")
    expect(dialog.get_by_role("button", name="确认创建")).to_be_disabled()
    click("取消")
    member.click()
    click("选择执行方式")
    click("本机模型")
    page.get_by_label("适用项目").select_option(index=1)
    click("预览绑定")
    expect(dialog).to_contain_text("127.0.0.1")
    click("确认绑定")
    expect(dialog).to_have_count(0)
    draft.fill("仅检查预览")
    click("问成员")
    page.get_by_label("回答成员").select_option("3")
    page.get_by_role("button", name="发送给 样例核验员").wait_for()
    page.locator("dialog summary").first.click()
    expect(page.locator("dialog .wire")).to_contain_text("只使用本次所选材料")
    click("返回编辑")
    seed_due_retest(Path(tmp) / "personal.sqlite3")
    page.reload()
    panel = page.locator(".keepLesson").filter(has_text="独立练习")
    expect(panel).to_contain_text("可复测")
    panel.locator("summary").click()
    click("换题再测")
    expect(panel.get_by_label("我的答案（分钟）")).to_be_visible()
    page.set_viewport_size(dict(width=320, height=760))
    panel.get_by_label("我的答案（分钟）").scroll_into_view_if_needed()
    page.locator(".thread").evaluate("e=>e.scrollTop=e.scrollHeight")
    snap(320, "retest")


def race_servers(client, first, second):
    """Two independent workbench processes and two separate confirmation stores."""

    def action(url, op, status=200, **kwargs):
        token = client.get(url + "api/personal").json()["token"]
        res = client.post(
            url + "api/personal",
            headers={"origin": url.rstrip("/"), "x-nivri": token},
            data=dict(op=op, **kwargs),
        )
        assert res.status == status, (op, res.status)
        return res.json().get("result")

    ch = dict(op="profile_create", lens=3, name="并发样例")
    permit = action(first, "owner_preview", change=ch)["permit"]
    member = action(first, "owner_confirm", change=ch, permit=permit)
    p = client.get(first + "api/personal").json()["state"]["projects"][0]
    target = dict(
        op="binding",
        role=member["role"],
        expected=member["id"],
        mode="adapter",
        key=p["key"],
        project_id=p["id"],
    )
    other = dict(target, mode="model")
    a = action(first, "owner_preview", change=target)
    b = action(second, "owner_preview", change=other)
    action(first, "owner_confirm", change=target, permit=a["permit"])
    action(second, "owner_confirm", 422, change=other, permit=b["permit"])
    after = client.get(second + "api/personal").json()["state"]["members"][-1]
    assert after["binding"]["mode"] == "adapter"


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
        page.set_default_timeout(6000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            exercise(page, url, tmp)
            with workbench(args, port, model, home=tmp) as other:
                race_servers(page.request, url, other)
            assert not errors and not calls
            print("Profile, import, CLI pickup, review and revocation OK at 1440 / 390 / 320")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
