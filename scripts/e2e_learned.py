"""Project-scoped local checks. Scripted members only. No account or private data."""

import os
import re
import subprocess
import tempfile
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from e2e_missions import ROOT, initialize, local, workbench
from playwright.sync_api import expect, sync_playwright

from nivri.engine import Runtime
from nivri.missions import Missions
from nivri.service import execute
from nivri.store import database
from scripts.team_lab import run_exam


def interrupted(path):
    def unavailable(command):
        raise ValueError("fixture") from subprocess.TimeoutExpired("scripted worker", 4)

    with patch("nivri.check_search.isolate", unavailable):
        for _ in range(2):
            assert run_exam(path)["status"] == "complete"


def failed_measurement(path, goal, table):
    """Exercise the ordinary command with an unavailable child, then reopen in the UI."""
    with database(path) as s:
        owner = s.last("project", "local-team")
    board = Missions(Runtime(None))
    ref = dict(key=owner["key"], expected=owner["id"], goal=goal, table=table)

    def lost_worker(*args):
        raise ValueError("fixture") from subprocess.TimeoutExpired("scripted worker", 4)

    try:
        plan = board.command(path, dict(op="mission_measure_preview", **ref))
        cmd = dict(
            op="mission_measure_run", proof=plan["proof"], method=plan["methods"][0]["token"], **ref
        )
        with patch("nivri.check_batches.run", side_effect=lost_worker) as worker:
            result = board.command(path, cmd)["current"]
        assert worker.call_count == 1 and not result["live"]
        assert result["result"]["reason"] == "timeout"
    finally:
        board.close()


def main():
    log = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        local("author-local", log) as first,
        local("other-local", log) as second,
    ):
        path = Path(tmp) / "personal.sqlite3"
        initialize(path, [first, second])
        lost = os.getenv("NIVRI_E2E_LOST_WORKER") == "1"
        if lost:
            interrupted(path)
        with database(path) as s:
            p = execute(
                s,
                dict(
                    op="project",
                    key="timing",
                    title="串行计量",
                    role=1,
                    goal="核对用时边界",
                    version="v1",
                ),
            )
        with (
            workbench(
                Namespace(dist=ROOT / "ui/dist", server=None), first["port"], first["model"], home=tmp
            ) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce", viewport={"width": 1440, "height": 900})
            page.set_default_timeout(15000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url + "?space=personal")

            def project(title):
                page.set_viewport_size({"width": 1440, "height": 900})
                page.get_by_text(title, exact=True).first.click()

            def snap(label, focus):
                for w in (1440, 390, 320):
                    page.set_viewport_size(dict(width=w, height=900 if w == 1440 else 800))
                    focus.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    assert focus.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    if out := os.getenv("NIVRI_SCREENSHOTS"):
                        page.screenshot(path=str(Path(out) / f"checks-{label}-{w}.png"))

            def button(area, name):
                return area.get_by_role("button", name=name)

            project("我的团队")
            exam = page.locator(".blindExam")
            expect(exam).to_be_visible(timeout=20000)
            exam.locator("summary").first.click()
            if lost:
                expect(exam).to_contain_text("本机计算超时")
                expect(exam).to_contain_text(re.compile(r"生成规则耗时 \d+ 毫秒"))
                expect(exam).not_to_contain_text("封存后验证耗时")
                snap("fit-timeout", exam)
                paragraph = exam.locator(".examFindings p").filter(has_text="生成规则耗时")
                expect(paragraph).to_have_css("display", "block")
            for _ in range(0 if lost else 2):
                button(exam, "核对本机成员和预算").click()
                button(exam, "开始本机独答").click()
                expect(exam).to_contain_text("已封存", timeout=30000)
            expect(exam).to_contain_text(re.compile("新题复核 96 / 96|本机计算超时"), timeout=30000)
            if button(exam, "继续原检查").is_visible():
                assert len(log) == 24
                button(exam, "继续原检查").click()
            expect(exam).to_contain_text("新题复核 96 / 96", timeout=30000)
            assert len(log) == 24
            exam.get_by_text("查看算式和追问依据", exact=True).click()
            expect(exam).to_contain_text("A − B − C")
            snap("learn", exam)
            button(exam, "暂停本机学习与试用").click()
            expect(exam).to_contain_text("已暂停从独答学习")
            button(exam, "恢复本机学习").click()
            expect(exam).to_contain_text("本机检查可试用")
            exam.locator("summary").first.click()
            measure = page.locator(".measureBlock")
            measure.locator("summary").first.click()
            measure.get_by_text("借用范围与撤回", exact=True).click()
            measure.get_by_label("仅借给一个项目版本").select_option(str(p["id"]))
            button(measure, "仅借出此检查方法").click()
            expect(measure).to_contain_text("串行计量 · 可试用")
            project("串行计量")
            expect(exam).to_have_count(0)
            measure.locator("summary").first.click()
            goal = measure.get_by_label("核对目标")
            table = measure.get_by_label("数据与单位")
            goal.fill("核对非调用时长是否不超过150毫秒")
            canonical = "任务,总时长(秒),执行串行调用(毫秒),复核串行调用(毫秒),误差上限(毫秒)\n甲,2.15,1000,1000,8\n乙,2.18,1100,900,8"
            table.fill(canonical.replace("串行", "并行"))
            button(measure, "预览核对条件").click()
            expect(measure.get_by_role("alert")).to_be_visible()
            table.fill(canonical)
            button(measure, "预览核对条件").click()
            method = measure.get_by_label("本次核算方法")
            expect(method).to_have_value("")
            method.select_option(index=1)
            snap("plan", measure.locator(".measurePlan"))
            button(measure, "确认条件并保存本次核对").click()
            result = measure.locator(".measureResult")
            expect(result).to_contain_text("试用与独立核算一致", timeout=20000)
            expect(result).to_contain_text("证据不足")
            expect(result).to_contain_text("142 至 158")
            expect(result).to_contain_text("不成立")
            snap("result", result)
            with page.expect_download() as download:
                button(measure, "保存核对结果").click()
            report = download.value.path().read_text("utf-8-sig")
            assert "证据不足" in report and "不成立" in report and canonical in report
            assert "author-local" not in report and "独答" not in report
            project("我的团队")
            expect(exam).to_be_visible()
            measure.locator("summary").first.click()
            measure.get_by_text("借用范围与撤回", exact=True).click()
            button(measure, "撤回借用").click()
            expect(measure).not_to_contain_text("可试用")
            project("串行计量")
            expect(exam).to_have_count(0)
            measure.locator("summary").first.click()
            expect(result).to_contain_text("只供追溯")
            expect(result).to_contain_text("证据不足")
            failed_measurement(path, "核对非调用时长是否不超过150毫秒", canonical)
            page.reload()
            project("我的团队")
            expect(exam).to_be_visible()
            exam.locator("summary").first.click()
            expect(exam).to_contain_text("本机计算超时。已改回独立核算")
            expect(exam).not_to_contain_text("判断错误")
            exam.locator("summary").first.click()
            measure.locator("summary").first.click()
            expect(result).to_contain_text("隔离核算超时")
            expect(result).to_contain_text("142 至 158")
            expect(result).not_to_contain_text("scripted worker")
            snap("fallback", result)
            assert len(log) == 24 and not errors, errors
            browser.close()
    print("Learning, lending, uncertainty, export and withdrawal at 1440/390/320 OK")


if __name__ == "__main__":
    main()
