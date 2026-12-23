"""Chrome to local CLI and back, using only a disposable synthetic workspace."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
from argparse import Namespace
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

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
    page.get_by_label("来源格式").select_option("orca")
    page.get_by_label("SOUL.md 中允许迁移的职责").fill("检查前提")
    page.get_by_label("模板 JSON", exact=True).fill(
        json.dumps(dict(id="sample", name="校验员", agent="test"))
    )
    for width in (1440, 320):
        snap(width, f"orca-{width}")
    click("预览档案")
    expect(page.locator(".modal")).to_contain_text("检查前提")
    click("返回修改")
    click("取消")
    page.set_viewport_size(dict(width=1440, height=900))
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

    # Simulate the clipboard event without accessing the user's clipboard.
    def paste(field, value):
        field.evaluate(
            """(e, text) => {
            const clip = new DataTransfer()
            clip.setData("text/plain", text)
            e.dispatchEvent(new ClipboardEvent("paste", {clipboardData:clip, bubbles:true, cancelable:true}))
        }""",
            value,
        )

    raw = "00000000-1111-4222-8333-444444444444"
    requests = []
    page.on("request", lambda r: requests.append(r.post_data or ""))
    member.click()
    click("选择执行方式")
    click("已有助手")
    page.get_by_label("适用项目").select_option(index=1)
    page.get_by_label("助手渠道").select_option("grok")
    bad = page.get_by_label("Grok Bot 编号")
    bad.fill("test-id")
    paste(bad, "d" * 101)
    expect(bad).to_have_value("")
    expect(dialog).to_contain_text("超长编号")
    page.get_by_label("助手渠道").select_option("grok_chat")
    ident = page.get_by_label("粘贴对话 ID", exact=True)
    paste(ident, "display-name")
    expect(dialog).to_contain_text("完整编号")
    paste(ident, raw)
    expect(ident).to_have_value("")
    expect(dialog).to_contain_text("私聊指纹")
    snap(320, "private")
    click("预览绑定")
    expect(dialog).to_contain_text("私聊指纹")
    click("确认绑定")
    expect(dialog).to_have_count(0)
    page.set_viewport_size(dict(width=1440, height=900))
    draft.fill("合成私聊，不得打开应用")
    click("安排任务")
    page.get_by_label("任务成员").select_option("3")
    click("预览派工")
    click("确认保留草稿")
    panel = page.locator(".manualChannel")
    verify = panel.get_by_label("再次粘贴对话 ID")
    paste(verify, raw.replace("1111", "1112"))
    expect(panel).to_contain_text("与绑定的私聊不同")
    expect(panel.get_by_role("button", name="生成一次草稿")).to_be_disabled()
    paste(verify, raw)
    expect(panel).to_contain_text("与已登记私聊一致")
    snap(1440, "private-checked")
    click("生成一次草稿")
    expect(panel).to_contain_text("仅在本机显示")
    expect(panel.get_by_role("button", name="打开", exact=False)).to_have_count(0)
    page.reload()
    expect(panel).to_contain_text("仅在本机显示")
    snap(390, "private-draft")
    assert not any(raw in value or raw.replace("1111", "1112") in value for value in requests)
    assert cmd(3, "handoff_list") == []
    click("撤回派工")
    expect(panel).to_have_count(0)
    page.set_viewport_size(dict(width=1440, height=900))
    # A previously configured routine can be prepared here but cannot be called from the page.
    member.click()
    click("选择执行方式")
    click("已有助手")
    page.get_by_label("适用项目").select_option(index=1)
    page.get_by_label("助手渠道").select_option("grok_hook")
    target_input = page.get_by_label("例行任务入口指纹", exact=True)
    paste(target_input, "https://invalid.example/sample")
    expect(target_input).to_have_value("")
    target_input.fill("not-a-digest")
    expect(dialog.get_by_role("button", name="预览绑定")).to_be_disabled()
    target_input.fill("9" * 64)
    click("预览绑定")
    expect(dialog).to_contain_text("入口指纹")
    click("确认绑定")
    expect(dialog).to_have_count(0)
    fixed = "Trial-1234 synthetic test"
    draft.fill(fixed)
    click("安排任务")
    page.get_by_label("任务成员").select_option("3")
    expect(page.get_by_role("button", name="预览派工")).to_be_disabled()
    page.get_by_label("核对已编号的任务原文").check()
    page.get_by_label("原文 SHA-256").fill(hashlib.sha256(fixed.encode()).hexdigest())
    click("预览派工")
    expect(page.locator(".jobText")).to_have_text(fixed)
    expect(page.locator(".jobDialog")).to_contain_text("仍需命令确认")
    click("确认保留草稿")
    expect(panel).to_contain_text("未联系例行任务")
    expect(panel.get_by_role("button")).to_have_count(0)
    assert not any("invalid.example" in value for value in requests)
    assert cmd(3, "handoff_list") == []
    expect(panel.locator("..")).to_contain_text("待本人确认")
    panel.scroll_into_view_if_needed()
    snap(320, "hook")
    page.reload()
    expect(panel).to_contain_text("未联系例行任务")
    snap(1440, "hook-wide")
    click("撤回派工")
    expect(panel).to_have_count(0)
    # Neither operating-system handler is launched. All observations are synthetic.
    for route, label, target in [
        ("muse", "Muse 专属邮箱", "sample" + "@muse.ai"),
        ("grok", "Grok Bot 编号", "demo-bot"),
    ]:
        member.click()
        click("选择执行方式")
        click("已有助手")
        page.get_by_label("适用项目").select_option(index=1)
        page.get_by_label("助手渠道").select_option(route)
        page.get_by_label(label).fill(target)
        click("预览绑定")
        expect(dialog).to_contain_text(target)
        click("确认绑定")
        expect(dialog).to_have_count(0)
        fixed = "Case-4142 逐字核对 + ? # % " + route
        draft.fill(fixed)
        click("安排任务")
        page.get_by_label("任务成员").select_option("3")
        page.get_by_label("核对已编号的任务原文").check()
        expect(page.get_by_label("任务成员")).to_be_disabled()
        expect(page.get_by_text("要求单行 JSON 对象", exact=False)).to_have_count(0)
        key = page.get_by_label("原文 SHA-256")
        key.fill("0" * 64)
        click("预览派工")
        expect(page.locator(".jobDialog [role=alert]")).to_contain_text("SHA-256")
        key.fill(hashlib.sha256(fixed.encode()).hexdigest())
        expect(page.locator(".jobDialog [role=alert]")).to_have_count(0)
        snap(320, "wire-edit-" + route)
        assert page.locator(".wirePin").evaluate("""e => {
            const [label, body] = e.querySelectorAll("label");
            const hint = body.querySelector("small").getBoundingClientRect();
            return label.getBoundingClientRect().bottom <= body.getBoundingClientRect().top &&
              hint.bottom <= e.getBoundingClientRect().bottom + 1;
        }""")
        click("预览派工")
        expect(page.locator(".jobText")).to_have_text(fixed)
        expect(page.locator(".wireHash")).to_contain_text("原文已核对")
        snap(390, "wire-preview-" + route)
        snap(1440, "wire-wide-" + route)
        click("返回修改")
        click("取消")
        expect(draft).to_have_value(fixed)
        draft.fill("合成渠道测试 " + route)
        click("安排任务")
        page.get_by_label("任务成员").select_option("3")
        click("预览派工")
        expect(page.locator(".jobText")).to_contain_text("Nivri-")
        expect(page.locator(".jobText")).not_to_contain_text("不应发送")
        click("确认保留草稿")
        click("生成一次草稿")
        panel = page.locator(".manualChannel")
        expect(panel).to_contain_text(target)
        expect(panel).to_contain_text("共享上下文" if route == "muse" else "超额设置")
        expect(panel.get_by_role("button", name="打开", exact=False)).to_be_disabled()
        assert cmd(3, "handoff_list") == []
        if route == "muse":
            page.locator(".thread").evaluate("e=>e.scrollTop=e.scrollHeight")
            snap(390, "muse")
            click("撤回派工")
            expect(panel).to_have_count(0)
            page.set_viewport_size(dict(width=1440, height=900))
            continue
        page.reload()
        expect(panel.locator(".channelText")).to_contain_text("合成渠道测试 grok")
        panel.locator("summary").click()
        page.locator(".thread").evaluate("e=>e.scrollTop=e.scrollHeight")
        snap(1440, "grok")
        attempts = []

        def interrupt(req):
            msg = req.request.post_data_json if req.request.method == "POST" else {}
            if not msg or msg.get("op") not in ("channel_check", "channel_record"):
                req.continue_()
                return
            stage = (msg["op"], msg["phase"])
            attempts.append(stage)
            if stage == ("channel_record", "ack") and attempts.count(stage) == 1:
                req.abort("failed")
                return
            if stage == ("channel_record", "running"):
                response = req.fetch()
                assert response.ok
                req.abort("failed")
                return
            if stage == ("channel_check", "done") and attempts.count(stage) == 1:
                req.abort("failed")
                return
            req.continue_()

        page.route("**/api/personal", interrupt)
        for step, (field, title, result) in enumerate(
            [
                ("受理凭据编号", "登记受理", "已登记受理"),
                ("运行凭据编号", "登记运行", "已登记运行"),
                ("回信凭据编号", "登记原始回信", "已答复，待独立复核"),
            ]
        ):
            if not panel.locator("details[open]").count():
                panel.locator("summary").click()
            panel.get_by_label(field).fill(f"synthetic-{step}")
            if step == 2:
                panel.get_by_label("原始回信").fill("合成回信，需独立复核。")
                panel.get_by_label("原始回信").scroll_into_view_if_needed()
                page.set_viewport_size(dict(width=320, height=760))
                page.locator(".thread").evaluate("e=>e.scrollTop=e.scrollHeight")
                snap(320, "grok-small")
            panel.get_by_label("我已核对", exact=False).check()
            save = panel.get_by_role("button", name=title, exact=True)
            if step == 0:
                panel.get_by_role("button", name="先检查登记条件", exact=True).click()
                expect(panel).to_contain_text("本次检查没有写入")
                assert attempts == [("channel_check", "ack")]
                save.click()
                expect(panel).to_contain_text("本次检查没有写入")
                assert attempts == [
                    ("channel_check", "ack"),
                    ("channel_record", "ack"),
                    ("channel_check", "ack"),
                ]
            save.click()
            if step == 2:
                expect(panel).to_contain_text("登记状态待查")
                expect(save).to_be_disabled()
                expect(panel.get_by_label(field)).to_have_value("synthetic-2")
                snap(320, "readback")
                panel.get_by_role("button", name="只查本机记录", exact=True).click()
            expect(page.locator(".jobState").filter(has_text=result)).to_have_count(1)
            if step != 2:
                expect(panel).to_contain_text("已从本机读回记录")
        page.unroute("**/api/personal", interrupt)
        assert [p for op, p in attempts if op == "channel_record"] == ["ack", "ack", "running", "done"]
        assert [p for op, p in attempts if op == "channel_check"] == [
            "ack",
            "ack",
            "ack",
            "running",
            "done",
            "done",
        ]
        page.set_viewport_size(dict(width=1440, height=900))
        expect(panel).to_have_count(0)
        external = page.locator(".handoff").filter(has_text="已答复，待独立复核")
        external.locator(".jobLog summary").click()
        expect(external).to_contain_text("人工登记")
        expect(external).not_to_contain_text("Orca 会话已匹配")
        expect(external).not_to_contain_text("Orca 回执记录已匹配")
        external.get_by_role("button", name="撤回派工").click()
        expect(external).to_have_count(0)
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


def project_delivery(page, url, tmp):
    """Carry a synthetic candidate through the normal owner and reviewer forms."""
    folder = Path(tmp)
    job = "e" * 32
    lane = folder / "work" / job / "team"
    lane.mkdir(parents=True)
    files = {}
    for part, name in (("patch", "local.diff"), ("wheel", "example.whl"), ("original", "prior.whl")):
        data = part.encode()
        (lane / name).write_bytes(data)
        files[part] = [name, hashlib.sha256(data).hexdigest()]
    with database(folder / "personal.sqlite3") as s:
        setup(s, ["负责人", "实施成员", "复核成员"], "检查合成候选")
        p = s.put(
            "project",
            "sample",
            owner=1,
            stage=4,
            contributors=[],
            mode="collab",
            title="验收样例",
            version="1",
            goal="核对交付文件",
            proof="合成记录",
        )
        s.put(
            "work_order",
            job,
            project="sample",
            version=p["id"],
            budget=1,
            lanes=["team"],
            scope=dict(project="offline-example", version="1", sha256=files["original"][1]),
            members=[
                dict(
                    number=2,
                    name="实施成员",
                    role="lead",
                    target=dict(model="sample"),
                    selection="default",
                )
            ],
        )
        s.put("work_event", job, lane="team", order=[0], votes={}, replies=[], options=[])
        s.put(
            "work_event",
            job,
            lane="team",
            index=0,
            passed=True,
            suite="通过",
            files=files,
            dependency="example",
            seconds=2.1,
            baseline={"public": {"modules": 4}},
            edited={"public": {"modules": 2}},
            rollback={"public": {"modules": 4}},
        )
        s.put("work_state", job, state="done", elapsed=2.8)
    page.set_viewport_size(dict(width=1440, height=880))
    page.goto(url + "?space=personal")
    page.locator(".rail button").filter(has_text="验收样例").first.click()
    page.locator(".workopen").click()
    run = page.locator(".projectwork .run")
    run.locator("summary").first.click()
    for width in (1440, 390):
        page.set_viewport_size(dict(width=width, height=880))
        expect(run).to_contain_text("可提交复核")
        assert page.locator(".projectwork").evaluate("el=>el.scrollWidth<=el.clientWidth")
        if out := os.getenv("NIVRI_SCREENSHOTS"):
            page.screenshot(path=str(Path(out) / f"work-review-{width}.png"))
    run.get_by_role("button", name="提交候选复核").click()
    dialog = page.locator(".modal")
    expect(dialog).to_contain_text("example.whl")

    def save():
        fields = dialog.locator("input,textarea")
        for i in range(fields.count()):
            if not fields.nth(i).input_value():
                fields.nth(i).fill("合成检查 " + str(i))
        dialog.get_by_role("button", name="保存记录", exact=True).click()
        expect(dialog).to_be_hidden()

    save()
    page.get_by_title("查看项目阶段", exact=True).click()
    expect(dialog).to_contain_text("实施成员")
    expect(dialog).to_contain_text(files["wheel"][1])
    assert not dialog.get_by_role("button", name="进入交付").count()
    dialog.get_by_role("button", name="独立复核", exact=True).click()
    reviewer = dialog.locator("select").first
    expect(reviewer.locator("option")).to_have_count(2)
    reviewer.select_option("3")
    dialog.locator("select").last.select_option("pass")
    save()
    page.get_by_title("查看项目阶段", exact=True).click()
    dialog.get_by_role("button", name="进入交付").click()
    save()
    page.locator(".workopen").click()
    expect(run).to_contain_text("已交付")
    with database(folder / "personal.sqlite3") as s:
        assert s.last("project", "sample")["stage"] == 6
        assert s.last("review", "sample")["role"] == 3


def project_study(page, url, tmp):
    """A fresh synthetic table via normal project controls. Do not contact any provider."""
    with database(Path(tmp) / "personal.sqlite3") as s:
        setup(s, ["采集", "复核", "分析"], "本机研究")
        execute(
            s,
            dict(
                op="project",
                role=1,
                key="observations",
                title="传感器读数核对",
                goal="查找异常观测",
                version="1",
            ),
        )
    page.set_viewport_size(dict(width=1440, height=880))
    page.goto(url + "?space=personal")
    page.locator(".rail button").filter(has_text="传感器读数核对").first.click()
    data = ["通道甲,通道乙,合计"]
    for i in range(24):
        x, y = (i * i + 13 * i) % 163, (i * 51 + 12) % 137
        data.append(f"{x},{y},{x + y + 7}")
    page.get_by_label("类型", exact=True).select_option("evidence")
    editor = page.locator(".composer textarea")
    editor.fill("保留我的草稿")
    editor.evaluate("""box => {
      const clipboardData = new DataTransfer();
      clipboardData.setData("text/plain", "9".repeat(1001));
      if (box.dispatchEvent(new ClipboardEvent("paste", {clipboardData, bubbles:true, cancelable:true})))
          throw Error("Expected oversized paste to be stopped");
    }""")
    expect(editor).to_have_value("保留我的草稿")
    editor.fill("\n".join(data))
    page.get_by_role("button", name="保存到项目", exact=True).click()
    study = page.locator(".study")
    expect(study).to_contain_text("留出检验 6 行")
    expect(page.get_by_text("已保存至个人工作区", exact=True)).to_be_hidden()
    for width in (1440, 390):
        page.set_viewport_size(dict(width=width, height=880))
        expect(study).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if out := os.getenv("NIVRI_SCREENSHOTS"):
            page.screenshot(path=str(Path(out) / f"study-{width}.png"))
    with page.expect_download() as download:
        study.get_by_text("下载检查工具").click()
    assert download.value.suggested_filename == "check.py"
    updated = [data[0]]
    for row in data[1:]:
        a, b, _ = map(int, row.split(","))
        updated.append(f"{a + 200},{b},{a + 200 + b + 14}")
    editor.fill("\n".join(updated))
    page.get_by_role("button", name="保存到项目", exact=True).click()
    expect(study).to_contain_text("原方法错 6 行")
    previous = page.locator(".previousTable pre")
    expect(previous).to_be_hidden()
    study.get_by_text("回看上批数据").click()
    expect(previous).to_be_visible()
    expect(previous).to_contain_text(data[-1])
    page.locator(".previousTable summary").click()
    study.get_by_text("起草独立核对待办").click()
    expect(editor).to_have_value(re.compile("请独立检查证据.*"))
    assert page.get_by_label("关联成员", exact=True).input_value() != "1"
    assert "合计" not in editor.input_value() and "14" not in editor.input_value().split("]")[-1]
    study.get_by_text("查看方法沿革与独立检查", exact=True).click()
    study.locator("summary").filter(has_text="原始表格").click()
    study.get_by_text("暂停此方法").click()
    expect(study).to_contain_text("已暂停检查")
    expect(study.get_by_text("下载检查工具")).to_have_count(0)
    study.get_by_text("恢复本项目试算").click()
    expect(study.get_by_text("下载检查工具")).to_be_visible()
    with database(Path(tmp) / "personal.sqlite3") as s:
        assert not any(x["note_type"] == "request" for x in s.get("note", "observations"))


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
            with (
                tempfile.TemporaryDirectory() as delivery,
                patch.dict(os.environ, NIVRI_PUBLIC_POOL=delivery),
                workbench(args, port, model, home=delivery) as handover,
            ):
                project_delivery(page, handover, delivery)
                project_study(page, handover, delivery)
            assert not errors and not calls
            print("Profile, import, CLI pickup, review and revocation OK at 1440 / 390 / 320")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
