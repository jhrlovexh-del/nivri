"""Observe a late preview, competing evidence and automatic delivery on a private loopback fixture."""

import os
import tempfile
import zipfile
from argparse import Namespace
from pathlib import Path

from e2e_missions import ROOT, initialize, local, workbench
from playwright.sync_api import expect, sync_playwright

from nivri.store import database

OLD = "写一篇读书会短文"
MEASURE = "求流量的合计，求时延的中位数"
CHOOSE = "请选出费用不超过300元且覆盖率最高的方案。初选甲。"
RAW = "站点,流量,时延\n北,122,3\n东,51,8\n南,4,5"
OPTIONS = "方案,来源,费用(元),覆盖率(%)\n甲,记录A,301,97\n乙,记录B,299,94"


def snapshots(page, prefix, panel=None, *, height=920):
    def snap(label, node):
        boundary = node if panel is None else panel
        for width in (1440, 390, 320):
            page.set_viewport_size(dict(width=width, height=height))
            node.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert boundary.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
            if out := os.getenv("NIVRI_SCREENSHOTS"):
                page.screenshot(path=str(Path(out) / f"{prefix}-{label}-{width}.png"))

    return snap


def attach(path, body, label):
    with database(path) as s:
        p = s.last("project", "local-team")
        return s.put(
            "note",
            p["key"],
            project_id=p["id"],
            role=1,
            note_type="evidence",
            version="v1",
            message=body,
            source=label,
        )


def inspect_sources(path, commits, text):
    """Open a zero-member manifest workspace, verify the disclosure and the actual download."""
    calls = []
    with (
        local("source-local", calls) as stub,
        workbench(
            Namespace(dist=ROOT / "ui/dist", server=None), stub["port"], stub["model"], home=str(path)
        ) as url,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?space=personal")
        panel = page.get_by_role("region", name="交接简报结果", exact=True)
        expect(panel).to_be_visible(timeout=12000)
        more = panel.get_by_text("核对提交与清单", exact=True)
        more.click()
        for commit in commits:
            expect(panel.get_by_text(commit, exact=True)).to_be_visible()
        expect(
            panel.get_by_text("仅核对静态声明。未安装依赖、运行项目或验证兼容性。", exact=True)
        ).to_be_visible()
        for width in (1440, 390, 320):
            page.set_viewport_size(dict(width=width, height=865))
            more.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
            assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            for node in panel.locator("code").all():
                assert node.evaluate("e=>e.getBoundingClientRect().right<=innerWidth")
            if out := os.environ.get("NIVRI_SCREENSHOTS"):
                page.screenshot(path=str(Path(out) / f"original-{width}.png"))
        with page.expect_download() as saved:
            panel.get_by_role("button", name="保存交接简报").click()
        assert saved.value.path().read_bytes() == text
        assert not calls
        assert not errors, errors
        browser.close()


def manifest_case():
    from nivri import release_handover

    # Synthetic committed fields for UI coverage. The CLI tests exercise real local Git objects.
    versions = [
        dict(
            commit=c * 40,
            files=[
                dict(
                    path="pyproject.toml",
                    fields={
                        "project.name": "demo",
                        "project.version": "0." + str(i),
                        "project.requires-python": ">=3.11",
                        "project.dependencies/library": "library>=2",
                    },
                )
            ],
        )
        for i, c in enumerate("ab", 1)
    ]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        result = release_handover.handover(folder / "personal.sqlite3", dict(versions=versions))
        inspect_sources(
            folder, [v["commit"] for v in versions], result["artifact"]["text"].encode("utf8")
        )


def main():
    log = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        local("author-local", log) as a,
        local("review-local", log) as b,
    ):
        path = Path(tmp) / "personal.sqlite3"
        initialize(path, [a, b])
        attach(path, RAW, "一号记录")
        attach(path, OPTIONS, "候选依据")
        with (
            workbench(
                Namespace(dist=ROOT / "ui/dist", server=None), a["port"], a["model"], home=tmp
            ) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce")
            errors = []
            pending = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)
            goal = panel.get_by_label("协作目标")
            launch = panel.locator(".missionLaunch")

            def screenshot(node, name):
                for w in (1440, 390, 320):
                    page.set_viewport_size(dict(width=w, height=865))
                    node.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
                    assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    if out := os.getenv("NIVRI_SCREENSHOTS"):
                        page.screenshot(path=str(Path(out) / f"automatic-{name}-{w}.png"))

            def correct(raw, name, result, expected):
                editor = panel.locator(".sourceReview")
                editor.get_by_text("更正数据并检查影响", exact=True).click()
                editor.get_by_label("更正后的 CSV").fill(raw)
                editor.get_by_label("新出处").fill("第二次核查")
                editor.get_by_label("更正原因").fill("修正录入数字")
                editor.get_by_role("button", name="预览更正影响").click()
                impact = editor.locator(".sourceImpact")
                expect(impact).to_contain_text(expected, timeout=12000)
                impact.locator("summary").click()
                expect(impact).to_contain_text("结论改变")
                screenshot(impact, name + "-change")
                editor.get_by_role("button", name="确认更正并重算").click()
                expect(editor).to_contain_text("查看上版", timeout=15000)
                expect(editor).to_contain_text("第二次核查")
                editor.locator("summary").filter(has_text="与上版比较").click()
                expect(editor.locator(".sourceImpact")).to_contain_text(expected)
                expect(panel).to_contain_text(result)
                editor.get_by_role("button").filter(has_text="查看上版").click()
                expect(editor).to_contain_text("依据有更正")
                expect(editor).not_to_contain_text("下载历史复算包")
                expect(editor).to_contain_text(expected)
                screenshot(editor, name + "-past")
                editor.get_by_role("button").filter(has_text="查看后续重算").click()
                expect(editor).to_contain_text("查看上版")
                assert not log

            def late(request):
                data = request.post_data_json if request.method == "POST" else {}
                return data.get("op") == "mission_route" and data.get("goal") == OLD

            def delay(route):
                if late(route.request):
                    pending.append(route)
                else:
                    route.continue_()

            page.route("**/api/personal", delay)
            expect(panel.get_by_label("交付类型")).to_have_value("auto", timeout=15000)
            goal.fill("请写一份取消周五运动会的通知，不必外发。")
            expect(panel.locator(".missionScope")).to_contain_text("已保留限制「不必外发」")
            expect(launch).to_be_enabled()
            screenshot(panel.locator(".missionScope"), "scope")
            goal.fill("请写一份取消周五运动会的通知，不必外发，然后上传。")
            expect(panel).to_contain_text("不能代为发送")
            expect(launch).to_be_disabled()
            goal.fill("请勿写一篇简介。")
            expect(panel).to_contain_text("未开始协作")
            expect(launch).to_be_disabled()
            assert not log
            goal.fill("几天后再说，可以写个提纲吗？")
            expect(panel).to_contain_text("未派工")
            expect(launch).to_be_disabled()
            goal.fill("请运行BPSK仿真，采用不支持的信道")
            expect(panel).to_contain_text("条件无法确认")
            expect(launch).to_be_disabled()
            with page.expect_request(late):
                goal.fill(OLD)
            goal.fill(MEASURE)
            expect(launch).to_have_text("按原件核算")
            expect(panel.locator(".missionScope")).to_contain_text("一号记录")
            assert len(pending) == 1
            with page.expect_response(lambda response: late(response.request)):
                pending[0].continue_()
            expect(launch).to_have_text("按原件核算")
            assert not log
            # Another matching document appears after preview. The old proof must not start a job.
            attach(path, RAW.replace("122", "42"), "二号记录")
            launch.click()
            expect(panel).to_contain_text("多份资料符合目标", timeout=10000)
            with database(path) as s:
                assert not s.last("mission", "local-team")
            panel.get_by_role("button", name="一号记录").click()
            expect(launch).to_be_enabled()
            screenshot(goal, "proposed")
            launch.click()
            report = panel.get_by_role("region", name="表格核算结果")
            for term in ("未调用模型", "一号记录", "177", "中位数"):
                expect(report).to_contain_text(term, timeout=10000)
            screenshot(report, "table")
            with page.expect_download() as event:
                report.get_by_role("button", name="下载核算包").click()
            with zipfile.ZipFile(event.value.path()) as bundle:
                assert bundle.read("input.csv").decode() == RAW
                assert "origin.json" in bundle.namelist()
            corrected = RAW.replace("122", "132")
            correct(corrected, "table", "187", "177 → 187")
            with page.expect_download() as event:
                report.get_by_role("button", name="下载核算包").click()
            with zipfile.ZipFile(event.value.path()) as bundle:
                assert bundle.read("input.csv").decode() == corrected
                assert "替代交付" in bundle.read("report.md").decode()
                assert "prior_calculation" in bundle.read("origin.json").decode()
            panel.get_by_role("button", name="写下新目标").click()
            goal.fill(CHOOSE)
            expect(panel.locator(".missionScope")).to_contain_text("候选依据")
            expect(launch).to_have_text("按原件核算")
            launch.click()
            expect(panel.get_by_role("region", name="选型结果")).to_contain_text("建议选择 乙")
            correct(OPTIONS.replace("301", "300"), "choice", "建议选择 甲", "乙 → 甲")
            assert not log and not errors, errors
            panel.get_by_role("button", name="写下新目标").click()
            goal.fill("请给新生写一份读书会提纲。必须包含：开场、讨论")
            expect(panel.locator(".missionScope")).to_contain_text("按原目标编排2组")
            expect(launch).to_be_enabled()
            launch.click()
            expect(panel).to_contain_text("已交付文稿", timeout=20000)
            expect(panel).to_contain_text("程序按指定栏目编排")
            panel.get_by_text("核对各组内容在成稿中的去向", exact=True).click()
            expect(panel).not_to_contain_text("未找到可单独归属的原文")
            assert [n for n, _ in log] == ["执行", "局部返工", "执行", "复核", "局部返工", "复核"]
            panel.get_by_text("查看分工依据、回件与复核", exact=True).click()
            expect(panel).to_contain_text("读出一句原文让讨论有可核对的依据。")
            expect(panel).to_contain_text("重做受影响的任务 2")
            expect(panel).to_contain_text("已计入本次调用，未保留残文")
            expect(panel).to_contain_text("请原作者缩短重写")
            expect(panel.get_by_text("上次达到输出上限", exact=False)).to_have_count(0)
            expect(panel).not_to_contain_text("不完整片段")
            screenshot(panel.get_by_text("已计入本次调用，未保留残文"), "cut")
            expect(panel.get_by_text("讨论 · 第 2 行", exact=True)).to_have_count(2)
            screenshot(panel.get_by_text("讨论 · 第 2 行", exact=True).last, "review")
            screenshot(panel.locator(".missionTasks"), "sections")
            panel.get_by_role("button", name="写下新目标").click()
            goal.fill("请为星空讲座写一份主持稿。必须包含：致意、提问")
            expect(launch).to_be_enabled()
            launch.click()
            stopped = panel.locator(".missionDiagnosis").filter(has_text="查看停止依据")
            expect(stopped).to_contain_text("撰写偏离栏目要求", timeout=20000)
            stopped.locator("summary").click()
            expect(stopped).to_contain_text("仅指本次回件")
            screenshot(stopped, "why")
            assert [name for name, _ in log[6:]] == ["执行", "局部返工"]
            panel.get_by_role("button", name="写下新目标").click()
            goal.fill("请为自然史展览写一份主持稿。必须包含：导览、心得")
            note = panel.locator(".missionScope .missionDiagnosis")
            expect(note).to_contain_text("上次同类文稿", timeout=15000)
            note.locator("summary").click()
            expect(note).to_contain_text("2 份回件")
            expect(note).not_to_contain_text("天文知识")
            screenshot(note, "warn")
            assert len(log) == 8
            goal.fill("请为自然史展览写一份新闻稿。必须包含：导览、心得")
            expect(note).to_have_count(0)
            expect(launch).to_be_enabled()
            assert len(log) == 8
            left = attach(path, "工期：五天\n风险：待核实\n备注：不发给成员", "初稿")["id"]
            right = attach(path, "工期：八天\n备注：不发给成员", "复查")["id"]
            goal.fill("请根据项目证据写一份交接简报")
            expect(panel).to_contain_text("两份有效证据")
            expect(launch).to_be_disabled()
            subject = f"根据证据 #{left} 和 #{right} 写一份交接简报。必须包含：工期、风险"
            goal.fill("请" + subject)
            expect(launch).to_have_text("按原件对照")
            scope = panel.locator(".briefExtracts")
            scope.locator("summary").click()
            expect(scope).to_contain_text("工期：八天")
            expect(scope).not_to_contain_text("不发给成员")
            screenshot(scope, "brief-source")
            launch.click()
            comparison = panel.get_by_role("region", name="交接简报结果")
            expect(comparison).to_contain_text("本机逐行对照")
            expect(comparison).to_contain_text("风险 · 缺项")
            assert len(log) == 8
            panel.get_by_role("button", name="写下新目标").click()
            goal.fill("请团队" + subject)
            expect(launch).to_have_text("团队核对 · 最多 5 次")
            launch.click()
            expect(comparison).to_contain_text("保留不同意见", timeout=20000)
            expect(comparison).to_contain_text("4 / 5 次调用")
            expect(comparison).to_contain_text("1 次返工")
            screenshot(comparison, "brief")
            comparison.locator("summary").click()
            expect(comparison).to_contain_text("引文不属于所选事项")
            screenshot(comparison.locator("summary"), "brief-record")
            with page.expect_download() as event:
                comparison.get_by_role("button", name="保存交接简报").click()
            assert event.value.suggested_filename.endswith("-brief.txt")
            text = event.value.path().read_text(encoding="utf8")
            assert "不发给成员" not in text and "八天" in text and "五天" in text
            assert [v for v, _ in log[8:]] == ["原件独答", "原件独答", "引用返工", "交接复核"]
            assert not errors, errors
            browser.close()
        with database(path) as s:
            runs = list(s.get("mission", "local-team"))
            assert len(runs) == 8 and all(r["limit"] == 0 for r in runs[:4])
            assert [r["delivery"] for r in runs[6:]] == ["brief", "brief"]
            assert [r["delivery"] for r in runs[:6]] == [
                "calculation",
                "calculation",
                "selection",
                "selection",
                "text",
                "text",
            ]
            assert [v["prior_calculation"]["id"] for v in runs if "prior_calculation" in v] == [
                runs[0]["id"],
                runs[2]["id"],
            ]
    manifest_case()
    print(
        "Auto route: late preview, changed evidence, disambiguation, table archive, selection and manifest origins at 1440/390/320 OK"
    )


def group_case():
    """A new local project, no configured models. Same measurements, one distinguishing group."""
    from scripts.selection_local import initialize as empty

    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp) / "personal.sqlite3"
        empty(file)
        goal = "请根据样例，生成按路线计算速度的 Python 工具。"
        raw = "路线,里程,时间,速度\nA,8,2,4\nB,15,3,5\nC,5,1,3\nC,7,3,\nD,11,3,4\nD,9,2,\nE,10,2,2\nE,2,4,\nF,8,1,\nF,7,2,"
        improved = raw.replace("C,7,3,", "C,8,4,\nC,11,3,")
        with (
            workbench(Namespace(dist=ROOT / "ui/dist", server=None), 18682, "unused", home=tmp) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce")
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)
            page.get_by_role("button", name="写下本机目标").click()
            ask = panel.get_by_label("协作目标")
            panel.get_by_label("交付类型").select_option("auto")

            def submit(table):
                ask.fill(goal + "\n" + table)
                expect(panel.locator(".missionScope")).to_contain_text("从样例开发分组工具")
                panel.get_by_role("button", name="生成并核对工具").click()

            snap = snapshots(page, "tool", panel)

            submit(raw)
            result = panel.get_by_role("region", name="分组工具", exact=True)
            expect(result).to_contain_text("还需要一组样例")
            expect(result).to_contain_text("哪种算法适合你的数据")
            expect(result.get_by_role("button", name="下载工具包")).to_have_count(0)
            snap("question", result)
            panel.get_by_role("button", name="写下新目标").click()
            submit(improved)
            expect(result).to_contain_text("工具已通过留出核对")
            expect(result.locator(".toolReading:visible")).to_contain_text("无参考值")
            result.get_by_text("依据哪些反例修改算法", exact=True).click()
            expect(result).to_contain_text("已排除")
            snap("final", result)
            result.get_by_text("查看 Python 源码与用法", exact=True).click()
            expect(result.locator("pre")).to_contain_text("return sum(c0) / sum(c1)")
            snap("source", result.locator("pre"))
            page.reload()
            expect(result).to_contain_text("工具已通过留出核对")
            with page.expect_download() as f:
                result.get_by_role("button", name="下载工具包").click()
            assert f.value.suggested_filename.endswith("-tool.zip")
            with zipfile.ZipFile(f.value.path()) as z:
                assert "F,5\n" in z.read("results.csv").decode()
                assert "return sum(c0) / sum(c1)" in z.read("tool.py").decode()
            browser.close()
            assert not errors, errors
        with database(file) as s:
            assert [z["status"] for z in s.get("mission_end")] == ["blocked", "delivered"]
            assert all(e["action"] == "group_calculation" for e in s.get("mission_event"))
        print("Group program UI: distinguishing example, exact source, ZIP, no calls, 1440/390/320 OK")


def challenge_case():
    """A project inspection finds a new discrepancy, then waits for an independent launch."""
    from nivri.service import execute
    from nivri.team import setup

    old = "站点,读数,结果\n东,3,11\n东,8,\n南,5,9\n南,4,\n西,4,16\n西,12,\n北,4,18\n北,14,\n中,7,20\n中,13,"
    new = (
        "站点,读数,结果\n甲,3,5\n甲,1,\n甲,11,\n乙,10,8\n乙,6,\n丙,2,6\n丙,8,\n丙,8,"
        "\n留一,216,216\n留二,249,250\n留二,251,\n后算,893032,"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "personal.sqlite3"
        with database(path) as s:
            setup(s, ["现场记录"])
            project = execute(
                s,
                dict(
                    op="project",
                    key="results",
                    role=1,
                    title="读数核对",
                    version="v1",
                    goal="对照两批测量记录",
                ),
            )
            ref = dict(key=project["key"], expected=project["id"])
            execute(s, dict(op="note", **ref, kind="evidence", role=1, message=old))
        with (
            workbench(Namespace(dist=ROOT / "ui/dist", server=None), 18682, "unused", home=tmp) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce")
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)
            page.get_by_role("button", name="写下本机目标").click()
            goal = panel.get_by_label("协作目标")
            panel.get_by_label("交付类型").select_option("auto")
            goal.fill("请根据项目样例，生成按站点计算结果的 Python 工具。")
            panel.get_by_role("button", name="生成并核对工具").click()
            result = panel.get_by_role("region", name="分组工具", exact=True)
            expect(result).to_contain_text("工具已通过留出核对")
            with database(path) as s:
                first = s.last("mission", "results")
                note = execute(s, dict(op="note", **ref, kind="evidence", role=1, message=new))
            panel.get_by_role("button", name="写下新目标").click()
            goal.fill("检查当前项目的进度")
            alert = panel.locator(".missionScope")
            expect(alert).to_contain_text(
                f"工具 #{first['id']} 与新依据 #{note['id']} 的 3 组参考值不符"
            )
            alert.get_by_text("核对 3 处差异", exact=True).click()
            expect(alert).to_contain_text("原值 15")
            snap = snapshots(page, "challenge", panel)
            snap("inspect", alert)
            alert.get_by_role("button", name="预览候选工具").click()
            expect(alert).to_contain_text("候选用读数的平均")
            assert not any(x in alert.inner_text() for x in ("893032", "留一", "留二", "249", "251"))
            snap("proposal", alert)
            with database(path) as s:
                assert len(list(s.get("mission"))) == 1
            panel.get_by_role("button", name="生成并核对候选").click()
            expect(result).to_contain_text("候选工具已通过本表核对")
            expect(result).to_contain_text("留出组修正 1 组，保持正确 1 组")
            expect(panel.get_by_role("button", name="停用此版工具")).to_have_count(0)
            expect(panel).not_to_contain_text("此版已停用")
            result.get_by_text("查看新依据", exact=False).click()
            expect(result).to_contain_text("原值 500")
            snap("comparison", result)
            page.reload()
            expect(result).to_contain_text("本次核对未启用候选")
            with page.expect_download() as downloaded:
                result.get_by_role("button", name="下载工具包").click()
            with zipfile.ZipFile(downloaded.value.path()) as z:
                assert "留二,250" in z.read("results.csv").decode()
                assert "候选未启用" in z.read("report.md").decode()
            assert not errors
            browser.close()
    print("Project discrepancy to unactivated candidate, independent holdout and export OK.")


def project_case():
    from nivri.service import execute
    from nivri.team import setup

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "personal.sqlite3"
        with database(path) as s:
            setup(s, ["记录"])
            project = execute(
                s,
                dict(
                    op="project",
                    key="reading",
                    version="v1",
                    title="测量记录",
                    role=1,
                    goal="求时延的平均值",
                ),
            )
            ref = dict(key="reading", expected=project["id"])
            old = execute(s, dict(op="note", **ref, kind="evidence", role=1, message=RAW))
        with (
            workbench(Namespace(dist=ROOT / "ui/dist", server=None), 18682, "unused", home=tmp) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce")
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url + "?space=personal")
            page.get_by_role("button", name="写下本机目标").click()
            panel = page.get_by_role("region", name="自主协作", exact=True)
            writer = panel.get_by_label("协作目标")
            context = panel.get_by_role("region", name="当前项目依据")

            snap = snapshots(page, "purpose", height=890)

            writer.fill("看看这个项目的进度，争取最大限度改进。")
            expect(context).to_contain_text("求时延的平均值")
            snap("inspect", context)
            context.get_by_role("button", name="预览项目目标的分工").click()
            expect(writer).to_have_value("按当前项目目标继续交付")
            button = panel.get_by_role("button", name="按原件核算")
            expect(button).to_be_enabled()
            with database(path) as s:
                assert not list(s.get("mission"))
            button.click()
            result = panel.get_by_role("region", name="表格核算结果")
            expect(result).to_contain_text("本机表格核算完成")
            panel.get_by_role("button", name="写下新目标").click()
            writer.fill("求时延的最小值")
            button.click()
            expect(result).to_contain_text("求时延的最小值")
            with database(path) as s:
                execute(
                    s,
                    dict(
                        op="revise_evidence",
                        **ref,
                        role=1,
                        replaces=old["id"],
                        message=RAW.replace("122,3", "122,6"),
                        source="测量装置",
                        why="补录原值",
                    ),
                )
            page.reload()
            panel.get_by_role("button", name="写下新目标").click()
            writer.fill("梳理本项目现有目标和差距")
            expect(context.locator(".selectionEvidence")).to_have_count(2)
            context.get_by_role("button", name="预览整批复算").click()
            batch = panel.get_by_role("button", name="按新原件整批复算")
            expect(batch).to_be_enabled()
            snap("impact", context)
            batch.click()
            log = panel.get_by_label("本批复算")
            expect(log.locator(".directionPair")).to_have_count(2)
            expect(result).to_contain_text("本机表格核算完成")
            snap("outcome", log)
            page.reload()
            expect(log.locator(".directionPair")).to_have_count(2)
            log.get_by_role("button", name="新结果").first.click()
            expect(result).to_contain_text("求时延的平均值")
            log.get_by_role("button", name="原任务").first.click()
            expect(result).to_contain_text("原表已更新")
            assert not errors, errors
            browser.close()
        with database(path) as s:
            assert len(list(s.get("mission"))) == 4 and len(list(s.get("project_updates"))) == 1
            assert not any(r.get("limit") for r in s.get("mission"))
        print("Current goal, source impact, atomic updates and old versions 1440/390/320 OK")


def prior_program(path):
    from nivri.engine import Runtime
    from nivri.missions import Missions

    with database(path) as s:
        p = s.last("project", "local-team")
    ref = dict(key=p["key"], expected=p["id"])
    board = Missions(Runtime(None))
    status = board.command(path, dict(op="mission_status", **ref))
    goal = (
        "请根据项目样例，生成按站点计算时长的 Python 工具。\n站点,耗时,时长\n"
        "一,17,21\n一,4,\n二,6,29\n二,23,\n三,11,43\n三,3,\n三,29,\n四,32,39\n四,7,\n五,33,42\n五,9,"
    )
    args = dict(**ref, goal=goal, stamp=status["stamp"], limit=8, source_ref=None)
    plan = board.command(path, dict(op="mission_route", **args))
    assert plan["ready"] and plan["limit"] == 0
    board.command(path, dict(op="mission_start", **args, delivery="auto", proof=plan["proof"]))
    assert board.command(path, dict(op="mission_status", **ref))["current"]["reusable"]


def group_research_case(ok, *, specified=False, contrast=False, discovery=False, challenge=False):
    """Two controlled local endpoints. Exercise both a veto and an approved return."""
    import re
    from fractions import Fraction
    from statistics import mean

    trials = specified or discovery

    def response(name, stage, body):
        assert not body["cache_prompt"] and "7163" not in str(body)
        if stage == "独立设计测试":
            return dict(fault="合计", shape="偶数条")
        if stage == "补充不同反例":
            return dict(fault="极差", shape="重复读数")
        if stage == "对照程序复核":
            if discovery:
                text = body["messages"][1]["content"]
                expected = re.search("参考值为 ([^。]+)", text)[1]
                options = re.findall(r"([甲乙])　.+?　开发读数 (\S+)　自检读数 ([^\n]+)", text)
                assert len(options) == 2 and name == "review-local"
                key, _, value = next(row for row in options if (row[1] == expected) == ok)
                fit = {
                    label: "相符" if reading == expected else "不符" for label, reading, _ in options
                }
                record = next(
                    line
                    for line in text.splitlines()
                    if line.startswith(key + "　") and line.endswith("自检读数 " + value)
                )
                return dict(a_fit=fit["甲"], b_fit=fit["乙"], record=record, verdict="通过")
            choices = re.findall(r"([甲乙])　(.+?)　算得 ([^\n]+)", body["messages"][1]["content"])
            assert len(choices) == 2 and name == "review-local"
            key, _, value = next(row for row in choices if (row[1] == "耗时的平均") == ok)
            return dict(choice=key, value=value, verdict="通过")
        if stage == "算法独答":
            return dict(
                algorithm="耗时的中位数"
                if name == "author-local" or not ok or contrast
                else "耗时的平均"
            )
        if stage == "开发反例":
            return dict(group="G1", value="3")
        if stage in ("算法返工", "试算申请"):
            return dict(algorithm="耗时的平均")
        assert stage == "程序复核"
        fresh = body["messages"][1]["content"].split("另算一组输入　")[1].splitlines()[0]
        value = mean(Fraction(v) for v in re.findall(r"\(([^()]+)\)", fresh))
        return dict(value=str(value), verdict="通过" if ok else "退回")

    log = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        local("author-local", log, writing=response) as a,
        local("review-local", log, writing=response) as b,
    ):
        path = Path(tmp) / "personal.sqlite3"
        initialize(path, [a, b])
        if challenge:
            assert discovery and ok
            prior_program(path)
        attach(
            path,
            "站点,耗时,时长\n东,1,5\n东,3,\n东,11,\n西,2,3\n西,4,\n南,7,8\n南,9,\n北,7163,7164\n北,7165,\n中,1,8\n中,15,\n新,12,\n新,14,".replace(
                "时长", "平均耗时" if specified else "时长"
            ),
            "演示样例",
        )
        with (
            workbench(
                Namespace(dist=ROOT / "ui/dist", server=None), a["port"], a["model"], home=tmp
            ) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce")
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)
            if challenge:
                panel.get_by_role("button", name="写下新目标").click()
                panel.get_by_label("协作目标").fill("检查当前项目的进度")
                panel.get_by_role("button", name="预览本机团队复核").click()
            else:
                panel.get_by_label("协作目标").fill(
                    "找出计算规律，做成以后能用的工具。"
                    if discovery
                    else "请本机团队根据项目样例，生成按站点计算时长的 Python 工具。".replace(
                        "时长", "平均耗时" if specified else "时长"
                    )
                )
            launch = panel.get_by_role("button", name=f"团队研发 · 最多 {4 if trials else 6} 次")
            expect(launch).to_be_enabled(timeout=15000)
            if discovery:
                expect(panel).to_contain_text("候选用耗时的平均" if challenge else "用耗时解释末列时长")
                panel.get_by_text("本次可用成员与调用上限", exact=True).click()
                cap = panel.get_by_label("最多调用", exact=True)
                cap.select_option("4")
                expect(cap).to_have_value("4")
                expect(launch).to_be_enabled(timeout=15000)
            assert not log
            launch.click()
            result = panel.get_by_role("region", name="分组工具", exact=True)
            if trials:
                expect(result).to_contain_text(
                    "对照复核通过" if ok else "对照复核未通过", timeout=25000
                )
                if discovery:
                    expect(result).to_contain_text("从开发组归纳")
                    expect(result).to_contain_text("误算为")
                    expect(result).to_contain_text("开发组 3/3 组相符")
                    expect(result).to_contain_text("复核人判断相符")
                    expect(result).to_contain_text("复核人判断不符")
                    expect(result).to_contain_text("复核人原样引用")
                    expect(result).to_contain_text("相差 0。")
                    expect(result.get_by_text("通过意见与开发组证据冲突。")).to_have_count(int(not ok))
                    expect(result).not_to_contain_text("委托已指定")
                expect(result).to_contain_text("两份首答针对同一种错误")
                expect(result).to_contain_text("自检 g4")
                expect(result).to_contain_text("自检 g5")
            else:
                expect(result).to_contain_text("末稿试算通过" if ok else "末稿未获放行", timeout=25000)
                expect(result).to_contain_text(
                    "独立计算器 · 首答指定" if ok and not contrast else "独立计算器 · 看过源码后选择"
                )
                expect(result).to_contain_text("与源码一致")
                expect(result).to_contain_text("使用了计算器")
                expect(result).to_contain_text(
                    "复核人首答，主笔返工后也选中" if ok and not contrast else "算法来源 · 主笔返工"
                )
                if contrast or not ok:
                    expect(result).to_contain_text("候选算法由程序提出")
                    for label in ("主笔对照", "复核对照"):
                        row = result.get_by_role("group", name=label, exact=True)
                        expect(row).to_contain_text("耗时的中位数 算得 3")
                        expect(row).to_contain_text("耗时的平均 算得 5")
                        expect(row).to_contain_text("符合参考值")
                expect(result).to_contain_text("指出有效反例")
            expect(result).not_to_contain_text("未调用模型")
            if challenge:
                expect(result).to_contain_text("留出组修正 2 组")
                expect(result).to_contain_text("未启用候选")
            expect(result.get_by_role("button", name="下载工具包")).to_have_count(int(ok))
            for w in (1440, 390, 320):
                page.set_viewport_size(dict(width=w, height=912))
                result.locator(".toolTeam").evaluate(
                    "e=>e.scrollIntoView({block:'start',behavior:'instant'})"
                )
                assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                if out := os.getenv("NIVRI_SCREENSHOTS"):
                    prefix = (
                        "challenger"
                        if challenge
                        else "discover"
                        if discovery
                        else "contrast"
                        if contrast
                        else "trial"
                        if specified
                        else "team-tool"
                    )
                    page.screenshot(path=str(Path(out) / f"{prefix}-{int(ok)}-{w}.png"))
            result.get_by_text("两份首答与返工记录" if trials else "分工与执行顺序", exact=True).click()
            expect(result).to_contain_text("检验误用" if trials else "核算反例")
            page.reload()
            expect(result).to_contain_text(
                "候选工具已通过本表核对"
                if challenge
                else "工具已通过留出核对"
                if ok
                else "留出组未开启",
                timeout=15000,
            )
            if specified and ok:
                check_tool_advance(page, panel, path)
                reuse_project_tool(page, panel, result)
            assert len(log) == (4 if trials else 5 if ok and not contrast else 6) and not errors, (
                log,
                errors,
            )
            browser.close()
    print("Local team tool review", ok, "reloaded, 1440/390/320 OK")


def check_tool_advance(page, panel, path):
    from nivri.service import execute

    loan = panel.get_by_text("借给其他项目", exact=True)
    expect(loan).to_have_count(1)
    with database(path) as s:
        p = s.last("project", "local-team")
        execute(
            s,
            dict(
                op="advance",
                key=p["key"],
                expected=p["id"],
                version=p["version"],
                role=p["owner"],
                stage=1,
                proof="核对阶段",
                value="重用同一程序",
                alternative="手算",
                displaced="无",
                why_now="接收新数据",
                stop="口径改变",
                salvage="历史数据",
                cost="本机",
                test="逐项复算",
                minutes=10,
            ),
        )
    page.reload()
    for w in (1440, 390, 320):
        page.set_viewport_size(dict(width=w, height=912))
        for name in ("填入新数据", "停用此版工具"):
            button = panel.get_by_role("button", name=name, exact=True)
            expect(button).to_be_visible(timeout=15000)
            expect(button).to_be_enabled()
        expect(loan).to_have_count(0)
        assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")


def reuse_project_tool(page, panel, result):
    import zipfile

    def download():
        with page.expect_download() as event:
            result.get_by_role("button", name="下载工具包").click()
        with zipfile.ZipFile(event.value.path()) as z:
            return z.read("tool.py"), z.read("results.csv")

    original, initial = download()
    panel.get_by_role("button", name="填入新数据", exact=True).click()
    draft = panel.get_by_label("协作目标")
    template = "请用项目工具，按站点计算平均耗时。\n站点,耗时\n"
    expect(draft).to_have_value(template)
    draft.fill(template + "大桥,5\n大桥,12\n广场,8")
    launch = panel.get_by_role("button", name="用原程序计算", exact=True)
    expect(launch).to_be_enabled(timeout=18000)
    launch.click()
    expect(result).to_contain_text("已用原程序计算", timeout=20000)
    expect(result).to_contain_text("含成员设计的两组测试")
    expect(result).to_contain_text("没有独立参考值")
    expect(result).to_contain_text("8.5（17/2）")
    expect(result).to_contain_text("新输入")
    expect(result).not_to_contain_text("待算")
    expect(result).not_to_contain_text("工具已通过留出核对")
    code, answers = download()
    assert code == original and answers != initial
    assert answers.decode() == "站点,平均耗时\n大桥,17/2\n广场,8\n"
    for w in (1440, 390, 320):
        page.set_viewport_size(dict(width=w, height=912))
        result.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        if out := os.getenv("NIVRI_SCREENSHOTS"):
            page.screenshot(path=str(Path(out) / f"reuse-{w}.png"))
    page.reload()
    expect(result).to_contain_text("已用原程序计算", timeout=15000)
    panel.get_by_role("button", name="查看来源任务").click()
    expect(result).to_contain_text("工具已通过留出核对")
    panel.get_by_role("button", name="停用此版工具").click()
    expect(panel).to_contain_text("此版已停用")
    expect(panel.get_by_role("button", name="填入新数据")).to_have_count(0)
    assert download() == (original, initial)


def transfer_case():
    from nivri.service import execute
    from nivri.team import setup

    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "personal.sqlite3"
        with database(path) as s:
            setup(s, ["记录"])
            for key, title in (("orig", "设备周报"), ("dest", "新观测项目")):
                project = execute(
                    s,
                    dict(op="project", key=key, role=1, title=title, goal="核验独立资料", version="v1"),
                )
        with (
            workbench(Namespace(dist=ROOT / "ui/dist", server=None), 18682, "unused", home=tmp) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce", viewport=dict(width=1440, height=940))
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)

            def switch(name):
                page.set_viewport_size(dict(width=1440, height=940))
                page.locator(".rail button").filter(has_text=name).first.click()

            def write(text):
                page.get_by_role("region", name="本机核对", exact=True).get_by_role(
                    "button", name="写下本机目标"
                ).click()
                panel.get_by_label("协作目标").fill(text)

            snap = snapshots(page, "transfer", panel)

            switch("设备周报")
            write(
                "请根据样例，生成按设备计算平均耗时的 Python 工具。\n设备,耗时,平均耗时\n东,1,5\n东,3,\n东,11,\n西,2,3\n西,4,\n南,7,8\n南,9,\n北,7163,7164\n北,7165,\n中,1,8\n中,15,"
            )
            panel.get_by_role("button", name="生成并核对工具").click()
            result = panel.get_by_role("region", name="分组工具", exact=True)
            expect(result).to_contain_text("工具已通过留出核对")
            scope = panel.locator(".toolScope")
            scope.locator("summary").click()
            scope.get_by_label("接收项目与版本").select_option(str(project["id"]))
            scope.get_by_role("button", name="只借出计算规则").click()
            expect(scope.get_by_role("button", name="撤销借用")).to_be_enabled()
            snap("grant", scope)
            switch("新观测项目")
            write(
                "请用已授权方法，按区域计算基准值。\n区域,高度m,基准值\n北,13,16\n北,18,\n北,17,\n南,11,17\n南,23,\n东,49,41\n东,30,\n东,44,\n西,58,59\n西,60,\n中,77,76\n中,73,\n中,78,\n新,25,\n新,39,"
            )
            preview = panel.locator(".missionScope")
            expect(preview).to_contain_text("在本项目验证借入方法")
            expect(preview).not_to_contain_text("7163")
            panel.get_by_role("button", name="核验借入方法").click()
            expect(result).to_contain_text("借入方法已通过本项目核验")
            expect(result).to_contain_text("新输入")
            expect(result).not_to_contain_text("待算")
            expect(result).to_contain_text("32")
            expect(result).not_to_contain_text("设备")
            expect(scope).to_have_count(0)
            snap("result", result)
            switch("设备周报")
            if not scope.evaluate("e=>e.open"):
                scope.locator("summary").click()
            scope.get_by_role("button", name="撤销借用").click()
            expect(scope).to_contain_text("已撤销")
            switch("新观测项目")
            expect(panel).to_contain_text("此版已停用")
            expect(result.get_by_role("button", name="下载工具包")).to_be_visible()
            assert not errors, errors
            browser.close()
        with database(path) as s:
            assert [e["action"] for e in s.get("mission_event")] == [
                "group_calculation",
                "group_transfer",
            ]
    print("Borrowed operator checked in separate project, revoke and mobile OK.")


if __name__ == "__main__":
    main()
    group_case()
    challenge_case()
    project_case()
    group_research_case(False)
    group_research_case(True)
    group_research_case(True, contrast=True)
    group_research_case(False, specified=True)
    group_research_case(True, specified=True)
    group_research_case(False, discovery=True)
    group_research_case(True, discovery=True)
    group_research_case(True, discovery=True, challenge=True)
    transfer_case()
