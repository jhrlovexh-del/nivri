"""Scripted loopback servers test the UI protocol only. No real model, account or goal."""

import json
import os
import tempfile
import threading
from argparse import Namespace
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from browser_receipt import accepted, ended, is_command
from e2e_model import ROOT, workbench
from playwright.sync_api import expect, sync_playwright

from nivri.store import database
from scripts.team_lab import initialize

DRAFT = "开场：大家好，欢迎参加读书会。\n讨论：最近读过什么书？"
FINAL = "开场：欢迎大家，今天一起交流阅读感受。\n讨论：哪一章给你留下最深印象？请读出一句原文。"


@contextmanager
def local(name, log, *, selection_reply=None, writing=None):
    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert self.path == "/v1/chat/completions" and body["model"] == name
            stage = body["messages"][0]["content"].split("】")[0][1:]
            prompt = body["messages"][-1]["content"]
            log.append((stage, name))
            finish = "stop"
            brief_stage = stage in ("原件独答", "交接复核", "引用返工", "按意见返工")
            if stage in ("独立设计测试", "补充不同反例", "对照程序复核"):
                assert writing and not body["cache_prompt"]
            elif stage in ("算法独答", "开发反例", "算法返工", "试算申请", "程序复核"):
                assert writing and (
                    stage == "算法独答"
                    or (name == "review-local") == (stage in ("开发反例", "试算申请", "程序复核"))
                )
            elif not brief_stage and stage != "独立作答" and not stage.startswith("选型"):
                assert (stage in ("复核", "实验复核", "核对数据", "盲核分子")) == (
                    name == "review-local"
                )
            if writing:
                out = json.dumps(writing(name, stage, body), ensure_ascii=False)
            elif brief_stage:
                assert not body["cache_prompt"] and "不发给成员" not in prompt
                if stage == "交接复核":
                    assert name == "review-local"
                    out = json.dumps(
                        dict(item="K1", cite="B1", verdict="保留不同优先项"), ensure_ascii=False
                    )
                elif name == "review-local":
                    out = json.dumps(dict(item="K2", cite="A2", action="补录缺项"), ensure_ascii=False)
                else:
                    out = json.dumps(
                        dict(item="K1", cite="A2" if stage == "原件独答" else "A1", action="核对口径"),
                        ensure_ascii=False,
                    )
            elif stage.startswith("选型"):
                assert selection_reply is not None and not body["cache_prompt"]
                out = json.dumps(selection_reply(name, stage, body), ensure_ascii=False)
            elif stage == "独立作答":
                assert len(body["messages"]) == 2 and not body["cache_prompt"]
                assert "丢包" not in prompt and "值班记录" not in prompt
                options = body["response_format"]["schema"]["properties"]["amount"]["enum"]
                out = json.dumps(
                    dict(amount=options[0], decision="成立" if name == "review-local" else "不成立"),
                    ensure_ascii=False,
                )
            elif stage == "指标规划":
                out = json.dumps(dict(first="q1", method="逐项"), ensure_ascii=False)
            elif stage == "选择算法":
                op = next(op for op in ("最大值", "平均值", "中位数") if f"目标运算为{op}" in prompt)
                out = json.dumps(dict(operation=op, method="逐项"), ensure_ascii=False)
            elif stage == "盲核分子":
                # 5/100 versus 3/30, then 5/100 versus the corrected 1/30.
                pair, answer = [("10", "20"), ("30", "30")][sum(s == "盲核分子" for s, _ in log) - 1]
                assert f"A = {pair}，B = 20。" in prompt and "丢包" not in prompt
                out = json.dumps(dict(larger=answer))
            elif stage == "核对数据":
                out = json.dumps(dict(verdict="通过", target="q1"), ensure_ascii=False)
            elif stage == "项目拆解":
                out = json.dumps(
                    dict(
                        algorithm="实现接收判决",
                        comparison="独立核对各点理论值",
                        writing="分析误码率趋势和波动",
                        order="独立计算理论",
                    ),
                    ensure_ascii=False,
                )
            elif stage == "编写算法":
                out = json.dumps(dict(expression="x >= 0.0" if "复算失败" in prompt else "x < 0.0"))
            elif stage == "实验解读":
                out = json.dumps(
                    dict(analysis="信噪比提高时误码率总体降低。有限样本仍有波动。"), ensure_ascii=False
                )
            elif stage == "实验复核":
                assert "实现接收判决" not in prompt and "abs(x)>0" not in prompt
                out = json.dumps(
                    dict(direction="减少", at_zero="1", verdict="通过", target="算法"),
                    ensure_ascii=False,
                )
            elif stage == "拆解":
                out = json.dumps(
                    dict(
                        tasks=[
                            dict(task="撰写读书会欢迎词", after=0),
                            dict(task="设计一个阅读问题", after=1),
                        ]
                    ),
                    ensure_ascii=False,
                )
            elif stage in ("执行", "局部返工") and body.get("response_format"):
                keys = body["response_format"]["schema"]["required"]
                if keys == ["致意"]:
                    item = "致意：这次讲座旨在增加天文知识。"
                elif keys == ["开场"]:
                    assert "「讨论」" not in prompt
                    item = FINAL.splitlines()[0]
                    if stage == "执行":
                        finish = "length"
                        item = "开场：这个不完整片段只可存在于模拟端点"
                    else:
                        assert "不完整片段" not in prompt and "达到输出上限" in prompt
                else:
                    assert keys == ["讨论"] and "「开场」" not in prompt
                    item = (FINAL if stage == "局部返工" else DRAFT).splitlines()[1]
                out = json.dumps(dict([item.split("：", 1)]), ensure_ascii=False)
            elif stage == "复核" and "逐栏意见" in body["response_format"]["schema"]["required"]:
                assert "任务" not in prompt and "原稿" not in prompt
                passed = "哪一章" in prompt
                out = json.dumps(
                    dict(
                        重点栏目="讨论",
                        结论="通过" if passed else "返工",
                        逐栏意见={
                            "开场": "交流阅读感受点明了参加者要分享的内容。",
                            "讨论": "读出一句原文让讨论有可核对的依据。"
                            if passed
                            else "最近读过的书范围太广，请追问原书的一个细节。",
                        },
                    ),
                    ensure_ascii=False,
                )
            elif stage == "复核":
                assert "请围绕原书" not in prompt and "局部回件" not in prompt
                passed = "哪一章" in prompt
                out = json.dumps(
                    dict(
                        line=2,
                        verdict="通过" if passed else "返工",
                        reason="引用原文能帮助参与者解释感受。"
                        if passed
                        else "请围绕原书提出具体问题。",
                    ),
                    ensure_ascii=False,
                )
            elif stage == "执行":
                out = "局部回件，用一个具体的场景开始。"
            elif stage == "返工":
                assert "请围绕原书" in prompt
                out = FINAL
            else:
                assert stage == "整合" and "局部回件" in prompt
                out = DRAFT
            reply = dict(
                model=name,
                choices=[dict(finish_reason=finish, message=dict(role="assistant", content=out))],
            )
            raw = json.dumps(reply).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    with ThreadingHTTPServer(("127.0.0.1", 0), Endpoint) as srv:
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            yield dict(model=name, port=srv.server_port, tokens=840, timeout=10)
        finally:
            srv.shutdown()
            thread.join()


def transfer():
    """Three fixture endpoints. Verify owner opt-out, new plan and actual contribution."""
    from nivri.service import execute
    from nivri.store import digest
    from nivri.team import setup
    from scripts.team_lab import bind

    log = []
    wrong = iter(
        [
            "这是一次纸艺研讨活动的内容介绍。",
            "活动旨在学习如何制作美观的纸艺。",
            "活动旨在学习如何制作美观的纸艺。",
        ]
    )
    good = {
        "入场": "请把橙色名牌贴在左肩，和邻座交换姓名。",
        "实践": "请把方纸沿对角线折叠，展示成品。",
    }

    def answer(name, stage, body):
        if stage == "复核":
            return dict(
                重点栏目="实践",
                结论="通过",
                逐栏意见={
                    "入场": "橙色名牌便于初次见面的人互相辨认。",
                    "实践": "对角线明确了操作方向，便于跟随演示。",
                },
            )
        (label,) = body["response_format"]["schema"]["required"]
        if label == "入场" and name == "initial-local":
            return {label: next(wrong)}
        assert "一次纸艺研讨活动" not in json.dumps(body, ensure_ascii=False)
        return {label: good[label]}

    with (
        tempfile.TemporaryDirectory() as tmp,
        local("initial-local", log, writing=answer) as initial,
        local("peer-local", log, writing=answer) as peer,
        local("review-local", log, writing=answer) as reviewer,
    ):
        path = Path(tmp) / "personal.sqlite3"
        with database(path) as s:
            setup(s, ["主笔", "协作人", "审稿人"])
            project = execute(
                s,
                dict(
                    op="project",
                    key="writing",
                    version="v1",
                    goal="撰写活动材料",
                    title="主持词",
                    role=1,
                ),
            )
            for role, cfg in enumerate([initial, peer, reviewer], 1):
                bind(s, dict(op="model_add", **cfg))
                member = s.last("member", str(role))
                bind(
                    s,
                    dict(
                        op="binding",
                        mode="model",
                        role=role,
                        expected=member["id"],
                        model_key=digest(cfg),
                        key="writing",
                        project_id=project["id"],
                    ),
                )
        with (
            workbench(
                Namespace(dist=ROOT / "ui/dist", server=None),
                initial["port"],
                initial["model"],
                home=tmp,
            ) as url,
            sync_playwright() as pw,
        ):
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(reduced_motion="reduce")
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)
            field = panel.get_by_label("协作目标")
            fixed = panel.get_by_role("checkbox", name="本轮固定原分工和写法")
            launch = panel.locator(".missionLaunch")

            def snapshot(node, mode):
                for width in (1440, 390, 320):
                    page.set_viewport_size(dict(width=width, height=868))
                    node.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                    assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    if out := os.environ.get("NIVRI_SCREENSHOTS"):
                        page.screenshot(path=str(Path(out) / f"writers-{mode}-{width}.png"))

            field.fill("请为手工社团写一篇迎新主持稿。必须包含：入场、实践")
            fixed.check()
            expect(fixed).to_be_checked()
            expect(launch).to_be_enabled()
            assert not log
            past = []
            page.on(
                "response",
                lambda r: past.append(r) if is_command(r.request, "mission_status") else None,
            )
            first = accepted(page, launch)
            expect(panel.get_by_text("未交付", exact=True)).to_be_visible(timeout=20000)
            previous = past[-1].json()
            assert previous["result"]["current"]["id"] == first
            assert len(log) == 4
            panel.get_by_role("button", name="写下新目标").click()
            field.fill("求流量的合计，求时延的中位数\n站点,流量,时延\n北,122,3\n东,51,8\n南,4,5")
            expect(launch).to_have_text("按原件核算")
            middle = accepted(page, launch)
            ended(page, middle, "delivered")
            assert len(log) == 4
            panel.get_by_role("button", name="写下新目标").click()
            next_goal = "请为社区纸艺小组写一篇迎新主持稿。必须包含：入场、实践"
            field.fill(next_goal)
            notice = panel.get_by_text("改由席位 2 执笔。", exact=False)
            expect(notice).to_be_visible()
            distance = panel.get_by_text("已跨过 1 次其他任务", exact=True)
            distance.click()
            pause = panel.get_by_role("button", name=f"暂停参考任务 #{first}")
            snapshot(pause, "remember")
            pause.click()
            paused = panel.get_by_text(f"已暂停参考任务 #{first}", exact=True)
            expect(paused).to_be_visible()
            expect(notice).to_have_count(0)
            page.reload()
            ended(page, middle, "delivered")
            panel.get_by_role("button", name="写下新目标").click()
            field.fill(next_goal)
            paused.click()
            enable = panel.get_by_role("button", name=f"恢复参考任务 #{first}")
            snapshot(enable, "resume")
            enable.click()
            expect(distance).to_be_visible()
            expect(notice).to_be_visible()
            expect(fixed).not_to_be_checked()
            snapshot(notice, "preview")
            assert len(log) == 4
            held, lookups, writes = [], [], []

            def hold(route):
                if is_command(route.request, "mission_start"):
                    writes.append(route.request)
                if is_command(route.request, "mission_status"):
                    lookups.append(route.request.post_data_json.get("run"))
                    if not held:
                        held.append(route)
                        return
                    if len(lookups) == 2:
                        route.abort()
                        return
                route.continue_()

            page.route("**/api/personal", hold)
            with page.expect_request(lambda r: is_command(r, "mission_status")):
                second = accepted(page, launch)
            assert first != second
            again = panel.get_by_role("button", name="写下新目标")
            expect(again).to_have_count(0)
            expect(panel.get_by_text("未交付", exact=True)).to_have_count(0)
            expect(panel).to_have_attribute("data-pending-run", str(second))
            expect(panel.get_by_role("button", name="下载", exact=False)).to_have_count(0)
            expect(launch).to_have_count(0)
            expect(field).to_have_count(0)
            assert lookups == [second]
            snapshot(panel.get_by_role("status"), "reading")
            held[0].fulfill(json=previous)
            retry = panel.get_by_role("button", name="只核对进度")
            expect(panel.get_by_role("alert")).to_contain_text("任务编号")
            expect(again).to_have_count(0)
            expect(panel).to_have_attribute("data-pending-run", str(second))
            retry.click()
            expect(panel.get_by_role("alert")).to_contain_text("进度读取失败")
            expect(launch).to_have_count(0)
            snapshot(retry, "retry")
            retry.click()
            ended(page, second, "delivered")
            assert len(lookups) >= 3 and set(lookups) == {second} and len(writes) == 1
            page.unroute("**/api/personal", hold)
            expect(panel.get_by_text("已交付文稿", exact=True)).to_be_visible(timeout=20000)
            assert log[-3:] == [
                ("执行", "peer-local"),
                ("执行", "peer-local"),
                ("复核", "review-local"),
            ]
            panel.get_by_text("查看分工依据、回件与复核").click()
            owner = panel.get_by_role("list", name="自动分工")
            expect(owner).to_contain_text("主笔 → 协作人 接手")
            snapshot(owner, "result")
            with page.expect_download() as reply:
                panel.get_by_role("button", name="下载 Markdown").click()
            expected = "\n".join(k + "：" + v for k, v in good.items())
            assert reply.value.path().read_bytes() == expected.encode("utf-8")
            page.reload()
            expect(panel.get_by_text("已交付文稿", exact=True)).to_be_visible()
            history = panel.get_by_label("过往目标")
            history.select_option(str(first))
            ended(page, first, "blocked")
            expect(panel.get_by_role("button", name="下载 Markdown")).to_have_count(0)
            history.select_option("0")
            ended(page, second, "delivered")

            # An unverifiable start acknowledgement must never be interpreted as a delivery.
            for unknown in ("lost", "reused"):
                attempted = []

                def missing(route, kind=unknown):
                    if not is_command(route.request, "mission_start"):
                        route.continue_()
                        return
                    attempted.append(route.request)
                    if kind == "lost":
                        route.abort()
                    else:
                        route.fulfill(json={"result": {"run": second}})

                page.route("**/api/personal", missing)
                again.click()
                field.fill("请为折纸工作坊写一篇开场主持稿。必须包含：入场、实践")
                expect(launch).to_be_enabled()
                launch.click()
                expect(panel.get_by_role("alert")).to_contain_text("执行结果未知")
                expect(again).to_have_count(0)
                expect(panel.get_by_role("button", name="下载 Markdown")).to_have_count(0)
                expect(panel).not_to_have_attribute("data-run-id", str(second))
                panel.get_by_role("button", name="查看最近一次记录").click()
                expect(panel.get_by_role("alert")).to_contain_text("上次提交结果未知")
                ended(page, second, "delivered")
                assert len(attempted) == 1
                page.unroute("**/api/personal", missing)
            assert not errors and len(log) == 7
            browser.close()
    print("Writer transfer: explicit hold, receipts, attribution, download and 1440/390/320 OK")


def main():
    transfer()
    log = []
    args = Namespace(dist=ROOT / "ui/dist", server=None)
    with (
        tempfile.TemporaryDirectory() as tmp,
        local("author-local", log) as a,
        local("review-local", log) as b,
    ):
        initialize(Path(tmp) / "personal.sqlite3", [a, b])
        with workbench(args, a["port"], a["model"], home=tmp) as url, sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport=dict(width=1440, height=900), reduced_motion="reduce")
            page.set_default_timeout(10000)
            issues = []
            page.on("pageerror", lambda e: issues.append(str(e)))
            page.goto(url + "?space=personal")
            panel = page.get_by_role("region", name="自主协作", exact=True)

            def snap(label, focus=None):
                for w in (1440, 390, 320):
                    page.set_viewport_size(dict(width=w, height=900 if w > 400 else 790))
                    panel.scroll_into_view_if_needed()
                    if focus is not None:
                        focus.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                        assert focus.evaluate(
                            """e=>{
                              const b=e.getBoundingClientRect()
                              return [b.top+3,b.bottom-3].every(y=>
                                e.contains(document.elementFromPoint(b.left+b.width/2,y)))
                            }"""
                        )
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                    if out := os.getenv("NIVRI_SCREENSHOTS"):
                        page.screenshot(path=str(Path(out) / f"mission-{label}-{w}.png"))

            field = panel.get_by_label("协作目标")
            kind = panel.get_by_label("交付类型")
            expect(kind).to_have_value("auto")
            panel.get_by_text("只试判，不派工", exact=True).click()
            trial = panel.get_by_role("button", name="试判这句话")
            observed = panel.get_by_role("region", name="试判结果")
            field.fill("要不写个比赛总结")
            trial.click()
            expect(observed).to_contain_text("需要澄清，未派工")
            expect(observed).to_contain_text("记录判断不会授权执行")
            expect(panel.locator(".missionScope")).to_contain_text("这次是先讨论")
            expect(panel.locator(".missionLaunch")).to_be_disabled()
            snap("clarify", observed.locator("p").first)
            field.fill("请写一份比赛总结")
            expect(panel.locator(".missionLaunch")).to_be_enabled()
            expect(observed).to_have_count(0)
            assert not log
            kind.select_option("text")
            field.fill("要不写个比赛总结")
            expect(panel.locator(".missionScope")).to_contain_text("这次是先讨论")
            expect(panel.locator(".missionLaunch")).to_be_disabled()
            snap("manual-clarify", panel.locator(".missionScope"))
            field.fill("只用本机模型，等老师确认后再写活动总结")
            trial.click()
            expect(observed).to_contain_text("开工条件尚待确认")
            expect(observed).to_contain_text("仅限本机处理")
            for width in (1440, 390, 320):
                page.set_viewport_size(dict(width=width, height=870))
                observed.evaluate("e=>e.scrollIntoView({block:'center',behavior:'instant'})")
                assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                if out := os.environ.get("NIVRI_SCREENSHOTS"):
                    page.screenshot(path=str(Path(out) / f"condition-{width}.png"))
            field.fill("只讨论怎么拟宣传稿")
            trial.click()
            expect(observed).to_contain_text("只讨论")
            assert not log
            confirm = panel.get_by_role("button", name="把判断记在本项目")
            for suffix in ("说明", "邀请"):
                field.fill("想法先收着给学弟写一封暑期活动" + suffix)
                trial.click()
                expect(confirm).to_be_disabled()
                panel.get_by_label("我的意思").select_option("hold")
                panel.get_by_label("纠正有效期").select_option("7")
                confirm.click()
                expect(panel.get_by_role("status")).to_contain_text("没有派工")
            field.fill("想法先收着给学弟写一封暑期活动通知")
            trial.click()
            expect(panel.get_by_role("region", name="试判结果")).to_contain_text("暂缓处理")
            snap("personal")
            expect(panel).to_contain_text("意图判断建议暂缓")
            expect(panel.get_by_role("button", name="交给团队")).to_be_disabled()
            assert not log
            page.reload()
            expect(kind).to_have_value("auto")
            panel.get_by_text("只试判，不派工", exact=True).click()
            panel.get_by_role("button", name="查看本项目纠正记录").click()
            records = panel.get_by_role("region", name="本项目纠正记录")
            expect(records.locator("button[aria-label^=停用例子]")).to_have_count(2)
            records.locator("button[aria-label^=停用例子]").first.click()
            expect(records.locator("button[aria-label^=停用例子]")).to_have_count(1)
            snap("examples")
            field.fill("请写一份比赛总结")
            launch = panel.locator(".missionLaunch")
            expect(launch).to_be_enabled()
            trial.click()
            panel.get_by_label("我的意思").select_option("hold")
            confirm.click()
            expect(panel.locator(".missionScope")).to_contain_text("意图判断建议暂缓")
            expect(launch).to_be_disabled()
            records.locator("button[aria-label^=停用例子]").first.click()
            expect(launch).to_be_enabled()
            assert not log
            panel.get_by_text("只试判，不派工", exact=True).click()
            field.fill("想法先收着给学弟写一封暑期活动通知")
            expect(panel).to_contain_text("留存或稍后处理")
            expect(panel.locator(".missionLaunch")).to_be_disabled()
            assert not log
            kind.select_option("text")
            field.fill("给新生写一份读书会主持提纲。必须包含：开场、讨论")
            snap("goal")
            assert not log
            panel.get_by_role("button", name="交给团队").click()
            expect(panel.get_by_text("已交付文稿", exact=True)).to_be_visible(timeout=20000)
            expect(panel).to_contain_text("返工 1 轮")
            expect(panel.get_by_role("region", name="最终文稿")).to_contain_text("哪一章")
            assert len(log) == 7
            snap("result")
            panel.get_by_text("查看分工依据、回件与复核").click()
            expect(panel).to_contain_text("请围绕原书")
            snap("trace")
            with page.expect_download() as dl:
                panel.get_by_role("button", name="下载 Markdown").click()
            assert dl.value.path().read_bytes() == FINAL.encode("utf-8")
            page.reload()
            expect(panel.get_by_text("已交付文稿", exact=True)).to_be_visible()
            assert len(log) == 7 and not issues
            with tempfile.TemporaryDirectory() as partial:
                with (
                    database(Path(tmp) / "personal.sqlite3") as s,
                    database(Path(partial) / "personal.sqlite3") as dest,
                ):
                    cut = next(
                        e["id"]
                        for e in s.get("mission_event")
                        if e["action"] == "response" and e["stage"] == "返工"
                    )
                    dest.conn.executemany(
                        "insert into entries values(?,?,?,?,?)",
                        s.conn.execute("select * from entries where id<=? order by id", (cut,)),
                    )
                with workbench(args, a["port"], a["model"], home=partial) as next_url:
                    page.goto(next_url + "?space=personal")
                    resume = panel.get_by_role("button", name="核对回执并接续本机文稿")
                    expect(resume).to_be_visible()
                    snap("resume")
                    assert len(log) == 7
                    resume.click()
                    expect(panel.get_by_text("已交付文稿", exact=True)).to_be_visible(timeout=20000)
                    expect(panel.get_by_role("region", name="最终文稿")).to_contain_text("哪一章")
                    assert len(log) == 8 and not issues
                    page.reload()
                    expect(panel.get_by_text("已交付文稿", exact=True)).to_be_visible()
                    assert len(log) == 8
            browser.close()
    print("Mission goal, handoff, independent revision, download and no replay OK at 1440 / 390 / 320")


if __name__ == "__main__":
    main()
