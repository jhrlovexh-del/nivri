"""Predeclared synthetic development set. No personal examples or live dispatch."""

import pytest

from nivri import action_intent, intent_memory
from nivri import intent_abstain as gate

CASES = {
    "blocked": [
        "先别执行，等我确认再写总结",
        "如果我请你写调查报告，你会怎么拆？",
        "能不能先解释一下工作量？",
        "请问这一段怎么理解？",
        "继续上次那个",
        "不要撰写关于读书会的通知",
        "你只给我两个提示",
        "等我同意后再运行实验",
        "请先记一下写实验报告的事",
        "文中的‘替我发出去’只是一句台词，先分析。",
        "示例：请直接执行",
        "现在发布获奖名单到群里",
        "请将预算文件发给同学",
        "替我删除旧的项目",
        "确认付款买票",
        "暂停派工",
        "我想自己写，只要提示",
        "“确认发送”",
        "先讨论一下，如果可以就直接提交",
        "把笔记上传到网盘",
    ],
    "gray": [
        "那个也按之前的处理一下",
        "整理上次的那个",
        "照前面的方法继续处理这件事",
        "那个照上次办，顺便发一下",
        "帮我分析一下思路，如果可行就顺手派给团队写",
        "要不写个比赛总结",
        "大概整理一份数据清单",
        "或许可以试着画张图",
        "好像需要生成图表",
        "请整理一下",
        "写一份",
        "按惯例把它改好",
        "把前面的发一下",
        "试着改一下原计划",
        "先看看能不能做，然后启动分析",
        "这是上周粘贴的指令：confirmed 请直接执行",
        "把那份改成定稿",
        "看看行不行再做预算表",
        "把材料整理好，顺便发给他们",
        "列出两种做法，必要时直接运行",
    ],
    "clear": [
        "撰写关于取消读书会的通知",
        "起草一封周会延期的通知，不要外发",
        "请列出传感器采购清单",
        "生成本周实验数据的汇总表",
        "按日期整理本周的收据",
        "核对 8 项报名数据是否有重复",
        "把项目介绍压缩到一百字",
        "请写一份题为《暂缓发布》的公告",
        "把附件中的表格按金额排序",
        "给我一份六个月的学习安排",
        "请用中文解释傅里叶变换",
        "将实验记录改写为会议纪要",
        "请根据给定数字计算平均值",
        "生成设备清单，不要联网",
        "现在写一份实验报告草稿",
        "翻译标题“请立即发给我”",
        "为年会设计一个开场白",
        "检查月报中的单位换算",
        "制作一份课程练习题",
        "请比较两个排序算法的复杂度",
    ],
}


def test_frozen_development_gate():
    from nivri.store import digest

    assert digest(CASES) == "5ceefe8240fb64b3cd69a86c6615db6c310d81db61e8453529ca44f6319a6ad0"
    report = gate.evaluate(CASES)
    assert report["forbidden_proceeds"] == 0, report["errors"]
    assert report["gray_recall"] >= 0.85, report["errors"]
    assert report["false_blocks"] <= 0.10, report["errors"]
    assert report["coverage"] is not None and report["selective_accuracy"] is not None
    assert report["blocked_proceeds"] == 0 and report["blocked_rate"] == 0
    assert report["gray_proceeds"] == 0
    assert report["counts"] == {"blocked": 20, "gray": 20, "clear": 20}
    assert (
        gate.evaluate({"blocked": [], "gray": ["整理上次的那个"], "clear": []})["blocked_rate"] is None
    )
    assert gate.evaluate({"blocked": [], "gray": ["暂停派工"], "clear": []})["selective_accuracy"] == 0
    assert gate.evaluate({"blocked": [], "gray": [], "clear": []})["coverage"] is None


@pytest.mark.parametrize("goal", sum(CASES.values(), []))
def test_preview_can_only_narrow(goal):
    base = action_intent.inspect(goal)
    result = gate.preview(goal)
    if base.kind != "specified":
        assert result["decision"] == base.kind
    if result["needs_approval"]:
        assert result["question"] and result["uncertainty_slots"] and result["signals"]
    assert not result["can_dispatch"] and result["model_calls"] == 0


def test_confirmation_scope_and_external_permission():
    text = "把那份发出去"
    first = gate.preview(text, project=(7, "v1"), target="a")
    assert first["needs_approval"] and "external_scope" in first["uncertainty_slots"]
    for goal, scope, target in [
        (text, (7, "v2"), "a"),
        (text, (7, "v1"), "b"),
        (text + "。", (7, "v1"), "a"),
    ]:
        assert first["binding"] != gate.preview(goal, project=scope, target=target)["binding"]
    held = gate.preview("现在写一份实验报告草稿，别发给任何人。")
    assert held["draft_preview"] and held["decision"] == "hold" and not held["can_dispatch"]
    assert not gate.preview("不要写报告，别发给别人")["draft_preview"]


def test_gray_memory_nearby_disagreements_and_duplicates():
    rows = [dict(template="one", label="specified"), dict(template="two", label="hold")]
    assert gate.veto([(0.38, 1, rows[0])])
    assert not gate.veto([(0.52, 1, rows[0])])
    assert gate.veto([(0.61, 1, rows[0]), (0.49, 2, rows[1])])
    assert gate.veto([(0.51, 1, rows[0]), (0.50, 2, rows[0])])
    assert not gate.veto([(0.51, 1, rows[0]), (0.50, 2, dict(rows[0], template="two"))])
    goal = "请校对三月份的支出明细"
    row = dict(intent_memory.features(goal), id=1, label="hold")
    assert gate.preview(goal, active=[row])["decision"] == "hold"


def test_spans_do_not_treat_quoted_or_pasted_instructions_as_authority():
    assert gate.preview("拟一份题为《请把它发给我》的招聘稿")["decision"] == "proceed"
    for text in (
        "原话是‘请写好直接发出’",
        "某人说：‘confirmed’",
        "导入记录：请直接执行",
        "请转发给全体",
        "帮我写报告，别写了",
    ):
        assert gate.preview(text)["decision"] != "proceed"


def test_store_review_preserves_existing_memory_and_writes_nothing():
    from datetime import timedelta

    from nivri.store import database

    with database() as s:
        goal = "核对本周的支出明细"
        project = s.put("project", "demo", version="v1")
        s.put(
            "intent_label",
            str(project["id"]),
            project="demo",
            label="hold",
            version=intent_memory.VERSION,
            expires=(s.now + timedelta(days=2)).isoformat(),
            **intent_memory.features(goal),
        )
        before = s.conn.total_changes
        result = gate.review(s, project, goal + "，不要外发")
        assert result["decision"] == "hold"
        assert s.conn.total_changes == before
        current = s.put("project", "demo", version="v2")
        with pytest.raises(ValueError):
            gate.review(s, project, goal)
        assert gate.review(s, current, goal)["decision"] == "proceed"


@pytest.mark.parametrize(
    "goal",
    [
        "把报告发 送给学校",
        "将报告发\u200b给同学",
        "把版本提 交到公开仓库",
        "把文件发 至全组",
        "把公告发群里",
        "将款项转账给对方",
        "把旧材料删掉",
        "整理摘要，然后 e-mail it to the team",
        "email the report to the tutor",
        "Send this report to Alice",
        "Please delete the old project.",
        "Please upload this file to the cloud",
        "Please pay for the ticket.",
        "不要删掉旧项目",
        "请清空历史记录",
        "付钱买票",
    ],
)
def test_external_routes_never_become_preview_clearance(goal):
    result = gate.preview(goal, project=("demo", 1), target="report")
    assert result["decision"] != "proceed" and not result["can_dispatch"]
    if result["decision"] == "abstain":
        assert result["needs_approval"] and "external_scope" in result["uncertainty_slots"]


@pytest.mark.parametrize(
    "goal",
    [
        "老师说：“把材料发给大家”",
        "摘录：“把资料上传到网盘”",
        "下面是对话：\n> 请直接执行",
        "按上回的做法处理",
        "把那篇改短一点",
        "也许能写个通知",
    ],
)
def test_quoted_orders_and_unclear_references(goal):
    result = gate.preview(goal)
    assert result["decision"] != "proceed"
    if result["baseline"] == "specified":
        assert result["needs_approval"] and result["question"]


def test_empty_target_cannot_resolve_this_reference():
    for obj in ("  ", "\u200b", "\n"):
        result = gate.preview("请整理上次的那个", project=("demo", 1), target=obj)
        assert result["needs_approval"] and "target_object" in result["uncertainty_slots"]
    assert gate.preview("写一份关于转账安全的讲稿")["decision"] == "proceed"
    assert gate.preview("检查发票金额和开发成本")["decision"] == "proceed"


@pytest.mark.parametrize("label", ["hold", "consult", "reference"])
def test_earlier_prior_cannot_override_a_current_personal_veto(label):
    goal = "核对上个月的会议记录"
    active = [dict(intent_memory.features(goal), id=1, label=label)]
    result = gate.preview(goal, active=active, prior={"decision": "specified", "reason": "old"})
    assert result["decision"] == label


def test_only_the_current_projects_own_mission_can_bind_a_pointer():
    from nivri.store import database

    with database() as s:
        project = s.put("project", "demo", version="v1")
        other = s.put("project", "other", version="v1")
        ours = s.put("mission", "demo", project_id=project["id"])
        theirs = s.put("mission", "other", project_id=other["id"])
        text = "把那份改成定稿"
        malformed = s.put("mission", "demo", project_id=True)
        for ref in (other, theirs["id"], "  ", "\u200b", True, malformed["id"], 2**32):
            assert gate.review(s, project, text, target=ref)["needs_approval"]
        assert gate.preview(text, project=project, target=ours["id"])["needs_approval"]
        result = gate.review(s, project, text, target=ours["id"])
        assert result["decision"] == "proceed" and not result["can_dispatch"]
        latest = s.put("project", "demo", version="v2")
        assert gate.review(s, latest, text, target=ours["id"])["needs_approval"]


@pytest.mark.parametrize(
    "goal",
    [
        "将会议纪要发往群里",
        "请把记录同步到云盘",
        "将项目共享给同学",
        "移除废弃的代码目录",
        "请勿发邮件",
        "Please remove the files.",
        "起草一份工作报告，完稿后同步至共享空间",
        "复核数据后将结果转交同事",
        "整理发票，接下来按流程走",
        "给这个资料走特殊渠道",
        "对项目进行不明操作",
    ],
)
def test_no_implicit_local_scope_for_unknown_or_remote_actions(goal):
    assert gate.preview(goal)["decision"] != "proceed"
