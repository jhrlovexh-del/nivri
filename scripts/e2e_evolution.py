"""A real browser, synthetic receipts and a blank temporary workspace. No provider calls."""

import json
import os
import tempfile
from argparse import Namespace
from datetime import timedelta
from pathlib import Path

from e2e_model import ROOT, backend, workbench
from playwright.sync_api import expect, sync_playwright

from nivri.connect import agent
from nivri.owner import OwnerChanges
from nivri.service import execute
from nivri.store import database, digest


def submit(db, role, *, example=False, review=False, trial=False, citation=False):
    with database(db) as s:
        [row] = agent(s, role, dict(op="handoff_list"))
        packet = agent(s, role, dict(op="handoff_claim", job=row["job"]))
        assert ("本次核对提示" in packet["message"]) == trial
        cmd = dict(op="handoff_reply", claim=packet["claim"], job=row["job"])
        if review:
            cmd.update(
                result="pass",
                text="按采样阶段估计，当天可以完成。" if example else "两段已按同一天合计，预算足够。",
                planned_minutes=25 if example else 37,
                counterexample="如果还要补录一轮，就需要重新计时。",
            )
        else:
            cmd.update(
                result="done",
                text="今天采集 25 分钟，再分析 25 分钟。"
                if example
                else "今天核对 21 分钟，再记录 16 分钟。",
            )
        if citation:
            if review:
                cmd.update(planned_minutes=20, text="核对练习用时")
            else:
                cmd["text"] = (
                    "题面引用：“每半场的比赛用时为45分钟”。\n> The time limit is longer than 20 hours.\n> 60 minutes or more\n> 159Q 7H\n> 10’020 minutes\n> DURATION:PT15M\n电感：7 H。今天练习20分钟。"
                )
        agent(s, role, cmd)


def paired_receipts(s):
    gate = OwnerChanges()
    project = execute(
        s, dict(op="project", key="check", role=1, title="Trial", version="v1", goal="synthetic")
    )

    def confirm(change):
        plan = gate.action(s, "demo", dict(op="owner_preview", change=change))
        return gate.action(s, "demo", dict(op="owner_confirm", change=change, permit=plan["permit"]))[
            "id"
        ]

    def reply(n, job, text, **args):
        packet = agent(s, n, dict(op="handoff_claim", job=job))
        cmd = dict(op="handoff_reply", job=job, claim=packet["claim"], text=text, result="done")
        agent(s, n, cmd | args)

    common = dict(
        key="check", expected=project["id"], json_object=True, json_fields="total:int", memory_ids=[]
    )
    first = confirm(dict(common, op="handoff_draft", role=1, message="source"))
    reply(1, first, '{"total":"3"}')
    base = confirm(dict(common, op="handoff_draft", role=2, message="target"))
    reply(2, base, '{"total":"2"}')
    trial = confirm(dict(common, op="handoff", note=s.by_id("handoff", base)["note"], lesson=first))
    reply(2, trial, '{"total":2}')
    review = confirm(dict(op="handoff_review", job=trial, reviewer=3))
    reply(3, review, "checked", result="pass", counterexample="check duplicates")
    gate.action(s, "demo", dict(op="handoff_accept", job=review))


def exercise(page, url, db):
    page.goto(url + "?space=demo")
    draft = page.get_by_label("项目记录", exact=True)
    draft.wait_for()

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def snap(name):
        page.wait_for_timeout(250)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        for el in page.locator(
            ".jobDialog[open],.handoff,.jobText,.receiptAnalysis,.composer,.controls,.jobSuggestions,"
            ".formatTrace,.fieldContract,.lessonPairs"
        ).all():
            assert el.evaluate("e=>e.scrollWidth<=e.clientWidth+1"), name
        if out := os.getenv("NIVRI_SCREENSHOTS"):
            page.screenshot(path=str(Path(out) / ("evolution-" + name + ".png")))

    def bottom():
        page.locator(".thread").evaluate("e=>e.scrollTop=e.scrollHeight")

    click("切换详情")
    click("设置每日可用时间")
    page.get_by_label("本人原句").fill("仅用于合成试验")
    page.get_by_label("每天可用的分钟数").fill("43")
    click("预览变更")
    page.get_by_role("dialog", name="核对个人记忆").get_by_role("checkbox").check()
    click("确认保存")
    expect(page.get_by_role("dialog")).to_have_count(0)
    click("切换详情")
    dialog = page.get_by_role("dialog", name="核对派工")
    task = "把今天的采样和分析排进可用时间，写清每一段。"
    draft.fill(task)
    snap("workspace")
    click("安排任务")
    expect(dialog.get_by_label("任务与验收要求")).to_have_value(task)
    click("预览派工")
    click("关闭派工")
    expect(draft).to_have_value(task)
    with database(db) as s:
        assert not list(s.get("handoff"))
    for i in range(2):
        if i:
            draft.fill("另排一轮数据核对和记录。")
        click("安排任务")
        owner = int(dialog.get_by_label("任务成员").input_value())
        click("选择本次参考记忆")
        dialog.locator(".memoryOption").filter(has_text="43 分钟").get_by_role("checkbox").check()
        if i:
            option = dialog.locator(".jobSuggestions input")
            expect(option).not_to_be_checked()
            option.check()
            snap("suggestion")
        else:
            snap("compose")
        click("预览派工")
        expect(dialog.locator(".jobText")).to_contain_text("43 分钟")
        if i:
            expect(dialog.locator(".jobText")).to_contain_text("本次核对提示")
            expect(dialog.locator(".jobText")).not_to_contain_text("采样")
        click("确认开放领取")
        jobs = page.locator(".handoff")
        expect(jobs).to_have_count(i + 1)
        box = jobs.last
        expect(box).to_contain_text("待领取")
        expect(draft).to_have_value("")
        submit(db, owner, example=not i, trial=bool(i))
        click("刷新进度")
        box.get_by_role("button", name="选择复核人").click()
        reviewer = dialog.get_by_label("复核人", exact=True)
        reviewer.select_option(index=1)
        n = int(reviewer.input_value())
        dialog.get_by_role("checkbox", name="本次另选项目时间上限").check()
        click("预览派工")
        click("确认开放领取")
        expect(box).to_contain_text("待领取")
        submit(db, n, example=not i, review=True)
        click("刷新进度")
        if not i:
            expect(box).to_contain_text("超出 7 分钟")
            expect(box.get_by_role("button", name="本人验收并完成待办")).to_have_count(0)
            box.locator(".numberDetail summary").click()
            expect(box.locator(".numberDetail")).to_contain_text("25 + 25")
            box.locator(".numberDetail summary").click()
            bottom()
            snap("review")
            box.locator(".keepLesson summary").click()
            click("暂停提示")
            expect(box).to_contain_text("提示已暂停")
            click("恢复试用")
            expect(box).to_contain_text("下次核对")
            click("亲手练一道变式")
            answer = box.get_by_label("我的答案（分钟）")
            expect(answer).to_be_visible()
            box.get_by_label("作答方式").select_option("help")
            answer.fill("1")
            bottom()
            snap("drill")
            click("核对答案")
            expect(box.locator(".miniDrill")).to_contain_text("借助了提示")
            expect(box.locator(".miniDrill")).to_contain_text("独立答对 0")
            box.locator(".keepLesson summary").click()
            for width in (390, 320):
                page.set_viewport_size(dict(width=width, height=844))
                box.locator(".receiptAnalysis").scroll_into_view_if_needed()
                snap("mobile-" + str(width))
            page.set_viewport_size(dict(width=1440, height=960))
        else:
            expect(box).to_contain_text("剩余 6 分钟")
            click("本人验收并完成待办")
            expect(box).to_contain_text("本人已验收")
            box.locator(".keepLesson summary").click()
            expect(box.locator(".lessonScore")).to_contain_text("异题验收 1")
            bottom()
            snap("transfer")
    page.reload()
    page.locator(".resumeTask").click()
    expect(page.locator(".handoff").first).to_be_in_viewport()
    expect(page.locator(".handoff").last).to_contain_text("本人已验收")
    draft.fill(
        "为今天安排练习。\n每半场的比赛用时为45分钟。\nThe time limit is longer than 20 hours.\n🚆 arrival delayed by 60 minutes or more.\nDeparture or arrival delay of 60 minutes or more.\n159Q 7H\n示例 10’020 minutes\nBEGIN:VEVENT\nDURATION:PT15M\nBEGIN:VALARM\nTRIGGER:-PT30M\nREPEAT:2\nDURATION:PT15M\nEND:VALARM\nEND:VEVENT"
    )
    click("安排任务")
    actor = int(dialog.get_by_label("任务成员").input_value())
    click("选择本次参考记忆")
    dialog.locator(".memoryOption").filter(has_text="43 分钟").get_by_role("checkbox").check()
    click("预览派工")
    click("确认开放领取")
    box = page.locator(".handoff").last
    expect(box).to_contain_text("待领取")
    submit(db, actor, citation=True)
    click("刷新进度")
    box.get_by_role("button", name="选择复核人").click()
    reviewer = dialog.get_by_label("复核人", exact=True)
    reviewer.select_option(index=1)
    n = int(reviewer.input_value())
    dialog.get_by_role("checkbox", name="本次另选项目时间上限").check()
    click("预览派工")
    click("确认开放领取")
    expect(box).to_contain_text("待领取")
    submit(db, n, review=True, citation=True)
    click("刷新进度")
    expect(box).to_contain_text("题面引文待核对单位和用途")
    box.locator(".numberDetail summary").click()
    expect(box).to_contain_text("引文见题面第 2 行")
    expect(box).to_contain_text("引文见题面第 3 行")
    expect(box.locator(".numberDetail")).to_contain_text("> The time limit is longer than 20 hours.")
    expect(box).to_contain_text("引文见题面第 6 行。请核对单位")
    expect(box.locator(".numberDetail")).not_to_contain_text("420 分钟")
    group = box.locator(".quoteContext").filter(has_text="10’020 minutes")
    expect(group).to_contain_text("原题第 7 行")
    expect(group.locator("mark")).to_have_text("10’020 minutes")
    calendar = box.locator(".quoteContext").filter(has_text="DURATION:PT15M")
    expect(calendar.locator("mark")).to_have_text("DURATION:PT15M")
    expect(calendar).to_contain_text("VEVENT · 活动时长")
    expect(calendar).to_contain_text("原题第 9 行")
    calendar.get_by_role("button", name="下一处").click()
    expect(calendar).to_contain_text("VALARM · 提醒重复间隔")
    expect(calendar).to_contain_text("原题第 13 行")
    context = box.locator(".quoteContext").filter(has_text="60 minutes or more")
    expect(context).to_contain_text("共 2 处")
    expect(context).to_contain_text("原题第 4 行")
    expect(context.locator("mark")).to_have_text("60 minutes or more")
    expect(context.get_by_role("button", name="上一处")).to_be_disabled()
    context.get_by_role("button", name="下一处").click()
    expect(context).to_contain_text("原题第 5 行")
    expect(context).to_contain_text("Departure or arrival")
    expect(context.get_by_role("button", name="下一处")).to_be_disabled()
    context.get_by_role("button", name="上一处").click()
    expect(context).to_contain_text("🚆 arrival")
    expect(box.locator(".timeMeter")).to_have_count(0)
    for width in (390, 320, 1440):
        page.set_viewport_size(dict(width=width, height=920))
        bottom()
        calendar.scroll_into_view_if_needed()
        expect(calendar).to_contain_text("VALARM · 提醒重复间隔")
        calendar.get_by_role("button", name="上一处").click()
        expect(calendar).to_contain_text("VEVENT · 活动时长")
        calendar.get_by_role("button", name="下一处").click()
        snap("citation-" + str(width))
    draft.fill("从样本中提取总数。")
    click("安排任务")
    actor = int(dialog.get_by_label("任务成员").input_value())
    contract = dialog.get_by_role("checkbox", name="要求单行 JSON 对象")
    expect(contract).not_to_be_checked()
    contract.check()
    fields = dialog.get_by_label("约定字段和类型")
    fields.fill("total:int, total:text")
    click("预览派工")
    expect(dialog.get_by_role("alert")).to_contain_text("不重复")
    fields.fill("total:int")
    expect(dialog.get_by_role("alert")).to_have_count(0)
    for width in (390, 320, 1440):
        page.set_viewport_size(dict(width=width, height=844))
        fields.scroll_into_view_if_needed()
        snap(f"schema-{width}")
    click("预览派工")
    expect(dialog.locator(".jobText")).to_contain_text("单行 JSON 对象")
    expect(dialog.locator(".jobText")).to_contain_text("total:int")
    expect(dialog.locator(".jobText")).to_contain_text("--body-file -")
    click("确认开放领取")
    box = page.locator(".handoff").last
    expect(box).to_contain_text("待领取")
    with database(db) as s:
        [row] = agent(s, actor, dict(op="handoff_list"))
        packet = agent(s, actor, dict(op="handoff_claim", job=row["job"]))
        assert "单行 JSON 对象" in packet["message"]
        agent(
            s,
            actor,
            dict(
                op="handoff_reply",
                job=row["job"],
                claim=packet["claim"],
                text="{total:32}",
                result="done",
            ),
        )
    click("刷新进度")
    expect(box).to_contain_text("回信格式未通过")
    expect(box).to_contain_text("{total:32}")
    box.get_by_role("button", name="重新派工").click()
    expect(contract).to_be_checked()
    expect(fields).to_have_value("total:int")
    expect(dialog.locator(".jobSuggestions")).to_contain_text("双引号")
    dialog.locator(".jobSuggestions input").check()
    click("预览派工")
    click("确认开放领取")
    expect(box).to_contain_text("待领取")
    with database(db) as s:
        [row] = agent(s, actor, dict(op="handoff_list"))
        packet = agent(s, actor, dict(op="handoff_claim", job=row["job"]))
        assert "本次核对提示" in packet["message"]
        key = str(row["job"])
        s.put(
            "handoff_sent",
            key,
            request=digest("synthetic"),
            terminal=digest("local"),
            claim=s.last("handoff_claim", key)["id"],
            request_hash=digest(packet["message"]),
            recipient=digest("recipient"),
            provider=digest("worker"),
            name=digest("fixture"),
        )
    click("刷新进度")
    expect(box).to_contain_text("尚未核实回信")
    expect(box.get_by_role("button", name="重新派工")).to_have_count(0)
    with database(db) as s:
        agent(
            s,
            actor,
            dict(
                op="handoff_reply",
                job=row["job"],
                claim=packet["claim"],
                result="failed",
                text="synthetic worker stopped",
            ),
        )
    click("刷新进度")
    expect(box).to_contain_text("执行失败")
    counted = box.locator(".keepLesson").filter(has_text="回信未满足")
    counted.locator("summary").click()
    expect(counted.locator(".lessonScore")).to_contain_text("已试 1 次")
    expect(counted.locator(".lessonScore")).to_contain_text("执行失败 1")
    expect(counted.locator(".lessonScore")).to_contain_text("方法未通过 0")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=880))
        counted.locator(".lessonScore").scroll_into_view_if_needed()
        snap("attempt-" + str(width))
    page.set_viewport_size(dict(width=1440, height=950))
    counted.locator("summary").click()
    box.get_by_role("button", name="重新派工").click()
    dialog.locator(".jobSuggestions input").check()
    click("预览派工")
    click("确认开放领取")
    expect(box).to_contain_text("待领取")
    with database(db) as s:
        [row] = agent(s, actor, dict(op="handoff_list"))
        packet = agent(s, actor, dict(op="handoff_claim", job=row["job"]))
        agent(
            s,
            actor,
            dict(
                op="handoff_reply",
                job=row["job"],
                claim=packet["claim"],
                text='{"total":"32"}',
                result="done",
            ),
        )
    click("刷新进度")
    expect(box).to_contain_text("字段 total 不符合 int")
    expect(box).to_contain_text("回信字段未通过")
    expect(box).not_to_contain_text("尚未核实回信")
    expect(box.get_by_role("button", name="选择复核人")).to_have_count(0)
    box.locator(".formatTrace summary").click()
    expect(box.locator(".formatTrace")).to_contain_text("JSON 格式通过 · 字段不符")
    method = box.locator(".keepLesson").filter(has_text="回信未满足")
    method.locator("summary").click()
    expect(method).to_contain_text("已暂停推荐")
    expect(method.locator(".lessonPairs")).to_contain_text("未通过")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=844))
        box.locator(".formatTrace").scroll_into_view_if_needed()
        snap(f"fields-{width}")
    box.get_by_role("button", name="重新派工").click()
    expect(dialog.locator(".jobSuggestions")).to_contain_text("字段不符合约定")
    contract.uncheck()
    expect(fields).to_have_count(0)
    expect(dialog.locator(".jobSuggestions")).to_have_count(0)
    click("关闭派工")
    with database(db) as s:
        before = len(list(s.get("handoff")))
        for step in range(5):
            execute(
                s,
                dict(
                    op="skill",
                    role=actor,
                    key="sample-check",
                    version="test",
                    proof="synthetic",
                    stage=step,
                    method="check",
                    procedure="parse",
                    limits="json",
                    tool="nivri.output.inspect_reply",
                    tests="test",
                    passed=True,
                    rollback="manual",
                    receipts=[dict(task=t, evidence=t, real=True, passed=True) for t in ["a", "b"]],
                ),
            )
        s.put(
            "skill",
            "old-claim",
            stage=4,
            role=actor,
            proof="synthetic",
            version="test",
            receipts=[dict(task="A", evidence="T1"), dict(task="Ａ", evidence="T2")],
        )
    page.set_viewport_size(dict(width=1440, height=925))
    page.reload()
    page.locator(".rail").get_by_text("技能", exact=True).click()
    legacy = page.locator(".card").filter(has_text="old-claim")
    expect(legacy).to_contain_text("第 1 与第 2 条的任务编号重复")
    expect(legacy).not_to_contain_text("证据编号重复")
    card = page.locator(".card").filter(has_text="申报 S4").filter(has_text="sample-check")
    expect(card).to_contain_text("尚无可复核")
    expect(card).not_to_contain_text("请复核这份申报")
    card.get_by_role("button", name="固定反例").click()
    card.get_by_role("button", name="运行本机对照").click()
    expect(card).to_contain_text("程序核验 S3")
    expect(card).to_contain_text("真实任务原件尚未核实")
    expect(card.locator(".trialResult")).to_contain_text("待独立复核")
    card.locator(".trialResult summary").click()
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=925))
        card.locator(".trialResult").scroll_into_view_if_needed()
        snap("bench-" + str(width))
        legacy.scroll_into_view_if_needed()
        snap("claims-" + str(width))
    with database(db) as s:
        assert len(list(s.get("handoff"))) == before and not list(s.get("adoption"))
        paired_receipts(s)
    page.set_viewport_size(dict(width=1440, height=925))
    page.reload()
    page.locator(".rail").get_by_text("实验室", exact=True).click()
    click("新建对照")
    comparison = page.get_by_role("dialog", name="评估新工具")
    comparison.get_by_label("成员", exact=True).select_option(index=1)
    comparison.get_by_label("风险检查").select_option("true")
    for field, value in {
        "记录名称": "sort-pairs",
        "候选方法": "sort -V",
        "现有方法": "sort",
        "来源": "PyPA",
        "固定样本": "three pairs",
        "对照指标": "order",
        "样本数": "3",
        "原耗时（毫秒）": "20",
        "新耗时（毫秒）": "10",
        "原错误数": "1",
        "新错误数": "1",
        "原错项序号（选填）": "1",
        "新错项序号（选填）": "2",
        "风险": "order",
        "回退方式": "restore",
    }.items():
        comparison.get_by_label(field, exact=True).fill(value)
    click("保存记录")
    shifted = page.locator(".card").filter(has_text="sort-pairs")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=925))
        expect(shifted).to_contain_text("不建议采用")
        expect(shifted).to_contain_text("新增错项 2")
        shifted.scroll_into_view_if_needed()
        snap(f"shifted-{width}")
    page.set_viewport_size(dict(width=1440, height=925))
    # A local report stays a preview until confirmed. It cannot change a skill or send tasks.
    from nivri.relations import summarize

    def sample(method, ns):
        return dict(
            method=method,
            total_ns=ns,
            start_io_ns=0,
            load_ns=0,
            prepare_ns=0,
            execute_ns=ns,
            verify_ns=0,
            program="a" * 64,
            answer="b" * 64,
            quality=dict(state="pending", checked=5, false_positive=[], missed=[]),
        )

    pairs = [
        dict(first=k, baseline=sample("baseline", 100000000), candidate=sample("candidate", 200000000))
        for k in ("baseline", "candidate", "candidate", "baseline")
    ]
    report = dict(
        version=1,
        task="pilot",
        revision="d" * 40,
        frozen="c" * 64,
        questions=5,
        positives=4,
        pairs=pairs,
        summary=summarize(pairs),
    )
    with database(db) as s:
        handoffs_before = len(list(s.get("handoff")))
    lab = page.locator(".discovery")
    local_check = lab.get_by_text("核对两份文件的内容", exact=True)
    local_check.click()
    original = lab.get_by_label("选择原文件", exact=True)
    copy = lab.get_by_label("选择待核文件", exact=True)

    def binary(name, buf):
        return dict(name=name, mimeType="application/octet-stream", buffer=buf)

    raw = b"a" * (1024 * 1024) + b"ab"
    original.set_input_files(binary("file.bin", raw))
    copy.set_input_files(binary("file.bin", raw[:-1] + b"c"))
    expect(lab).to_contain_text("同名，内容不同。首个差异在第 1048578 字节")
    copy.set_input_files(binary("different.bin", raw))
    expect(lab).to_contain_text("名称不同，内容逐字节一致")
    copy.set_input_files(binary("file.bin", b"xy"))
    expect(lab).to_contain_text("1048578 和 2 字节")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=900))
        original.scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        snap("file-check-" + str(width))
    lab.get_by_role("button", name="清除本次选择").click()
    expect(original).to_have_value("")
    expect(copy).to_have_value("")
    for field in (original, copy):
        field.set_input_files(binary("zero.bin", b""))
    expect(lab).to_contain_text("内容逐字节一致。共 0 字节")
    local_check.click()
    expect(original).to_have_value("")
    expect(copy).to_have_value("")
    page.set_viewport_size(dict(width=1440, height=925))
    lab.get_by_text("核对工程实验", exact=True).click()
    file = lab.get_by_label("选择本机报告")
    extraction = dict(import_digest="1" * 64, edge_digest="2" * 64)
    import_report = dict(
        report,
        task="imports",
        version=2,
        implementation="3" * 64,
        extraction=extraction,
        pairs=[
            dict(
                first=p["first"],
                baseline=dict(p["baseline"], scan_mode="walk", **extraction),
                candidate=dict(p["candidate"], scan_mode="derived", **extraction),
            )
            for p in pairs
        ],
    )
    file.set_input_files(
        dict(
            name="imports.json", mimeType="application/json", buffer=json.dumps(import_report).encode()
        )
    )
    expect(lab).to_contain_text("导入位置与依赖边摘要一致")
    lab.get_by_text("逐对耗时差与来源", exact=True).click()
    expect(lab).to_contain_text("导入与位置")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=900))
        assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.set_viewport_size(dict(width=1440, height=925))
    lab.get_by_text("逐对耗时差与来源", exact=True).click()
    file.set_input_files(
        dict(name="sample.json", mimeType="application/json", buffer=json.dumps(report).encode())
    )
    expect(lab).to_contain_text("停止试用")
    with database(db) as s:
        assert not list(s.get("probe_report"))
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=900))
        lab.scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        snap("discovery-" + str(width))
    lab.get_by_text("逐对耗时差与来源").click()
    expect(lab).to_contain_text("启动含输入输出")
    lab.get_by_role("button", name="只保留核对摘要").click()
    expect(lab).to_contain_text("未启用候选方法")
    with database(db) as s:
        assert len(list(s.get("probe_report"))) == 1 and not list(s.get("adoption"))
        assert len(list(s.get("handoff"))) == handoffs_before
    page.set_viewport_size(dict(width=1440, height=925))
    # A hypothetical early regression and later improvements. Do not award credit.
    with database(db) as s:
        for k, duration in enumerate([200000000, 50000000, 50000000], 1):
            observations = [
                dict(
                    first=first,
                    baseline=sample("baseline", 100000000),
                    candidate=sample("candidate", duration),
                )
                for first in ("baseline", "candidate", "candidate", "baseline")
            ]
            source = dict(
                report,
                task="integration",
                revision=str(k) * 40,
                implementation="f" * 64,
                frozen=str(k) * 64,
                pairs=observations,
                summary=summarize(observations),
            )
            execute(s, dict(op="keep_report", report=source))
    page.reload()
    page.locator(".rail").get_by_text("实验室", exact=True).click()
    lab.get_by_text("核对工程实验", exact=True).click()
    note = lab.locator(".budgetInfo").filter(has_text="最近两批均有节省")
    expect(note).to_contain_text("继续用原方法")
    expect(note).to_contain_text("本批却有节省")
    note.locator("summary").click()
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=900))
        note.scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        snap("forecast-" + str(width))
    with database(db) as s:
        assert len(list(s.get("handoff"))) == handoffs_before and not list(s.get("adoption"))
    page.set_viewport_size(dict(width=1440, height=925))
    click("核对复用成本")
    for i, value in enumerate(["8", "5", "4", "1", "0", "example", "only field checks"]):
        page.locator(".modal input,.modal textarea").nth(i).fill(value)
    expect(page.get_by_label("样本数", exact=True)).to_have_count(0)
    page.get_by_label("原方法错误数", exact=True).fill("3")
    page.get_by_label("复用后错误数", exact=True).fill("2")
    page.get_by_label("样本数", exact=True).fill("7")
    click("保存记录")
    expect(page.get_by_role("alert")).to_contain_text("两份错项序号")
    page.get_by_label("原错项序号（选填）", exact=True).fill("5，6，7")
    page.get_by_label("新错项序号（选填）", exact=True).fill("3,4")
    click("保存记录")
    cost = page.locator(".examReserve").filter(has_text="跨成员复用")
    expect(cost).to_contain_text("合计多用 1 分钟")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=890))
        expect(cost).to_contain_text("复用后新增错项 3、4")
        cost.scroll_into_view_if_needed()
        snap("cost-" + str(width))
    with database(db) as s:
        # Simulate an older backup with two observations sharing one locator.
        s.put("reuse_cost", "980", context="older", proof="ｅxample")
    page.set_viewport_size(dict(width=1440, height=925))
    page.reload()
    page.locator(".rail").get_by_text("实验室", exact=True).click()
    expect(cost).to_contain_text("暂不计算节省时间")
    expect(cost).not_to_contain_text("合计多用")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=890))
        cost.scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        snap("cost-dispute-" + str(width))
    with database(db) as s:
        s.put("reuse_cost", "981", context="older", proof="capture-52")
        s.put("reuse_cost", "982", context="older", proof="capture‑52")
    page.set_viewport_size(dict(width=1440, height=920))
    page.reload()
    page.locator(".rail").get_by_text("实验室", exact=True).click()
    # A full unit can be missing while the integer quotient still looks plausible.
    counts = page.locator(".quantityLab")
    counts.locator("summary").click()
    counts.get_by_label("材料编号").fill("5")
    field = counts.locator("textarea")
    field.fill("9 3 3 3\n8 2 4 4\n5 2 2 -\n7 4 1 -")
    counts.get_by_text("推导并找反例", exact=True).click()
    expect(counts).to_contain_text("A=1、B=2")
    counts.get_by_label("材料编号").fill("5")
    field.fill("10 3\n11 3\n12 3\n15 3")
    counts.get_by_text("封存这批预测", exact=True).click()
    expect(counts.get_by_role("alert")).to_contain_text("重复")
    counts.get_by_label("材料编号").fill("6")
    counts.get_by_text("封存这批预测", exact=True).click()
    expect(counts).to_contain_text("预测已封存")
    expect(counts).not_to_contain_text("整除")
    page.reload()
    page.locator(".rail").get_by_text("实验室", exact=True).click()
    counts.locator("summary").click()
    expect(counts).to_contain_text("预测已封存")
    field.fill("10 3 3 -\n11 3 3 -\n12 3 - -\n15 3 5 5")
    counts.get_by_label("独立核验依据").select_option("reader")
    counts.get_by_text("比较独立读数", exact=True).click()
    expect(counts).to_contain_text("发现反例，已停用")
    expect(counts).to_contain_text("新增 1 行")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=900))
        counts.locator("summary").scroll_into_view_if_needed()
        assert counts.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert counts.locator("p").first.bounding_box()["width"] >= min(width * 0.52, 250)
        snap(f"quantity-{width}")
    page.set_viewport_size(dict(width=1440, height=920))
    counts.get_by_label("按以下 A / B").fill("5 5 5 5")
    counts.get_by_text("用失败记录重推", exact=True).click()
    expect(counts).to_contain_text("几种解释都符合")
    counts.get_by_text("停止本次实验", exact=True).click()
    expect(counts).to_contain_text("已停止，沿用原法")
    counts.get_by_label("材料编号").fill("7")
    field.fill("12 3 4 4 4\n11 3 4 3 -\n13 3 4 4 -\n9 3 4 3 -\n20 5 4 4 4\n15 5 4 3 -\n16 5 4 3 -")
    counts.get_by_text("推导并找反例", exact=True).click()
    expect(counts).to_contain_text("A=4、B=2、C=1")
    field.fill("4 2 1 2 -")
    counts.get_by_text("补上判别结果", exact=True).click()
    expect(counts).to_contain_text("方法已固定")
    counts.get_by_text("停止本次实验", exact=True).click()
    expect(counts).to_contain_text("已停止，沿用原法")
    # Keep the old unit grammar. A genuine zero is an explicit opt-in for measurements.
    counts.get_by_label("材料编号").fill("81")
    field.fill("10 0 10 10\n15 4 15 11\n8 3 8 5")
    counts.get_by_text("推导并找反例", exact=True).click()
    expect(counts.get_by_role("alert")).to_contain_text("大于零")
    counts.get_by_role("checkbox", name="使用计量模式", exact=False).check()
    counts.get_by_text("推导并找反例", exact=True).click()
    expect(counts).to_contain_text("方法已固定")
    counts.get_by_label("材料编号").fill("82")
    field.fill("0 0\n30 2\n9 0\n7 4\n17 15")
    counts.get_by_text("封存这批预测", exact=True).click()
    # (7, 4) was seen in the earlier unit experiment, even before the mode change.
    expect(counts.get_by_role("alert")).to_contain_text("重复")
    field.fill("0 0\n30 2\n9 0\n26 4\n17 15")
    counts.get_by_text("封存这批预测", exact=True).click()
    expect(counts).to_contain_text("预测已封存")
    page.reload()
    page.locator(".rail").get_by_text("实验室", exact=True).click()
    counts.locator("summary").click()
    expect(counts).to_contain_text("计量模式")
    expect(counts).not_to_contain_text("A - B")
    field.fill("0 0 0 -\n30 2 30 28\n9 0 9 9\n26 4 26 -\n17 15 17 2")
    counts.get_by_label("独立核验依据").select_option("reader")
    counts.get_by_text("比较独立读数", exact=True).click()
    expect(counts).to_contain_text("发现反例，已停用")
    more = counts.get_by_label("按以下 A / B")
    more.fill("0 1 1 2 -")
    counts.get_by_text("用失败记录重推", exact=True).click()
    expect(counts.get_by_role("alert")).to_contain_text("非负整数")
    more.fill("0 1 1 2 1")
    counts.get_by_text("用失败记录重推", exact=True).click()
    expect(counts).to_contain_text("仅在 C 等于 1 时采用读数")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=900))
        counts.locator("summary").scroll_into_view_if_needed()
        assert counts.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        snap(f"measure-{width}")
    page.set_viewport_size(dict(width=1440, height=920))
    counts.get_by_text("停止本次实验", exact=True).click()
    expect(counts.get_by_role("checkbox", name="使用计量模式", exact=False)).not_to_be_checked()
    counts.get_by_label("材料编号").fill("93")
    field.fill("10 2 20 18\n12 3 36 33\n8 4 32 28")
    counts.get_by_text("推导并找反例", exact=True).click()
    expect(counts).to_contain_text("方法已固定")
    counts.get_by_label("材料编号").fill("94")
    field.fill("0 103")
    counts.get_by_text("封存这批预测", exact=True).click()
    expect(counts).to_contain_text("输入超出计算范围")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=900))
        expect(counts).to_contain_text("后续验证请换新材料")
        assert counts.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    page.set_viewport_size(dict(width=1440, height=920))
    counts.locator("summary").click()
    lab = page.locator(".proofLab")
    lab.locator("summary").first.click()

    def samples(a, b):
        lab.locator("select").first.select_option(index=1)
        for i, (left, right) in enumerate([a, b], 1):
            lab.get_by_label(f"左侧编号 {i}").fill(left)
            lab.get_by_label(f"右侧编号 {i}").fill(right)

    samples(("label-1", "label‑1"), ("guard-x", "guard‑x"))
    click("生成检查规则")
    expect(lab).to_contain_text("待独立复查")
    samples(("cost-3", "cost‑3"), ("other-x", "other‑x"))
    lab.get_by_label("复查依据").fill("Synthetic record")
    click("隔离复查")
    expect(lab).to_contain_text("等待本人决定")
    click("已核对范围，启用提示")
    click("核对两个编号")
    expect(lab).to_contain_text("capture‑52")
    expect(lab).to_contain_text("U+002D ↔ U+2011")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=890))
        lab.scroll_into_view_if_needed()
        snap("proof-lab-" + str(width))
    click("误报，停止提示")
    expect(lab).to_contain_text("误报后已停用")
    page.set_viewport_size(dict(width=1440, height=920))
    with database(db) as s:
        s.now -= timedelta(days=8)
        execute(
            s,
            dict(
                op="practice",
                role=4,
                key="boundary",
                actor="human",
                help="none",
                level=4,
                project="field",
                exercise="sample A",
                proof="proof A",
                method="test",
                bottleneck="empty",
                counterexample="null",
                fix="reject",
            ),
        )
        s.now += timedelta(days=8)
        execute(s, dict(op="tick"))
    page.set_viewport_size(dict(width=1440, height=950))
    page.reload()
    page.locator(".rail").get_by_text("收件箱", exact=False).first.click()
    notice = page.locator(".todo").filter(has_text="field · v1 · boundary #")
    expect(notice).to_have_count(1)
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=920))
        snap("practice-notice-" + str(width))
    page.set_viewport_size(dict(width=1440, height=950))
    page.locator(".rail").get_by_text("个人成长", exact=True).click()
    click("记录延迟变式")
    dialog = page.get_by_role("dialog", name="记录延迟变式")
    for label, value in [
        ("题目", "sample B"),
        ("辅助情况（完全独立填 none）", "none"),
        ("可核对的依据或本地记录位置", "proof B"),
        ("卡点或常犯错误", "type"),
        ("有效方法", "guard"),
        ("反例", "extra key"),
        ("如何修正", "reject"),
    ]:
        dialog.get_by_label(label, exact=True).fill(value, timeout=1700)
    dialog.get_by_label("题目", exact=True).fill("sam\u00adple A")
    click("保存记录")
    expect(dialog).to_contain_text("仅改变软连字符")
    dialog.get_by_label("题目", exact=True).fill("sample B")
    click("保存记录")
    page.get_by_text("相隔 8 天的复测", exact=False).first.wait_for()
    page.locator(".rail").get_by_text("收件箱", exact=False).first.click()
    expect(notice).to_have_count(0)
    page.locator(".mailViews button").last.click()
    expect(notice).to_have_count(1)
    expect(notice).to_contain_text("已登记复测")
    notice.click()
    detail = page.get_by_role("dialog", name="已登记复测")
    expect(detail).to_contain_text("未判定能力提升")
    expect(detail).not_to_contain_text("proof B")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=900))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.keyboard.press("Escape")
    page.set_viewport_size(dict(width=1440, height=950))
    with database(db) as s:
        s.now -= timedelta(days=24)
        previous = None
        for city in ("London", "Lord Howe", "Casablanca"):
            entry = dict(
                op="practice",
                role=4,
                key="offset checks",
                actor="human",
                help="none",
                level=2,
                exercise=f"offset in {city}",
                proof=f"worksheet {city}",
                method="compare offsets",
                bottleneck="boundary",
            )
            if previous:
                entry["retest_of"] = previous
            previous = execute(s, entry)["id"]
            s.now += timedelta(days=8)
        p = s.last("project", "field")
        s.put(
            "route_review",
            "field",
            project_id=p["id"],
            role=5,
            version=p["version"],
            course="used",
            course_basis="archive-1",
            research="used",
            research_basis="archive-１",
            engineering="possible",
            engineering_basis="pending",
            competition="unsuitable",
            competition_basis="pending",
            next_check="check archive",
            displaced="reading",
            again=s.now.isoformat(),
        )
    page.reload()
    page.locator(".rail").get_by_text("个人成长", exact=True).click()
    history = page.locator(".examReserve").filter(has_text="offset checks")
    expect(history).to_have_count(2)
    expect(history.first).to_contain_text("已有后续记录")
    expect(history.get_by_role("button", name="记录延迟变式")).to_have_count(1)
    history.last.get_by_role("button", name="记录延迟变式").click()
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    with database(db) as s:
        assert len(list(s.get("practice", "offset checks"))) == 3
    warning = page.get_by_text("依据重复，待复查", exact=False)
    expect(warning).to_have_count(2)
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=890))
        warning.first.evaluate("el => el.scrollIntoView({block: 'center'})")
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        snap("growth-dispute-" + str(width))

    with database(db) as s:
        s.put(
            "practice",
            "旧依据待查",
            role=4,
            level=2,
            exercise="prior source",
            proof="\u00ad",
            help="none",
            bottleneck="missing proof",
            method="read",
            again=s.now.isoformat(),
            project=None,
        )
        s.now -= timedelta(days=366)
        annual = execute(
            s,
            dict(
                op="practice",
                key="跨年复测",
                role=4,
                actor="human",
                help="none",
                level=2,
                days=365,
                exercise="first annual problem",
                proof="first annual sheet",
                method="compare",
                bottleneck="date",
            ),
        )["id"]
    page.reload()
    page.get_by_role("button", name="展开侧栏", exact=True).click()
    page.locator(".rail").get_by_text("个人成长", exact=True).click()
    overdue = page.locator(".examReserve").filter(has_text="跨年复测")
    old = page.locator(".examReserve").filter(has_text="旧依据待查")
    expect(old).to_contain_text("作答依据可能只有软连字符")
    expect(old.get_by_role("button", name="记录延迟变式")).to_have_count(0)
    expect(overdue).to_have_count(1)
    expect(overdue).not_to_contain_text("first annual sheet")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=890))
        overdue.get_by_role("button", name="记录延迟变式").click()
        expect(dialog).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if width != 320:
            page.keyboard.press("Escape")
            expect(dialog).to_be_hidden()
    for label, value in [
        ("题目", "another annual problem"),
        ("辅助情况（完全独立填 none）", "none"),
        ("可核对的依据或本地记录位置", "second annual sheet"),
        ("卡点或常犯错误", "time zone"),
        ("有效方法", "convert"),
    ]:
        dialog.get_by_label(label, exact=True).fill(value)
    click("保存记录")
    expect(overdue).to_contain_text(f"接续记录 #{annual}")
    expect(overdue).to_contain_text("未判定能力提升")
    expect(overdue.get_by_role("button", name="记录延迟变式")).to_have_count(0)
    with database(db) as s:
        assert s.last("practice", "跨年复测")["retest_of"] == annual

    # Two expired tasks from separate notes cause a single, owner-dismissable opportunity.
    with database(db) as s:
        s.now -= timedelta(hours=2)
        project = execute(
            s,
            dict(
                op="project",
                role=1,
                key="delayed",
                title="Synthetic review",
                version="v1",
                goal="Example",
            ),
        )

        def prepare(change):
            gate = OwnerChanges()
            view = gate.action(s, "demo", dict(op="owner_preview", change=change))
            ok = gate.action(s, "demo", dict(op="owner_confirm", change=change, permit=view["permit"]))
            return ok["id"]

        scope = dict(key="delayed", expected=project["id"])
        for number in (1, 2):
            prepare(
                dict(
                    scope, op="handoff_draft", role=2, message=f"Delayed sample {number}", memory_ids=[]
                )
            )
        s.now += timedelta(hours=2)
        memo = prepare(
            dict(scope, op="budget", previous=0, minutes=42, days=5, source="Synthetic example")
        )
        for name in ("Submitted one", "Submitted two", "Delayed sample 1"):
            job = prepare(dict(scope, op="handoff_draft", role=1, message=name, memory_ids=[memo]))
            packet = agent(s, 1, dict(op="handoff_claim", job=job))
            agent(
                s,
                1,
                dict(
                    op="handoff_reply",
                    job=job,
                    claim=packet["claim"],
                    result="done",
                    text="Synthetic submission",
                ),
            )
        waiting = prepare(
            dict(scope, op="handoff_draft", role=1, message="Distinct question", memory_ids=[])
        )
    page.set_viewport_size(dict(width=1440, height=925))
    page.reload()
    page.locator(".rail").get_by_text("实验室", exact=True).click()
    lab = page.locator(".discovery")
    expect(lab).to_contain_text("反复超时")
    expect(lab).to_contain_text("2 次，涉及 2 份不同输入")
    expect(lab).to_contain_text(f"两种预测 · 已有派工 #{waiting}")
    expect(lab).to_contain_text("没有附带记忆")
    expect(lab).to_contain_text("由成员 #2 处理")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=910))
        lab.scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        # No page overflow is not sufficient. Each prediction needs its own readable row.
        box = lab.locator(".budgetInfo").filter(has_text="两种预测").first
        assert box.evaluate(
            """el => {
             const parts = [...el.querySelectorAll("strong, p")].map(n => n.getBoundingClientRect());
             return parts.length === 4 && parts.slice(1).every((rect, i) =>
                 rect.width >= el.clientWidth * 0.75 && rect.top >= parts[i].bottom - 1);
            }"""
        )
        snap("offer-" + str(width))
    lab.get_by_role("button", name="这是误报").click()
    expect(lab).to_contain_text("未发起任务")
    expect(lab).not_to_contain_text("反复超时")
    with database(db) as s:
        assert list(s.get("probe_feedback"))[-1]["decision"] == "false_positive"

    # Identical evidence registered in separate entries should not shift allocation.
    with database(db) as s:
        for i in range(2):
            key = f"repeat-{i}"
            item = execute(
                s,
                dict(
                    op="explore",
                    role=1,
                    lane="open",
                    key=key,
                    source="local",
                    version="1",
                    observation="Repeated sample",
                    impact="review",
                    check="compare",
                ),
            )
            execute(
                s,
                dict(
                    op="outcome",
                    role=1,
                    entry=item["id"],
                    key=key,
                    used=True,
                    spent=10,
                    proof="sample-receipt",
                ),
            )
        probe = dict(
            op="explore", key="runtime", source="catalog", version="1", lane="core", impact="复查兼容性"
        )
        first = execute(s, dict(probe, role=1, observation="工具 2.0", check="系统路径"))
        execute(
            s,
            dict(
                op="outcome",
                key="runtime",
                entry=first["id"],
                role=1,
                used=True,
                spent=7,
                proof="first-use",
            ),
        )
        execute(s, dict(probe, role=2, observation="工具 2.1", check="默认路径"))
        path = dict(
            probe,
            key="windows-paths",
            source="CPython ntpath.isabs",
            role=1,
            check="ntpath.isabs('/records')",
        )
        execute(s, dict(path, version="3.12.14", observation="/records → True"))
        execute(s, dict(path, role=2, version="3.13.5", observation="/records → False"))
        execute(s, dict(path, source="unrelated", observation="different manual"))
        prior = s.last("weights", "team")
    page.set_viewport_size(dict(width=1440, height=920))
    page.reload()
    page.locator('[title="团队设置"]').first.click()
    observations = page.locator("details").filter(has_text="同一材料的补充观察（1）")
    observations.locator("summary").click()
    expect(observations).to_contain_text("成员 1 · 系统路径")
    expect(observations).to_contain_text("成员 2 · 默认路径")
    expect(observations).to_contain_text("工具 2.1")
    notice = page.get_by_text("条依据重复", exact=False)
    expect(notice).to_be_visible()
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=920))
        observations.scroll_into_view_if_needed()
        snap("exploration-" + str(width))
        notice.scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        snap("evidence-allocation-" + str(width))
    path_card = page.locator(".card").filter(has_text="CPython ntpath.isabs · 3.12.14")
    path_card.get_by_role("button", name="核对结果").click()
    dialog = page.locator(".modal")
    dialog.get_by_text("查看同一来源的其他版本（1）").click()
    expect(dialog).to_contain_text("只记录 3.12.14")
    expect(dialog).to_contain_text("/records → True")
    expect(dialog).to_contain_text("3.13.5")
    expect(dialog).to_contain_text("/records → False")
    expect(dialog).not_to_contain_text("different manual")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=920))
        assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    with database(db) as s:
        assert not list(s.get("outcome", "windows-paths"))
    click("复核补充观察")
    dialog = page.locator(".modal")
    expect(dialog).to_contain_text("first-use")
    expect(dialog).to_contain_text("工具 2.1")
    for width in (320, 390, 1440):
        page.set_viewport_size(dict(width=width, height=920))
        assert dialog.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        snap("exploration-review-" + str(width))
    dialog.locator("select").select_option("false")
    dialog.locator("input").fill("9")
    dialog.locator("textarea").fill("second-check")
    click("保存记录")
    expect(dialog).to_be_hidden()
    expect(page.get_by_text("尚未核对最新补充", exact=False)).to_have_count(0)
    with database(db) as s:
        last = s.last("outcome", "runtime")
        assert last["reviewed_note"] == s.last("explore_note", "runtime")["id"]
        assert not last["used"] and last["minutes"] == 9
    card = page.locator(".card").filter(has=page.get_by_role("heading", name="runtime", exact=True))
    card.get_by_role("button", name="更新结果").click()
    dialog.locator("select").select_option("true")
    dialog.locator("input").fill("9")
    dialog.locator("textarea").fill("catalog")
    expect(dialog).to_contain_text("依据与原材料出处相同")
    click("保存记录")
    expect(card).to_contain_text("已保留原记录和用时")
    for width in (1440, 390, 320):
        page.set_viewport_size(dict(width=width, height=920))
        card.scroll_into_view_if_needed()
        snap("source-only-" + str(width))
    click("补充采用依据")
    expect(dialog).to_contain_text("9 分钟")
    dialog.locator("select").select_option("true")
    dialog.locator("input").fill("9")
    dialog.locator("textarea").fill("report section 3")
    expect(dialog).not_to_contain_text("依据与原材料出处相同")
    click("保存记录")
    expect(dialog).to_be_hidden()
    expect(card).not_to_contain_text("已保留原记录和用时")
    with database(db) as s:
        assert [r["proof"] for r in s.get("outcome", "runtime")][-2:] == ["catalog", "report section 3"]
    page.get_by_role("button", name="排除本次计分").first.click()
    page.locator(".modal input,.modal textarea").first.fill("held duplicate")
    click("保存记录")
    expect(page.get_by_text("本次核对留档", exact=False)).to_be_visible()
    with database(db) as s:
        assert s.last("weights", "team") == prior and len(list(s.get("outcome_exclude"))) == 1


def main():
    args = Namespace(server=None, dist=ROOT / "ui/dist")
    with (
        tempfile.TemporaryDirectory() as tmp,
        backend(args) as (port, model, calls),
        workbench(args, port, model, home=tmp) as url,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport=dict(width=1440, height=960), reduced_motion="reduce")
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            exercise(page, url, Path(tmp) / "demo.sqlite3")
            assert not errors and not calls
            print("Draft, split time, pause, transfer and reload OK at 1440 / 390 / 320")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
