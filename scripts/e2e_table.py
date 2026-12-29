"""Offline browser acceptance for a local analytical project. Both endpoints are fixtures."""

import csv
import os
import tempfile
import zipfile
from argparse import Namespace
from fractions import Fraction
from pathlib import Path

from e2e_missions import ROOT, initialize, local, workbench
from playwright.sync_api import expect, sync_playwright


def main():
    log = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        local("author-local", log) as writer,
        local("review-local", log) as reviewer,
    ):
        initialize(Path(tmp) / "personal.sqlite3", [writer, reviewer])
        with (
            workbench(
                Namespace(dist=ROOT / "ui/dist", server=None), writer["port"], writer["model"], home=tmp
            ) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce")
            issues = []
            page.on("pageerror", lambda e: issues.append(str(e)))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)

            def snap(label, focus=None):
                for w in (1440, 390, 320):
                    page.set_viewport_size(dict(width=w, height=900 if w == 1440 else 800))
                    (focus or panel).evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    if out := os.getenv("NIVRI_SCREENSHOTS"):
                        page.screenshot(path=str(Path(out) / f"table-{label}-{w}.png"))

            kind = panel.get_by_label("交付类型")
            kind.select_option("bpsk")
            target = panel.get_by_label("协作目标")
            run = panel.get_by_role("button", name="运行本机实验")
            target.fill("先别跑 BPSK 误码率仿真，只帮我列出要准备的东西。")
            expect(panel).to_contain_text("意图判断建议暂缓")
            expect(run).to_be_disabled()
            target.fill("给我做 BPSK 误码率仿真，信道用拉普拉斯噪声。")
            run.click()
            expect(panel).to_contain_text("条件无法确认")
            assert not log
            kind.select_option("table")
            expect(target).to_have_value("")
            target.fill("找出丢包数/发包数最高的站点，求时延的平均值和中位数")
            kind.select_option("text")
            expect(target).to_have_value("")
            kind.select_option("table")
            expect(target).to_have_value("找出丢包数/发包数最高的站点，求时延的平均值和中位数")
            send = panel.get_by_role("button", name="分析本机数据")
            expect(send).to_be_disabled()
            table = panel.get_by_label("原始 CSV 表格")
            table.fill("站点,发包数,丢包数,时延\n北,0,5,20\n东,40,4,32\n南,30,3,17")
            send.click()
            expect(panel).to_contain_text("分母为零")
            assert not log
            table.fill("站点,发包数,丢包数,时延\n北,100,5,20\n东,40,4,32\n南,30,3,17")
            opt = panel.get_by_role("checkbox", name="允许本次借用")
            expect(opt).not_to_be_checked()
            opt.check()
            choice = panel.get_by_label("数据来源", exact=True)
            choice.select_option("record")
            expect(send).to_be_disabled()
            panel.get_by_label("表格出处").fill("站点采集记录")
            expect(panel).not_to_contain_text("分母为零")
            snap("goal")
            send.click()
            expect(panel.get_by_text("已交付数据分析", exact=True)).to_be_visible(timeout=30000)
            expect(panel).to_contain_text("东、南 并列")
            expect(panel.locator(".tableResults dd")).to_have_count(3)
            expect(panel).to_contain_text("取列 时延")
            assert len(log) == 6, log
            snap("done")
            with page.expect_download() as download:
                panel.get_by_role("button", name="下载复算包").click()
            with zipfile.ZipFile(download.value.path()) as z:
                assert set(z.namelist()) == {
                    "report.md",
                    "input.csv",
                    "evidence.json",
                    "reproduce.py",
                    "origin.json",
                }
                assert "东、南 并列" in z.read("report.md").decode()
            stop = panel.get_by_role("button", name="停止分享方法")
            stop.click()
            expect(stop).to_have_count(0)
            page.reload()
            expect(panel).to_contain_text("东、南 并列", timeout=15000)
            expect(page.locator(".entry.evidence").filter(has_text="本人提供")).to_have_count(1)
            expect(stop).to_have_count(0)
            assert len(log) == 6 and not issues
            panel.get_by_text("更正数据并检查影响", exact=True).click()
            revised = panel.get_by_label("更正后的 CSV")
            new = revised.input_value().replace("南,30,3", "南,30,1")
            revised.fill(new)
            panel.get_by_label("新出处").fill("值班记录第二页")
            panel.get_by_label("更正原因").fill("已确认南站重复计数。")
            preview = panel.get_by_role("button", name="预览更正影响")
            preview.click()
            impact = panel.locator(".sourceImpact")
            expect(impact).to_contain_text("结论改变")
            expect(impact).to_contain_text("东、南 并列")
            impact.get_by_text("原始数据变更", exact=False).click()
            expect(impact).to_contain_text("3 → 1")
            confirm = panel.get_by_role("button", name="确认更正并重审")
            panel.get_by_label("更正原因").fill("按原始值班记录更正。")
            expect(confirm).to_have_count(0)
            preview.click()
            expect(confirm).to_be_enabled()
            assert len(log) == 6
            snap("preview", panel.locator(".sourceReview"))
            confirm.click()
            prior = panel.get_by_role("button", name="查看上版")
            expect(prior).to_be_visible(timeout=30000)
            assert len(log) == 12
            expect(panel.locator(".tableResults")).not_to_contain_text("并列")
            prior.click()
            expect(panel).to_contain_text("历史交付 · 原依据已失效")
            expect(panel.get_by_role("button", name="下载复算包")).to_have_count(0)
            snap("old", panel.locator(".sourceReview"))
            with page.expect_download() as saved:
                panel.get_by_role("button", name="下载历史复算包").click()
            assert saved.value.suggested_filename.startswith("Nivri-history-")
            assert saved.value.path().read_bytes() == download.value.path().read_bytes()
            panel.get_by_role("button", name="查看后续复核").click()
            expect(prior).to_be_visible()
            panel.get_by_role("button", name="写下新目标").click()
            kind.select_option("table")
            choice.select_option("select")
            existing = panel.get_by_label("选择项目证据")
            expect(existing.locator("option")).to_have_count(2)
            existing.select_option(index=1)
            expect(table).to_have_value(new)
            expect(table).not_to_be_editable()
            page.reload()
            expect(prior).to_be_visible(timeout=15000)
            expect(page.locator(".entry.evidence").filter(has_text="本人提供")).to_have_count(2)
            # Exercising the UI with generated synthetic work is never a real learner's record.
            study = panel.locator(".projectPractice")
            show = study.locator("summary").first
            show.click()
            study.get_by_role("button", name="领取新题").click()
            raw = study.locator("pre.practiceSamples")
            body = raw.inner_text()
            rows = list(csv.DictReader(body.splitlines()))
            rates = [Fraction(int(row["丢包数"]), int(row["发包数"])) for row in rows]
            best = max(rates)
            winners = "、".join(r["站点"] for r, v in zip(rows, rates, strict=True) if v == best)
            expect(study.get_by_role("button", name="交卷并核对")).to_be_disabled()
            expect(study.locator(".practiceFeedback")).to_have_count(0)
            snap("study", study)
            study.get_by_role("button", name="查看提示").click()
            expect(study).to_contain_text("已记录提示")
            study.get_by_role("button", name="暂停练习和提醒").click()
            expect(study).to_contain_text("已暂停提醒")
            page.reload()
            expect(prior).to_be_visible(timeout=15000)
            show.click()
            study.get_by_role("button", name="继续练习").click()
            expect(raw).to_have_text(body)
            expect(study).to_contain_text("已记录提示")
            study.get_by_label("第一行的").fill(str(rates[0]))
            study.get_by_label("最大值", exact=True).fill(str(best))
            study.get_by_label("所有达到该值").fill(winners)
            study.get_by_role("checkbox", name="另验我的规则与反例").check()
            opposite = next(i for i, r in enumerate(rates) if r != rates[0])
            study.get_by_label("我的规则", exact=True).fill("丢包数/发包数")
            study.get_by_label("反例位置").fill(rows[opposite]["站点"])
            study.get_by_label("该处的正确值").fill(str(rates[opposite]))
            explanation = "各站的分母不一样，应逐站计算，比率不能直接沿用首站的结果。"
            study.get_by_label("我的推导与纠错").fill(explanation)
            snap("proof", study.locator(".practiceProof"))
            study.get_by_label("本次作答", exact=True).select_option("alone")
            study.get_by_role("button", name="交卷并核对").click()
            expect(study).to_contain_text("有帮助时答对")
            expect(study).to_contain_text("规则通过两组输入")
            expect(study).to_contain_text("反例成立")
            expect(study).to_contain_text("文字推导尚未独立复核")
            expect(study).not_to_contain_text("独答核对通过")
            expect(study).to_contain_text("下次开放于")
            snap("graded", study)
            study.get_by_text("本人作答记录", exact=False).click()
            study.get_by_role("button", name="查看题卡").click()
            expect(study).to_contain_text(explanation)
            assert len(log) == 12 and not issues
            exam = panel.locator(".blindExam")
            exam.locator("summary").first.click()
            exam.get_by_role("button", name="核对本机成员和预算").click()
            expect(exam).to_contain_text("本机端口")
            expect(exam).not_to_contain_text("判断“")
            assert len(log) == 12
            snap("bench-budget", exam)
            exam.get_by_role("button", name="开始本机独答").click()
            expect(exam).to_contain_text("已封存", timeout=30000)
            expect(exam).to_contain_text("6 道题意见不同")
            expect(exam).to_contain_text("漏 12")
            expect(exam).to_contain_text("同一对成员连续 1 轮")
            exam.get_by_text("分开看数值和判断", exact=True).click()
            expect(exam).to_contain_text("判断正确")
            assert len(log) == 24
            snap("bench", exam)
            exam.get_by_text("核对题面和原始回件", exact=True).click()
            expect(exam.locator(".examItem")).to_have_count(6)
            expect(exam.locator(".examStep")).to_have_count(6)
            expect(exam.locator(".examStep").filter(has_text="未给门槛")).to_have_count(2)
            exam.get_by_text("查看原件", exact=True).first.click()
            expect(exam.locator(".examItem pre").first).to_contain_text("amount")
            snap("bench-item", exam.locator(".examItem").first)
            page.reload()
            expect(exam).to_be_visible(timeout=15000)
            exam.locator("summary").first.click()
            expect(exam).to_contain_text("6 道题意见不同")
            page.set_viewport_size(dict(width=1440, height=900))
            page.locator(".rail").get_by_text("个人成长", exact=True).click()
            expect(page.get_by_text("交付后的独立练习", exact=True)).to_be_visible()
            review = page.locator(".panel.examReserve").filter(has_text="表格分析").first
            expect(review).to_contain_text("有帮助 · 正确")
            expect(review).to_contain_text("推导待复核")
            expect(review).not_to_contain_text(explanation)
            expect(review).to_contain_text("尚无通过延迟独答的记录")
            for w in (1440, 390, 320):
                page.set_viewport_size(dict(width=w, height=850))
                review.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                if out := os.getenv("NIVRI_SCREENSHOTS"):
                    page.screenshot(path=str(Path(out) / f"study-growth-{w}.png"))
            assert len(log) == 24 and not issues
            browser.close()
    print(
        "Table: consent, intent, conditions, tied rank, review, download, revoke and reload at 1440/390/320 OK"
    )


if __name__ == "__main__":
    main()
