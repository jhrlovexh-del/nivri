"""Exercise the owner view against local evidence, including an in-flight stale response."""

import json
import os
import subprocess
import tempfile
from argparse import Namespace
from pathlib import Path

from e2e_model import ROOT, workbench
from playwright.sync_api import expect, sync_playwright

from nivri.portable import snapshot

# The project venv contains the synthetic fixtures' test dependencies. The browser
# may run in a separate interpreter. Neither process needs personal installations.
SEED = """
import json,sys
from pathlib import Path
root=Path(sys.argv[1])
sys.path[:0]=[str(root),str(root/"tests")]
from test_outcome_shelf import make
from test_outcome_entry import prior_unsettled_receipt
from nivri.service import execute
from nivri.store import database
path,now,requests,_=make(Path.cwd(),omit="a1",last={"displaced":"课程甲\\r\\n课程乙"})
with database(path,now=now) as s:
    prior = s.last("outcome_receipt", "a0")
    prior_unsettled_receipt(s, dict(requests["a0"],replaces=prior["id"],reason="更正旧票"))
    plan = s.last("outcome_plan","compare")
    config = plan["controls"].copy()
    del config["valuation"]
    config.update(family="旧登记",cases=[dict(material="新对照",baseline="prior1",candidate="prior2")])
    old = execute(s,dict(op="outcome_plan",key="prior",**config))
print(json.dumps([requests,plan["id"],old["id"]]))
"""


def seed(home):
    exe = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
    assert not (home / "personal.sqlite3").exists()
    return json.loads(
        subprocess.check_output(
            [exe, "-I", "-B", "-X", "utf8", "-c", SEED, str(ROOT)], cwd=home, timeout=45
        )
    )


def snapshots(page, panel, stage):
    for w in (1440, 390, 320):
        page.set_viewport_size(dict(width=w, height=940))
        panel.evaluate("e=>e.scrollIntoView({block:'start',behavior:'instant'})")
        assert panel.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        assert panel.evaluate("""dialog => {
            if (dialog.tagName !== "DIALOG") return true;
            const frame = dialog.getBoundingClientRect();
            return [...dialog.querySelectorAll("footer button")].every(button => {
                const b = button.getBoundingClientRect();
                return b.left >= frame.left && b.right <= frame.right &&
                       b.top >= frame.top && b.bottom <= frame.bottom;
            });
        }"""), f"clipped confirmation controls at {w}px"
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if out := os.getenv("NIVRI_SCREENSHOTS"):
            page.screenshot(path=str(Path(out) / f"comparison-{stage}-{w}.png"))


def enter(page, result, request, *, correction=False, unsettled=False):
    row = result.locator("details.ocPair").nth(0 if unsettled else 1)
    row.locator("summary").click()
    button = "更正候选清单" if correction else "登记通常清单"
    if unsettled:
        expect(row).to_contain_text("待核实结算")
        button = "更正通常清单"
    row.get_by_role("button", name=button).click()
    editor = page.get_by_role("region", name="核对登记内容")
    editing = correction or unsettled
    if not editing:
        snapshots(page, editor, "inputs")
    ledger, pay, impact = request["ledger"], request["ledger"]["payment"], request["impact"]

    def fill(key, value):
        editor.locator(f'[name="{key}"]').fill(str(value))

    fill("timeRef", ledger["source"])
    for key in ("member", "human", "wait", "rework", "maintenance"):
        fill(key, "\n".join(" ".join(map(str, r)) for r in ledger[key]) or "无")
    fill("bill", pay["bill"])
    fill("lines", "\n".join("{start} {end} {cents} {source}".format(**r) for r in request["lines"]))
    fill("work", impact["work"])
    expect(editor.locator('[name="work"]')).to_have_value(impact["work"].replace("\r\n", "\n"))
    editor.get_by_label("实际后果").select_option(impact["consequence"])
    fill("impactRef", impact["source"])
    fill("loss", 202 if correction else impact["cents"])
    preview = editor.get_by_role("button", name="预览并核对")
    if editing:
        fill("why", "本机更正证据")
    else:
        fill("cents", pay["cents"] + 1)
        preview.click()
        expect(editor.get_by_role("alert")).to_contain_text("与实付 81 分不符")
    fill("cents", pay["cents"])
    preview.click()
    modal = page.get_by_role("dialog", name="核对清单更正" if editing else "核对投入清单")
    expect(modal).to_contain_text("额外损失 202 分" if correction else "本人时间含维护 120 秒")
    save = modal.get_by_role("button", name="确认更正" if editing else "确认记账")
    expect(save).to_be_disabled()
    return modal, save


def run(home):
    path = home / "personal.sqlite3"
    requests, number, legacy = seed(home)
    opts = Namespace(dist=ROOT / "ui/dist")
    with workbench(opts, 18685, "unused", home=str(home)) as url, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(reduced_motion="reduce", viewport=dict(width=1440, height=940))
        page.set_default_timeout(18000)
        errors, ops, pending, cancellations = [], [], [], []
        hold = True

        def record(route):
            r = route.request
            op = r.post_data_json["op"] if r.method == "POST" else None
            if op == "mission_status":
                # The initial project view may request progress before the library opens.
                assert "delivery_list" not in ops
                assert set(r.post_data_json) == {"op", "key", "expected"}
                route.continue_()
                return
            ops.append(op)
            if op == "owner_cancel" and ops.count(op) == 1:
                route.fulfill(status=503, json={"error": "暂时无法取消"})
            elif op == "owner_cancel" and ops.count(op) == 2:
                cancellations.append(route)
            elif hold and op == "delivery_comparison" and r.post_data_json["number"] == legacy:
                pending.append(route)
            else:
                route.continue_()

        page.route("**/api/personal", record)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "?space=personal")
        page.get_by_role("button", name="交付记录", exact=True).click()
        page.get_by_role("button", name="配对核对", exact=True).click()
        panel = page.get_by_role("region", name="配对核对")
        select = panel.get_by_role("combobox", name="选择批次")
        with page.expect_request(
            lambda r: r.method == "POST" and r.post_data_json.get("number") == legacy
        ):
            select.select_option(str(legacy))
        select.select_option(str(number))
        result = panel.get_by_role("article", name="整批核对结果")
        expect(result).to_contain_text("缺 1 份")
        hold = False
        with page.expect_response(
            lambda r: r.request.method == "POST" and r.request.post_data_json.get("number") == legacy
        ):
            pending.pop().continue_()
        expect(result).to_contain_text("整批净收益 未知")
        expect(result).to_contain_text("通常 · 常规")
        expect(result).not_to_contain_text("旧登记")
        modal, save = enter(page, result, requests["a1"])
        modal.get_by_role("button", name="取消", exact=True).click()
        expect(modal.get_by_role("alert")).to_contain_text("未收到取消回执")
        with page.expect_request(
            lambda r: r.method == "POST" and r.post_data_json.get("op") == "owner_cancel"
        ):
            modal.get_by_role("button", name="取消", exact=True).click()
        expect(modal).to_be_visible()
        with page.expect_response(
            lambda r: (
                r.request.method == "POST" and r.request.post_data_json.get("op") == "owner_cancel"
            )
        ) as receipt:
            cancellations.pop().continue_()
        assert receipt.value.json() == {"result": {"cancelled": True}}
        expect(result).to_contain_text("缺 1 份")
        with snapshot(path) as s:
            assert not s.last("outcome_receipt", "a1")
        modal, save = enter(page, result, requests["a1"])
        modal.get_by_role("checkbox").check()
        save.click()
        expect(panel).to_contain_text("已追加清单 #")
        expect(result).to_contain_text("缺 0 份，失效 1 份")
        expect(result).to_contain_text("整批净收益 未知")
        modal, save = enter(page, result, requests["a0"], unsettled=True)
        expect(modal).to_contain_text("原金额不计入净额")
        modal.get_by_role("checkbox").check()
        save.click()
        expect(result).to_contain_text("整批净收益 +150 分")
        refresh = panel.get_by_role("button", name="刷新批次")
        refresh.click()
        expect(result).to_contain_text("整批净收益 +150 分")
        expect(result).to_contain_text("可交本人复核")
        expect(result).to_contain_text("真实效果未知")
        snapshots(page, panel, "positive")
        with snapshot(path) as s:
            old = s.last("outcome_receipt", "b1")["id"]
        modal, save = enter(page, result, requests["b1"], correction=True)
        expect(modal).to_contain_text("更正清单 #" + str(old))
        modal.locator("summary").click()
        expect(modal).to_contain_text("更正依据 · 本机更正证据")
        expect(modal).to_contain_text("课程甲 课程乙")
        modal.get_by_role("checkbox").check()
        modal.get_by_role("button", name="返回修改").click()
        editor = page.get_by_role("region", name="核对登记内容")
        expect(editor.locator('[name="work"]')).to_have_value("课程甲\n课程乙")
        expect(editor.locator('[name="loss"]')).to_have_value("202")
        editor.get_by_role("button", name="预览并核对").click()
        expect(save).to_be_disabled()
        expect(modal.get_by_role("checkbox")).not_to_be_checked()
        snapshots(page, modal, "confirm")
        modal.get_by_role("checkbox").check()
        save.click()
        expect(result).to_contain_text("整批净收益 -50 分")
        expect(result).to_contain_text("保留通常做法")
        result.locator("summary").nth(1).click()
        table = result.get_by_role("table", name="第 2 对投入与结果")
        expect(table.get_by_role("rowheader", name="各轮已知严重错误", exact=True)).to_be_visible()
        expect(table.get_by_role("rowheader", name="未评分次数", exact=True)).to_be_visible()
        expect(table).to_contain_text("更正 #" + str(old))
        expect(table).to_contain_text("202 分")
        snapshots(page, table, "details")
        with snapshot(path) as s:
            assert len(list(s.get("outcome_receipt", "b1"))) == 2
            assert s.last("outcome_receipt", "b1")["previous"] == old
        select.select_option(str(legacy))
        expect(result).to_contain_text("没有事前单价")
        expect(result).not_to_contain_text("-50 分")
        expect(result.locator(".ocEntry button")).to_have_count(0)
        panel.get_by_role("button", name="返回交付").click()
        expect(page.get_by_role("region", name="本机交付记录")).to_be_visible()
        assert not errors, errors
        assert not set(ops).difference(
            {
                None,
                "delivery_list",
                "delivery_comparisons",
                "delivery_comparison",
                "owner_preview",
                "owner_cancel",
                "owner_confirm",
            }
        ), ops
        assert ops.count("owner_preview") == 5 and ops.count("owner_confirm") == 3
        assert ops.count("owner_cancel") == 3
        browser.close()
    print("Comparison: delayed reply discarded, missing -> +150 -> -50, legacy and responsive rows OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as home:
        run(Path(home))
