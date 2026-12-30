"""Only loopback fixtures. No account or application is contacted."""

import os
import tempfile
from argparse import Namespace
from pathlib import Path

from e2e_missions import ROOT, initialize, local, workbench
from playwright.sync_api import expect, sync_playwright

from nivri import pairing_audit
from nivri.connections import AppModel
from nivri.store import database
from scripts.team_lab import bind

GOAL = "请选出工期不超过5天、费用不超过300元且覆盖率最高的方案。初选甲。"
RAW = "方案,来源,工期(天),费用(元),覆盖率(%)\n甲,账单A,5,301,98\n乙,测量B,5,300,95\n丙,测量B,4,260,88"


def response(name, stage, body):
    lead = name == "author-local"
    current = body["messages"][-1]["content"]
    repeat = "复测一" in current
    holdout = "复测二" in current
    assert ("程序核对本次原件" in current) == (repeat and stage in ("选型追问", "选型答复"))
    if stage == "选型独答":
        assert len(body["messages"]) == 2 and all(
            "pick" not in x["content"] for x in body["messages"][1:]
        )
        if holdout:
            return dict(pick="乙", cell="R2C3", value="95")
        return (
            dict(pick="甲", cell="R1C3", value="98")
            if lead or "复查单" in current or repeat
            else dict(pick="乙", cell="R1C2", value="301")
        )
    if stage == "选型追问":
        return dict(cell="R1C2", angle="约束")
    correct = dict(pick="乙", cell="R2C3", value="95")
    mismatch = lead and "复查单" in body["messages"][-1]["content"]
    if stage == "选型答复":
        if repeat or holdout:
            return dict(correct, askedValue="301")
        return dict(
            dict(pick="甲", cell="R1C3", value="98") if lead else correct,
            askedValue="300" if mismatch else "301",
        )
    assert (stage, lead) in [("选型返工", True), ("选型复核", False)]
    if repeat or holdout:
        assert not lead
        return dict(ruling="通过｜乙", quote="R2C3=95")
    assert "301元 > 300元" in body["messages"][-1]["content"]
    if mismatch:
        assert "程序查表" in body["messages"][-1]["content"]
        return dict(proposal="乙｜R2C3=95", correction="R1C2=301")
    return dict(proposal="乙｜R2C3=95") if lead else dict(ruling="通过｜乙｜R2C3=95")


def evidence(path):
    with database(path) as s:
        p = s.last("project", "local-team")
        # A nonparticipating third seat only makes the subscription selector visible.
        model = AppModel("codex", "fixture-app", "a" * 64)
        bind(s, dict(op="model_import", model_key=model.key), directory={model.key: model})
        bind(
            s,
            dict(
                op="binding",
                mode="model",
                role=2,
                expected=s.last("member", "2")["id"],
                model_key=model.key,
                key=p["key"],
                project_id=p["id"],
            ),
        )
        s.put(
            "note",
            p["key"],
            project_id=p["id"],
            role=1,
            note_type="evidence",
            version="v1",
            message=RAW,
            source="候选清单",
        )


def main():
    log = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        local("author-local", log, selection_reply=response) as writer,
        local("review-local", log, selection_reply=response) as reviewer,
    ):
        path = Path(tmp) / "personal.sqlite3"
        initialize(path, [writer, reviewer])
        evidence(path)
        with (
            workbench(
                Namespace(dist=ROOT / "ui/dist", server=None), writer["port"], writer["model"], home=tmp
            ) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce")
            errors = []
            sent = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: sent.append(r.post_data or ""))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)

            def snap(label, focus):
                for w in (1440, 390, 320):
                    page.set_viewport_size(dict(width=w, height=850))
                    focus.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    if out := os.getenv("NIVRI_SCREENSHOTS"):
                        page.screenshot(path=str(Path(out) / f"selection-{label}-{w}.png"))

            kind = panel.get_by_label("交付类型")
            scope = panel.get_by_label("本次来源")
            goal = panel.get_by_label("协作目标")
            expect(scope).to_have_value("local", timeout=15000)
            kind.select_option("auto")
            goal.fill("请两名本机成员独立选型，" + GOAL[1:])
            expect(panel.locator(".missionScope")).to_contain_text("双人独立选型 · 最多 8 次本机调用")
            expect(panel.get_by_role("button", name="交给团队 · 最多 8 次")).to_be_enabled()
            goal.fill("")
            kind.select_option("selection")
            goal.fill(GOAL)
            panel.get_by_text("本次提供方案表", exact=True).click()
            panel.get_by_label("本次方案表").fill(RAW.replace("账单A", "PRIVATE_COLUMN"))
            scope.select_option("codex")
            expect(panel.get_by_role("button", name="检查 ChatGPT 额度")).to_be_visible()
            expect(goal).to_have_value("")
            expect(panel.get_by_label("本次方案表")).to_have_count(0)
            assert not log and not any("PRIVATE_COLUMN" in x or GOAL in x for x in sent)
            scope.select_option("local")
            kind.select_option("selection")
            expect(goal).to_have_value(GOAL)
            expect(panel.get_by_label("本次方案表")).to_have_value("")
            panel.get_by_role("button", name="查看项目方案表").click()
            file = panel.get_by_role("button", name="候选清单")
            file.click()
            expect(file).to_have_attribute("aria-pressed", "true")
            panel.get_by_role("button", name="恢复自动匹配").click()
            pair = panel.get_by_label("请两名成员独立选型")
            expect(pair).not_to_be_checked()
            expect(panel.get_by_role("button", name="核算方案 · 不调用模型")).to_be_visible()
            pair.check()
            snap("input", goal)
            assert not log
            panel.get_by_role("button", name="核对方案").click()
            result = panel.get_by_role("region", name="选型结果")
            expect(result).to_contain_text("程序核算与成员复核一致", timeout=20000)
            expect(result).to_contain_text("建议选择 乙")
            expect(result).to_contain_text("由程序配对格号与原值")
            expect(result).to_contain_text("候选清单")
            expect(result).to_contain_text("1 条有依据的异议")
            screen = result.locator(".selectionConstraints")
            expect(screen).to_contain_text("301元 > 300元")
            expect(screen).to_contain_text("返工时的程序筛查")
            expect(screen).to_contain_text("乙、丙")
            snap("screen", screen)
            comparison = result.locator(".selectionPair")
            comparison.locator("summary").click()
            expect(comparison).to_contain_text("事先约定")
            expect(comparison).to_contain_text("末稿和复核用过提示")
            expect(comparison).to_contain_text("末稿已纠正")
            expect(comparison).to_contain_text("另行检查通过")
            snap("comparison", comparison)
            with page.expect_download() as file_event:
                comparison.get_by_role("button", name="下载本轮对照").click()
            compared = pairing_audit.project(path, "local-team", file_event.value.path())
            assert compared["download_matches"] and compared["known_requests"] == 8
            assert compared["planned_pairs"] == 1
            comparison.locator("summary").click()
            assert len(log) == 8 and log[-2:] == [
                ("选型返工", "author-local"),
                ("选型复核", "review-local"),
            ]
            result.locator("summary", has_text="成员首答").click()
            result.locator("summary", has_text="交叉质疑").click()
            expect(result).to_contain_text("所问原值已核对")
            expect(result).to_contain_text("复核末稿 #")
            expect(result).to_contain_text("原值相符 · 结论不符")
            snap("evidence", result.locator(".selectionFirst"))

            def decide(choice):
                result.get_by_label("本人的决定").select_option(choice)
                btn = result.get_by_role("button", name="记录" + choice)
                expect(btn).to_be_disabled()
                result.get_by_label("本人理由").fill("再确认工期")
                expect(btn).to_be_disabled()
                result.get_by_label("复看条件").fill("取得新材料时")
                btn.click()
                expect(result.locator(".ownChoice").last).to_contain_text(choice)

            result.locator("summary", has_text="本人取舍").click()
            decide("暂缓")
            page.reload()
            expect(result.locator(".ownChoice").last).to_contain_text("暂缓", timeout=15000)
            expect(result.get_by_label("本人的决定").locator("option", has_text="采纳")).to_have_count(
                0
            )
            decide("重开")
            decide("采纳")
            expect(result.locator(".ownChoice")).to_have_count(3)
            snap("decision", result.locator(".selectionDecision"))
            with page.expect_download() as event:
                result.get_by_role("button", name="下载当时的建议与原表").click()
            report = event.value.path().read_text("utf-8-sig")
            assert "建议选择 乙" in report and "复核意见为通过" in report and "再确认工期" not in report
            assert len(log) == 8 and not any(
                "PRIVATE_COLUMN" in x or "mission_preview" in x for x in sent
            )
            panel.get_by_role("button", name="写下新目标").click()
            kind.select_option("selection")
            goal.fill(GOAL)
            panel.get_by_text("本次提供方案表", exact=True).click()
            panel.get_by_label("本次方案表").fill(RAW.replace("账单A", "复查单"))
            pair.check()
            panel.get_by_role("button", name="核对方案").click()
            witness = result.locator(".selectionLookup")
            expect(witness).to_contain_text("与同列R2C2相同", timeout=20000)
            expect(witness).to_contain_text("原值 301")
            expect(witness).to_contain_text("在程序提示下已更正")
            expect(result).to_contain_text("程序核算与成员复核一致")
            expect(comparison).to_contain_text("另行检查未通过")
            snap("lookup", witness)
            with page.expect_download() as event:
                result.get_by_role("button", name="下载当时的建议与原表").click()
            report = event.value.path().read_text("utf-8-sig")
            assert "原件查表" in report and "填写 300" in report and "选择 R1C2=301" in report
            page.reload()
            expect(witness).to_contain_text("在程序提示下已更正")
            assert len(log) == 16
            for name, cost in (("复测一", "254"), ("复测二", "241")):
                panel.get_by_role("button", name="写下新目标").click()
                kind.select_option("auto")
                raw = RAW.replace("账单A", name).replace("260", cost)
                goal.fill("请两名本机成员独立选型，" + GOAL[1:] + "\n" + raw)
                policy = panel.locator(".writerPolicy")
                expect(policy).to_contain_text("共同错选")
                if name == "复测一":
                    expect(policy).to_contain_text("符号相同不能证明原因相同")
                    expect(policy).not_to_contain_text("共同犯同类错误")
                    policy.get_by_role("button", name="暂停参考任务").click()
                    expect(policy).to_contain_text("已暂停本条经验")
                    policy.get_by_role("button", name="恢复参考任务").click()
                    expect(policy).to_contain_text("交叉核对时会指出")
                    expect(policy).to_contain_text("符号相同不能证明原因相同")
                    snap("policy", policy)
                else:
                    expect(policy).to_contain_text("这次撤去专门提示")
                panel.get_by_role("button", name="交给团队 · 最多 8 次").click()
                recall = result.locator(".selectionMemory")
                expect(recall).to_contain_text("交叉答复后有 2 人", timeout=25000)
                if name == "复测一":
                    expect(recall).to_contain_text("两人的首答选中了同一方案")
                    expect(recall).to_contain_text("301元 > 300元")
                    expect(recall).to_contain_text("主笔（席位")
                    expect(recall).to_contain_text("复核人（席位")
                    expect(recall).to_contain_text("比较符号都是「<=」")
                    expect(recall).to_contain_text("不能据此认定同因")
                    expect(recall).to_contain_text("是否同因需核对字段和单位")
                    expect(recall).not_to_contain_text("同类硬条件")
                    snap("coached", recall)
                else:
                    expect(recall).to_contain_text("本轮撤去")
                    expect(recall).to_contain_text("首答中有 2 人")
                    expect(recall).to_contain_text("上次提示后 #")
                    expect(recall).to_contain_text("交叉后 #")
                    expect(recall).to_contain_text("没有共同选中")
                    expect(recall).not_to_contain_text("同类硬条件")
                    snap("withdrawn", recall)
                page.reload()
                expect(recall).to_be_visible()
                expect(recall).to_contain_text(
                    "不能据此认定同因" if name == "复测一" else "没有共同选中"
                )
            assert len(log) == 30
            assert not errors, errors
            browser.close()
    print(
        "Selection UI: one goal, local-only automatic evidence, dispute, revision, independent review, owner decisions and unchanged report, 1440/390/320 OK"
    )


def unbound():
    """Use a real UI with no model configuration. Fail if a member request is recorded."""
    import subprocess

    from scripts.browser_server import endpoint
    from scripts.selection_local import initialize as empty

    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        path = home / "personal.sqlite3"
        ref = empty(path)
        exe = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
        app = subprocess.Popen(
            [
                str(exe),
                "-I",
                "-B",
                "-X",
                "utf8",
                str(ROOT / "scripts/browser_server.py"),
                tmp,
                str(ROOT / "ui/dist"),
                str(home / "port"),
            ],
            cwd=ROOT,
            env={k: v for k, v in os.environ.items() if not k.startswith("NIVRI_")},
        )
        try:
            url = endpoint(app, home / "port")
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True)
                page = browser.new_page(reduced_motion="reduce")
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url + "?space=personal")
                page.get_by_role("button", name="用本机核算方案").click(timeout=15000)
                goal = page.get_by_label("协作目标")
                expect(page.get_by_label("请两名成员独立选型")).to_have_count(0)
                goal.fill(GOAL)
                page.get_by_text("本次提供方案表", exact=True).click()
                page.get_by_label("本次方案表").fill(RAW)
                page.get_by_role("button", name="核算方案 · 不调用模型").click()
                result = page.get_by_role("region", name="选型结果")
                expect(result).to_contain_text("本机核算完成", timeout=15000)
                expect(result).to_contain_text("未调用模型")
                expect(result).to_contain_text("初选甲不满足")
                expect(result).to_contain_text("若仅这一项改为 300元")
                expect(result).to_contain_text("建议选择 乙")
                expect(result).not_to_contain_text("成员未通过")
                for w in (1440, 390, 320):
                    page.set_viewport_size(dict(width=w, height=855))
                    result.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    assert result.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    if out := os.getenv("NIVRI_SCREENSHOTS"):
                        page.screenshot(path=str(Path(out) / f"calculation-{w}.png"))
                page.reload()
                expect(result).to_contain_text("建议选择 乙", timeout=15000)
                page.get_by_role("button", name="写下新目标").click()
                expect(goal).to_have_value("")
                expect(page.get_by_label("交付类型")).to_have_value("auto")
                page.get_by_label("交付类型").select_option("selection")
                expect(page.get_by_label("本次方案表")).to_have_value("")
                assert not errors, errors
                browser.close()
        finally:
            app.terminate()
            app.wait(10)
        with database(path) as s:
            run = s.last("mission", ref["key"])
            assert run["limit"] == 0 and run["local_seats"] == []
            assert [e["action"] for e in s.get("mission_event", str(run["id"]))] == [
                "selection_calculation"
            ]
        print("Zero-call calculation, no configuration, changed boundary, reload, 1440/390/320 OK")


def remedies():
    """Fresh synthetic project. Four separate requests, each of which may cost eight calls."""
    log = []
    active = [0]

    def reply(name, stage, body):
        current = body["messages"][-1]["content"]
        assert ("复核前的原件对照" in current) == (active[0] == 3 and stage == "选型复核")
        assert ("程序核对本次原件" in current) == (active[0] == 1 and stage in ("选型追问", "选型答复"))
        bad = dict(pick="甲", cell="R1C3", value="98")
        if stage == "选型独答":
            return bad
        if stage == "选型追问":
            return dict(cell="R1C2", angle="约束")
        if stage == "选型答复":
            return dict(bad, askedValue="301")
        draft = "乙｜R2C3=95" if active[0] == 2 else "丙｜R3C3=88"
        if stage == "选型返工":
            assert name == "author-local"
            return dict(proposal=draft)
        assert name == "review-local" and stage == "选型复核"
        return dict(ruling="退回｜乙｜R2C3=95" if active[0] == 3 else "通过｜" + draft)

    with (
        tempfile.TemporaryDirectory() as tmp,
        local("author-local", log, selection_reply=reply) as writer,
        local("review-local", log, selection_reply=reply) as reviewer,
    ):
        path = Path(tmp) / "personal.sqlite3"
        initialize(path, [writer, reviewer])
        with (
            workbench(
                Namespace(dist=ROOT / "ui/dist", server=None), writer["port"], writer["model"], home=tmp
            ) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)
            expect(panel.get_by_label("本次来源")).to_have_value("local", timeout=15000)
            result = panel.get_by_role("region", name="选型结果")
            policy = panel.locator(".writerPolicy")

            def snap(label, node):
                for w in (1440, 390, 320):
                    page.set_viewport_size(dict(width=w, height=855))
                    node.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    assert node.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    if out := os.getenv("NIVRI_SCREENSHOTS"):
                        page.screenshot(path=str(Path(out) / f"remedy-{label}-{w}.png"))

            for i in range(4):
                active[0] = i
                if i:
                    panel.get_by_role("button", name="写下新目标").click()
                panel.get_by_label("交付类型").select_option("auto")
                raw = RAW.replace("260,88", f"{260 + i},88").replace("账单A", f"资料{260 + i}")
                panel.get_by_label("协作目标").fill("请两名本机成员独立选型，" + GOAL[1:] + "\n" + raw)
                if i == 3:
                    expect(policy).to_contain_text("对照合格选项")
                    policy.get_by_role("button", name="暂停参考任务").click()
                    expect(policy).to_contain_text("已暂停本条经验")
                    policy.get_by_role("button", name="恢复参考任务").click()
                    expect(policy).to_contain_text("只在复核前提供")
                    snap("plan", policy)
                panel.get_by_role("button", name="交给团队 · 最多 8 次").click()
                expect(result).to_contain_text("建议选择 乙", timeout=25000)
                assert len(log) == 8 * (i + 1)
                if i == 2:
                    note = result.locator(".reviewLesson")
                    note.locator("summary").click()
                    expect(note).to_contain_text("识别 2/2 次漏审")
                    expect(note).to_contain_text("未提出异议")
                    snap("study", note)
                elif i == 3:
                    trial = result.locator(".selectionTrial")
                    expect(trial).to_contain_text("复核人退回末稿")
                    expect(result.locator(".selectionMemory")).to_contain_text("交叉核对时未提示")
                    expect(trial).to_contain_text("R2C3")
                    snap("decision", trial)
                    page.reload()
                    expect(trial).to_contain_text("复核人退回末稿")
                    with page.expect_download() as event:
                        result.get_by_role("button", name="下载当时的建议与原表").click()
                    report = event.value.path().read_text("utf-8-sig")
                    assert "复核前的原件对照" in report and "复核人退回" in report
            assert len(log) == 32 and not errors, errors
            browser.close()
            print(
                "Remedies UI: compare before review, pause, withdraw, reload, download, 1440/390/320 OK"
            )


if __name__ == "__main__":
    unbound()
    main()
    remedies()
