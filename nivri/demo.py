"""Fictional offline examples. Never load user directories or contact a provider."""

from .service import execute
from .team import setup

NAMES = ["Atlas", "Pico", "Nova", "Iris", "Sage", "Echo"]


def seed(s):
    if s.last("start", "team"):
        return
    setup(s, NAMES, "做出可复现的作品，能独立解释每个关键结论。")

    def call(op, role, key, **d):
        return execute(s, dict(op=op, role=role, key=key, **d))

    for role, key, title, goal, number in [
        (4, "field", "无线感知 · 跨场景验证", "检查模型在新场景里是否稳定", 5),
        (3, "scope", "开源信号分析工具", "用一条命令复现实验", 4),
        (1, "lab", "高校创新赛 · 原型准备", "在限定时间内完成个人演示", 2),
    ]:
        p = call("project", role, key, title=title, goal=goal, version="v1")
        for step in range(1, number + 1):
            p = call(
                "advance",
                role,
                key,
                expected=p["id"],
                proof="示例步骤 " + str(step),
                version="v1",
                value=goal,
                alternative="先查已有样本",
                displaced="一场自习",
                why_now="测试窗口",
                stop="缺少独立样本时停止",
                salvage="保留负例",
                cost="0",
                test="按既定输入复跑",
                minutes=60,
                assumption="采样频率固定",
                unknowns="跨设备差异",
                failure_case="换到新房间后识别率下降",
                artifact="场景 A 与 B · 合成数据",
                selfcheck="已跑通两个场景的合成样本",
            )
    for who, kind, msg in [
        (4, "note", "想把这套模型用在另一个房间，现有结果够不够？"),
        (
            3,
            "evidence",
            "固定同一设备和采样频率，分别在训练房间和新房间跑了 100 次。代码能跑通，但换场景后，识别正确的次数从 94 次降到了 71 次。",
        ),
        (4, "question", "还不能确认是模型泛化出了问题。新房间同时出现漏采，两个因素混在了一起。"),
        (
            4,
            "proposal",
            "先做一次小对照：沿用原模型，在两个房间各取 30 个完整样本。若差距仍然明显，再考虑重新训练。",
        ),
    ]:
        call("note", who, "field", kind=kind, message=msg, expected=s.last("project", "field")["id"])
    call("signal", 1, "资格复查", revision="v1", message="确认个人参赛资格与组队要求", urgent=True)
    call("signal", 5, "时间取舍", revision="v1", message="本周只够一次实验，先验证哪一个假设？")
    call(
        "council",
        2,
        "transfer",
        panel=[2, 3, 4],
        question="请对照「演示样本 A 与 B」。新环境下性能降低，先换模型还是先查采样？",
        material="演示样本 A 与 B",
    )
    call(
        "opinion",
        2,
        "transfer",
        position="先查采样",
        evidence="样本 B 的缺失率较高\nhttps://example.invalid/sample",
        falsifier="统一采样后差距仍在",
        unknowns="设备批次",
    )
    call(
        "remember",
        4,
        "采样口径",
        layer="knowledge",
        scope="实验 A",
        fact="全程可用率以预期采样次数为分母。",
        confidence="high",
        source="合成样例",
        recheck="采样频率变化时",
        days=60,
        shared=True,
        authority="示例公开素材",
        version="v1",
        limitation="不能推出定位精度",
    )
    call(
        "practice",
        5,
        "信号采样",
        actor="human",
        level=2,
        help="none",
        exercise="解释漏采",
        proof="演示用作答",
        bottleneck="分母选择",
        method="对比两个比例",
    )
    call("skill", 3, "环境复现", stage=0, version="1", proof="样例项目已复跑一次")
    call(
        "experiment",
        3,
        "缓存实验",
        candidate="局部索引",
        baseline="顺序扫描",
        sample="固定合成样本",
        source="演示对照",
        metric="耗时",
        risk="旧数据",
        rollback="停用索引",
        cases=8,
        old_ms=240,
        new_ms=110,
        old_errors=0,
        new_errors=0,
        safe=True,
    )
